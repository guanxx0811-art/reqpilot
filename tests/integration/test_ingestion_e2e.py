"""摄入 E2E 与故障恢复集成测试。

真实 PostgreSQL + 真实 Qdrant + tmp_path LocalFileStorage + 真实 Parser/Chunker
+ 确定性 FakeEmbeddingGateway（1024 维，不调用外部 API）。
每测试唯一 Qdrant collection，结束删除；不触碰默认 reqpilot_chunks。
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import timedelta
from uuid import UUID

import pytest
from _fakes import FakeEmbeddingGateway
from alembic.config import Config as AlembicConfig
from qdrant_client import QdrantClient
from qdrant_client.http.models import FieldCondition, Filter, MatchValue
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from apps.api import tasks as tasks_module
from reqpilot.application.ingestion.ingestion_service import IngestionService
from reqpilot.application.ports.chunk_index import ChunkIndex
from reqpilot.application.ports.chunker import Chunker
from reqpilot.application.ports.document_parser import DocumentParser
from reqpilot.application.ports.file_storage import FileStorage
from reqpilot.application.services.document_deletion_service import DocumentDeletionService
from reqpilot.domain.document_versions.entity import DocumentVersion
from reqpilot.domain.documents.entity import Document
from reqpilot.domain.enums import DocumentType, IndexStatus, ParseStatus, SourceKind
from reqpilot.domain.errors import ChunkIndexError
from reqpilot.domain.projects.entity import Project
from reqpilot.infrastructure.chunking.chunker import Chunker as RealChunker
from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from reqpilot.infrastructure.parsing.registry import ParserRegistry
from reqpilot.infrastructure.storage.local_file_storage import LocalFileStorage
from reqpilot.infrastructure.vector.qdrant_chunk_index import QdrantChunkIndex

QDRANT_URL = "http://localhost:6333"
EMBED_DIM = 1024
STALE_TIMEOUT = timedelta(minutes=5)
_ALLOWED_EXT = frozenset({"txt"})
_MAX_SIZE = 20 * 1024 * 1024

#: 多段文本，保证 Chunker 产出多个 chunk。
SAMPLE_TEXT = (
    "需求评审第一段：系统应支持上传 PDF 与 DOCX 文档。\n"
    "第二段：解析后建立 chunk 与向量索引，检索必须按 project_id 隔离。\n"
    "第三段：删除文档时同步清理 Qdrant，不得残留旧向量。\n"
    "第四段：索引失败时保留 PostgreSQL chunks，恢复后仅从 PG 重建。\n"
    "第五段：所有结构化输出经 Pydantic 校验，高风险决策进入人工审核。\n"
)


@pytest.fixture
def qdrant_client() -> Iterator[QdrantClient]:
    client = QdrantClient(url=QDRANT_URL)
    try:
        yield client
    finally:
        client.close()


@pytest.fixture
def collection_name(qdrant_client: QdrantClient) -> Iterator[str]:
    name = f"reqpilot_e2e_{_random_suffix()}"
    try:
        yield name
    finally:
        if qdrant_client.collection_exists(name):
            qdrant_client.delete_collection(name)


def _random_suffix() -> str:
    import secrets

    return secrets.token_hex(4)


@pytest.fixture
def real_chunk_index(qdrant_client: QdrantClient, collection_name: str) -> QdrantChunkIndex:
    return QdrantChunkIndex(
        client=qdrant_client,
        collection_name=collection_name,
        vector_size=EMBED_DIM,
    )


@pytest.fixture
def pg_session_factory(isolated_database_url: str) -> Iterator[sessionmaker[Session]]:
    """独立临时测试库（reqpilot_test_<hex>），运行迁移后提供 session 工厂。

    不复用会话级共享 test_engine；teardown 由 isolated_database_url drop，
    本 fixture 仅 dispose 引擎。E2E 真实 commit 不会污染共享测试库。
    """
    cfg = AlembicConfig("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", isolated_database_url)
    command.upgrade(cfg, "head")
    engine = create_engine(isolated_database_url, future=True)
    factory = sessionmaker(bind=engine, class_=Session, future=True)
    try:
        yield factory
    finally:
        engine.dispose()


@pytest.fixture
def uow_factory(
    pg_session_factory: sessionmaker[Session],
) -> Callable[[], SqlAlchemyUnitOfWork]:
    return lambda: SqlAlchemyUnitOfWork(pg_session_factory)


def _seed_version(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
    storage: LocalFileStorage,
    *,
    text: str = SAMPLE_TEXT,
) -> tuple[Project, Document, DocumentVersion]:
    """创建 Project/Document/Version 并落盘源快照、写回 storage_path。"""
    with uow_factory() as uow:
        project = uow.projects.create(Project(name=f"proj {_random_suffix()}"))
        document = uow.documents.create(
            Document(project_id=project.id, title=f"doc {_random_suffix()}")
        )
        version = uow.document_versions.create(
            DocumentVersion(
                project_id=project.id,
                document_id=document.id,
                document_type=DocumentType.TXT,
                source_kind=SourceKind.FILE,
                version_number=1,
                filename="source.txt",
            )
        )
        uow.commit()

    stored = storage.store_file(
        project_id=project.id,
        document_id=document.id,
        version_id=version.id,
        ext="txt",
        data=text.encode("utf-8"),
    )
    with uow_factory() as uow:
        ok = uow.document_versions.set_storage_path(
            project.id, document.id, version.id, stored.relative_path, stored.content_hash
        )
        assert ok, "set_storage_path 应在初始 PENDING/NOT_INDEXED 态成功"
        uow.commit()
    return project, document, version


def _build_service(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
    storage: FileStorage,
    parser_provider: Callable[[DocumentType], DocumentParser],
    chunker: Chunker,
    chunk_index: ChunkIndex,
) -> IngestionService:
    from _fakes import FakeSparseEncoder

    fake_encoder = FakeSparseEncoder()
    return IngestionService(
        uow_factory=uow_factory,
        file_storage=storage,
        parser_provider=parser_provider,
        chunker=chunker,
        embedding_gateway=FakeEmbeddingGateway(EMBED_DIM),
        chunk_index=chunk_index,
        stale_timeout=STALE_TIMEOUT,
        sparse_encoder=fake_encoder,
        sparse_vector_writer=chunk_index,
    )


def _count(qdrant_client: QdrantClient, collection: str, flt: Filter | None = None) -> int:
    return qdrant_client.count(collection_name=collection, count_filter=flt, exact=True).count


def _scroll(qdrant_client: QdrantClient, collection: str) -> list[object]:
    points, _ = qdrant_client.scroll(collection_name=collection, limit=200, with_payload=True)
    return points


def test_normal_ingestion_end_to_end(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
    qdrant_client: QdrantClient,
    collection_name: str,
    real_chunk_index: QdrantChunkIndex,
    tmp_path: object,
) -> None:
    storage = LocalFileStorage(tmp_path, _ALLOWED_EXT, _MAX_SIZE)  # type: ignore[arg-type]
    project, document, version = _seed_version(uow_factory, storage)
    service = _build_service(
        uow_factory,
        storage,
        ParserRegistry().get,
        RealChunker(chunk_size=64, chunk_overlap=8),
        real_chunk_index,
    )

    service.process_version(version.id)

    with uow_factory() as uow:
        v = uow.document_versions.get_by_version_id(version.id)
        assert v is not None
        assert v.parse_status is ParseStatus.READY
        assert v.index_status is IndexStatus.READY
        chunks = uow.chunks.list_by_version(version.id)

    assert len(chunks) >= 2
    assert _count(qdrant_client, collection_name) == len(chunks)

    points = _scroll(qdrant_client, collection_name)
    assert {p.payload["project_id"] for p in points} == {str(project.id)}
    assert {p.payload["document_id"] for p in points} == {str(document.id)}
    assert {p.payload["document_version_id"] for p in points} == {str(version.id)}
    assert {p.payload["chunk_index"] for p in points} == {c.chunk_index for c in chunks}


class _FailingUpsertIndex:
    """包装真实 ChunkIndex，upsert_chunks 始终抛 ChunkIndexError；其余委托真实实现。"""

    def __init__(self, inner: ChunkIndex) -> None:
        self._inner = inner
        self.upsert_calls = 0

    def ensure_collection(self) -> None:
        self._inner.ensure_collection()

    def upsert_chunks(self, chunks: list[object], vectors: list[list[float]]) -> None:
        self.upsert_calls += 1
        raise ChunkIndexError("forced qdrant upsert failure")

    def delete_document_version(self, project_id: UUID, document_version_id: UUID) -> None:
        self._inner.delete_document_version(project_id, document_version_id)

    def delete_document(self, project_id: UUID, document_id: UUID) -> None:
        self._inner.delete_document(project_id, document_id)

    def search(self, *args: object, **kwargs: object) -> list[object]:
        return self._inner.search(*args, **kwargs)  # type: ignore[no-any-return]


class _NoCallStorage:
    def store_file(self, *args: object, **kwargs: object) -> object:
        raise AssertionError("retry_index 不得调用 Storage")

    def store_pasted_text(self, *args: object, **kwargs: object) -> object:
        raise AssertionError("retry_index 不得调用 Storage")

    def read_bytes(self, *args: object, **kwargs: object) -> bytes:
        raise AssertionError("retry_index 不得读取 Storage")


class _NoCallParserProvider:
    def __call__(self, *args: object, **kwargs: object) -> DocumentParser:
        raise AssertionError("retry_index 不得调用 Parser")


class _NoCallChunker:
    def chunk(self, *args: object, **kwargs: object) -> list[object]:
        raise AssertionError("retry_index 不得调用 Chunker")


def test_qdrant_failure_then_retry_rebuilds_from_pg(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
    qdrant_client: QdrantClient,
    collection_name: str,
    real_chunk_index: QdrantChunkIndex,
    tmp_path: object,
) -> None:
    storage = LocalFileStorage(tmp_path, _ALLOWED_EXT, _MAX_SIZE)  # type: ignore[arg-type]
    project, document, version = _seed_version(uow_factory, storage)
    failing = _FailingUpsertIndex(real_chunk_index)

    service_v1 = _build_service(
        uow_factory,
        storage,
        ParserRegistry().get,
        RealChunker(chunk_size=64, chunk_overlap=8),
        failing,
    )
    service_v1.process_version(version.id)
    assert failing.upsert_calls == 1

    with uow_factory() as uow:
        v = uow.document_versions.get_by_version_id(version.id)
        assert v is not None
        assert v.parse_status is ParseStatus.READY
        assert v.index_status is IndexStatus.FAILED
        chunks = uow.chunks.list_by_version(version.id)

    assert len(chunks) >= 2
    # upsert 失败后 Qdrant 无该版本向量。
    assert _count(qdrant_client, collection_name) == 0

    # retry_index 切换为真实 ChunkIndex；Storage/Parser/Chunker 若被调用则测试失败。
    from _fakes import FakeSparseEncoder

    service_v2 = IngestionService(
        uow_factory=uow_factory,
        file_storage=_NoCallStorage(),
        parser_provider=_NoCallParserProvider(),
        chunker=_NoCallChunker(),
        embedding_gateway=FakeEmbeddingGateway(EMBED_DIM),
        chunk_index=real_chunk_index,
        stale_timeout=STALE_TIMEOUT,
        sparse_encoder=FakeSparseEncoder(),
        sparse_vector_writer=real_chunk_index,
    )
    service_v2.retry_index(version.id)

    with uow_factory() as uow:
        v = uow.document_versions.get_by_version_id(version.id)
        assert v is not None
        assert v.index_status is IndexStatus.READY
        chunks_after = uow.chunks.list_by_version(version.id)

    assert [c.id for c in chunks_after] == [c.id for c in chunks]
    assert _count(qdrant_client, collection_name) == len(chunks_after)


def test_soft_delete_triggers_qdrant_cleanup_outside_db_transaction(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
    qdrant_client: QdrantClient,
    collection_name: str,
    real_chunk_index: QdrantChunkIndex,
    tmp_path: object,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    storage = LocalFileStorage(tmp_path, _ALLOWED_EXT, _MAX_SIZE)  # type: ignore[arg-type]
    project, document, version = _seed_version(uow_factory, storage)
    service = _build_service(
        uow_factory,
        storage,
        ParserRegistry().get,
        RealChunker(chunk_size=64, chunk_overlap=8),
        real_chunk_index,
    )
    service.process_version(version.id)
    assert _count(qdrant_client, collection_name) > 0

    # 数据库软删除在独立短事务内提交。
    DocumentDeletionService(uow_factory=uow_factory).delete_document(project.id, document.id)
    with uow_factory() as uow:
        assert uow.documents.get_by_id(project.id, document.id) is None

    # 软删除已提交但 Qdrant 清理尚未执行，证明清理不在数据库事务内。
    assert _count(qdrant_client, collection_name) > 0

    # 通过真实 task 清理，build_chunk_index 路由到测试 collection。
    monkeypatch.setattr(tasks_module, "build_chunk_index", lambda: real_chunk_index)
    tasks_module.delete_document_index_task(project.id, document.id)

    doc_filter = Filter(
        must=[FieldCondition(key="document_id", match=MatchValue(value=str(document.id)))]
    )
    assert _count(qdrant_client, collection_name, doc_filter) == 0
    assert _count(qdrant_client, collection_name) == 0
