"""Phase 3 B3 真实 PostgreSQL + Qdrant 联合 E2E 测试。

使用真实 PG（独立临时库 + 真实 commit）+ 真实 Qdrant（唯一 collection）
+ FakeEmbeddingGateway（hashlib）+ production LexicalSparseEncoder。
不调用真实外部 API。
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterator
from datetime import timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from alembic.config import Config as AlembicConfig
from qdrant_client import QdrantClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from reqpilot.application.ingestion.ingestion_service import IngestionService
from reqpilot.application.ingestion.models import Chunk, make_chunk_id
from reqpilot.application.ports.chunk_index import ChunkIndex
from reqpilot.application.ports.chunker import Chunker
from reqpilot.application.ports.document_parser import DocumentParser
from reqpilot.application.ports.file_storage import FileStorage
from reqpilot.application.retrieval.retrieval_service import RetrievalService
from reqpilot.application.retrieval.sparse_backfill_service import SparseBackfillService
from reqpilot.domain.document_versions.entity import DocumentVersion
from reqpilot.domain.documents.entity import Document
from reqpilot.domain.enums import DocumentType, IndexStatus, ParseStatus, SourceKind
from reqpilot.domain.errors import ChunkIndexError, SparseEncodingError
from reqpilot.domain.projects.entity import Project
from reqpilot.domain.retrieval import RetrievalQuery
from reqpilot.infrastructure.chunking.chunker import Chunker as RealChunker
from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from reqpilot.infrastructure.parsing.registry import ParserRegistry
from reqpilot.infrastructure.retrieval.lexical_sparse_encoder import LexicalSparseEncoder
from reqpilot.infrastructure.storage.local_file_storage import LocalFileStorage
from reqpilot.infrastructure.vector.qdrant_chunk_index import (
    SPARSE_VECTOR_NAME,
    QdrantChunkIndex,
)

QDRANT_URL = "http://localhost:6333"
VECTOR_SIZE = 4
STALE_TIMEOUT = timedelta(minutes=5)
ALLOWED_EXT = frozenset({"txt"})
MAX_SIZE = 20 * 1024 * 1024
SAMPLE_TEXT = (
    "需求评审第一段：系统应支持上传 PDF 与 DOCX 文档。\n"
    "第二段：解析后建立 chunk 与向量索引，检索必须按 project_id 隔离。\n"
    "第三段：删除文档时同步清理 Qdrant，不得残留旧向量。\n"
    "第四段：索引失败时保留 PostgreSQL chunks，恢复后仅从 PG 重建。\n"
    "第五段：所有结构化输出经 Pydantic 校验，高风险决策进入人工审核。\n"
)


class _DetEmbed:
    """SHA-256 确定性 dense embedding（跨进程稳定）。"""

    def __init__(self, dim: int = VECTOR_SIZE):
        self._dim = dim

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        out: list[list[float]] = []
        for t in texts:
            h = int.from_bytes(hashlib.sha256(t.encode()).digest()[:8], "little")
            v: list[float] = []
            for i in range(self._dim):
                v.append(float((h >> (i * 8)) & 0xFF) / 255.0)
            out.append(v)
        return out


# --- Qdrant fixtures ---


@pytest.fixture
def qdrant_client() -> Iterator[QdrantClient]:
    client = QdrantClient(url=QDRANT_URL)
    try:
        yield client
    finally:
        client.close()


@pytest.fixture
def collection_name(qdrant_client: QdrantClient) -> Iterator[str]:
    name = f"reqpilot_test_{uuid4().hex[:8]}"
    try:
        yield name
    finally:
        if qdrant_client.collection_exists(name):
            qdrant_client.delete_collection(name)


@pytest.fixture
def chunk_index(qdrant_client: QdrantClient, collection_name: str) -> QdrantChunkIndex:
    idx = QdrantChunkIndex(
        client=qdrant_client,
        collection_name=collection_name,
        vector_size=VECTOR_SIZE,
    )
    idx.ensure_collection()
    return idx


# --- default collection guard ---

DEFAULT_COL = "reqpilot_chunks"


@pytest.fixture(autouse=True)
def _guard_default_collection(qdrant_client: QdrantClient) -> Iterator[None]:
    existed = qdrant_client.collection_exists(DEFAULT_COL)
    count_before: int | None = (
        qdrant_client.count(DEFAULT_COL, exact=True).count if existed else None
    )
    yield
    exists_after = qdrant_client.collection_exists(DEFAULT_COL)
    if existed:
        assert exists_after, f"默认 {DEFAULT_COL} 被删除"
        count_after = qdrant_client.count(DEFAULT_COL, exact=True).count
        assert count_after == count_before, f"默认 {DEFAULT_COL} point count 变化"
    else:
        assert not exists_after, f"默认 {DEFAULT_COL} 被意外创建"


# --- 独立 PG 数据库 fixtures（E2E 真实 commit，不使用 savepoint） ---


@pytest.fixture
def _e2e_pg_session_factory(isolated_database_url: str) -> Iterator[sessionmaker[Session]]:
    """独立测试库的 session 工厂（真实 commit）。复用 isolated_database_url。"""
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
def e2e_uow_factory(
    _e2e_pg_session_factory: sessionmaker[Session],
) -> Callable[[], SqlAlchemyUnitOfWork]:
    """独立 PG 的 UoW 工厂——commit 真实落库，跨 UoW 可见。"""
    return lambda: SqlAlchemyUnitOfWork(_e2e_pg_session_factory)


# --- E2E helpers ---


def _seed_version_with_storage(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
    storage: LocalFileStorage,
    *,
    text: str = SAMPLE_TEXT,
) -> tuple[Project, Document, DocumentVersion]:
    """创建 Project/Document/Version 并落盘源快照、写回 storage_path。

    通过正式 repository/state API，不使用 entity 属性直接赋值。
    """
    with uow_factory() as uow:
        project = uow.projects.create(Project(name=f"e2e-proj-{uuid4().hex[:6]}"))
        document = uow.documents.create(
            Document(project_id=project.id, title=f"e2e-doc-{uuid4().hex[:6]}")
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


def _build_e2e_service(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
    storage: FileStorage,
    parser_provider: Callable[[DocumentType], DocumentParser],
    chunker: Chunker,
    chunk_index: ChunkIndex,
    sparse_encoder: object,
    sparse_vector_writer: object,
) -> IngestionService:
    """构建 IngestionService，可注入真实或失败的 encoder/writer。"""
    return IngestionService(
        uow_factory=uow_factory,
        file_storage=storage,
        parser_provider=parser_provider,
        chunker=chunker,
        embedding_gateway=_DetEmbed(dim=VECTOR_SIZE),
        chunk_index=chunk_index,
        stale_timeout=STALE_TIMEOUT,
        sparse_encoder=sparse_encoder,
        sparse_vector_writer=sparse_vector_writer,
    )


# --- 可控失败类 ---


class _FailingSparseEncoder:
    """encode_documents 始终抛 SparseEncodingError。"""

    @staticmethod
    def encode_documents(texts: list[str]) -> list[object]:
        raise SparseEncodingError("injected sparse encoding failure")

    @staticmethod
    def encode_query(text: str) -> object:
        raise SparseEncodingError("injected failure")


class _FailingSparseWriter:
    """upsert_sparse_vectors 始终抛 ChunkIndexError。"""

    @staticmethod
    def upsert_sparse_vectors(chunk_ids: list[UUID], vectors: list[object]) -> None:
        raise ChunkIndexError("injected sparse write failure")


# --- Qdrant 查询辅助 ---


def _count_points(qdrant_client: QdrantClient, collection: str) -> int:
    return qdrant_client.count(collection_name=collection, exact=True).count


def _scroll_points(qdrant_client: QdrantClient, collection: str) -> list[object]:
    points, _ = qdrant_client.scroll(
        collection_name=collection, limit=200, with_payload=True, with_vectors=True
    )
    return points


# --- helpers ---


def _create_entities(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
) -> tuple[UUID, UUID, UUID]:
    """创建 Project + Document + DocumentVersion，返回 (pid, did, vid)。"""
    pid, did, vid = uuid4(), uuid4(), uuid4()
    with uow_factory() as uow:
        uow.projects.create(Project(id=pid, name="E2E Test Project"))
        uow.documents.create(Document(id=did, project_id=pid, title="test.txt"))
        uow.document_versions.create(
            DocumentVersion(
                id=vid,
                project_id=pid,
                document_id=did,
                document_type=DocumentType.TXT,
                source_kind=SourceKind.FILE,
                version_number=1,
                filename="test.txt",
                storage_path="test.txt",
                parse_status=ParseStatus.PENDING,
                index_status=IndexStatus.NOT_INDEXED,
            )
        )
        uow.commit()
    return pid, did, vid


def _write_chunks_to_pg(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
    pid: UUID,
    did: UUID,
    vid: UUID,
    texts: list[str],
) -> list[Chunk]:
    """在 PG 中直接写入 chunks。"""
    chunks = [
        Chunk(
            id=make_chunk_id(vid, i),
            project_id=pid,
            document_id=did,
            document_version_id=vid,
            chunk_index=i,
            text=t,
            source_type="paragraph",
            char_count=len(t),
        )
        for i, t in enumerate(texts)
    ]
    with uow_factory() as uow:
        uow.chunks.replace_for_version(vid, chunks)
        uow.commit()
    return chunks


def _build_backfill_service(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
    chunk_index: QdrantChunkIndex,
) -> SparseBackfillService:
    return SparseBackfillService(
        uow_factory=uow_factory,
        sparse_encoder=LexicalSparseEncoder(k1=1.2),
        sparse_vector_writer=chunk_index,
    )


# --- 真实 backfill ---


def test_backfill_e2e(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
    qdrant_client: QdrantClient,
    collection_name: str,
    chunk_index: QdrantChunkIndex,
) -> None:
    """真实 backfill：dense-only point → 补写 text_sparse。"""
    pid, did, vid = _create_entities(uow_factory)
    texts = ["hello world", "foo bar baz"]
    chunks = _write_chunks_to_pg(uow_factory, pid, did, vid, texts)

    # 先只写 dense（模拟 Phase 2）
    emb = _DetEmbed()
    chunk_index.upsert_chunks(chunks, emb.embed(texts))

    # backfill
    backfill_svc = _build_backfill_service(uow_factory, chunk_index)
    n = backfill_svc.backfill_version(pid, vid)
    assert n == len(chunks)

    for chunk in chunks:
        retrieved = qdrant_client.retrieve(
            collection_name,
            ids=[str(chunk.id)],
            with_vectors=True,
            with_payload=True,
        )
        assert len(retrieved) == 1
        vec = retrieved[0].vector
        assert isinstance(vec, dict)
        assert "" in vec
        assert SPARSE_VECTOR_NAME in vec
        assert retrieved[0].payload["text"] == chunk.text

    # 幂等
    n2 = backfill_svc.backfill_version(pid, vid)
    assert n2 == len(chunks)

    # PG chunks 不变
    with uow_factory() as uow:
        pg_chunks = uow.chunks.list_by_version(vid)
        assert len(pg_chunks) == len(chunks)

    # 错误 project_id 拒绝
    from reqpilot.domain.errors import NotFoundError

    with pytest.raises(NotFoundError):
        backfill_svc.backfill_version(uuid4(), vid)


# --- project 隔离 ---


def test_project_isolation_e2e(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
    chunk_index: QdrantChunkIndex,
) -> None:
    """两个 project 各自有相似文本，查询只返回目标 project。"""
    pid_a, did_a, vid_a = _create_entities(uow_factory)
    pid_b, did_b, vid_b = _create_entities(uow_factory)

    chunks_a = _write_chunks_to_pg(uow_factory, pid_a, did_a, vid_a, ["系统需求分析文档"])
    chunks_b = _write_chunks_to_pg(uow_factory, pid_b, did_b, vid_b, ["系统需求分析文档"])

    emb = _DetEmbed()
    enc = LexicalSparseEncoder(k1=1.2)

    chunk_index.upsert_chunks(chunks_a, emb.embed(["系统需求分析文档"]))
    chunk_index.upsert_sparse_vectors(
        [c.id for c in chunks_a], enc.encode_documents(["系统需求分析文档"])
    )
    chunk_index.upsert_chunks(chunks_b, emb.embed(["系统需求分析文档"]))
    chunk_index.upsert_sparse_vectors(
        [c.id for c in chunks_b], enc.encode_documents(["系统需求分析文档"])
    )

    svc = RetrievalService(
        embedding_gateway=emb,
        sparse_encoder=enc,
        retrieval_index=chunk_index,
    )

    out_a = svc.search(RetrievalQuery(project_id=pid_a, text="需求分析"))
    assert all(s.project_id == pid_a for s in out_a)
    assert len(out_a) >= 1

    out_b = svc.search(RetrievalQuery(project_id=pid_b, text="需求分析"))
    assert all(s.project_id == pid_b for s in out_b)
    assert len(out_b) >= 1

    # RRF 可重复
    out_a2 = svc.search(RetrievalQuery(project_id=pid_a, text="需求分析"))
    assert [s.chunk_id for s in out_a] == [s.chunk_id for s in out_a2]


# ==================================================================
# E2E 1：成功摄入 — 实际 IngestionService 写入 PG chunks + Qdrant dense+sparse
# ==================================================================


def test_ingestion_writes_dense_and_sparse_e2e(
    e2e_uow_factory: Callable[[], SqlAlchemyUnitOfWork],
    qdrant_client: QdrantClient,
    collection_name: str,
    tmp_path: Path,
) -> None:
    """真实 IngestionService.process_version → PG READY + Qdrant dense+sparse。"""
    storage = LocalFileStorage(tmp_path, ALLOWED_EXT, MAX_SIZE)
    project, document, version = _seed_version_with_storage(e2e_uow_factory, storage)

    chunk_index = QdrantChunkIndex(
        client=qdrant_client,
        collection_name=collection_name,
        vector_size=VECTOR_SIZE,
    )
    sparse_encoder = LexicalSparseEncoder(k1=1.2)
    service = _build_e2e_service(
        e2e_uow_factory,
        storage,
        ParserRegistry().get,
        RealChunker(chunk_size=64, chunk_overlap=8),
        chunk_index,
        sparse_encoder,
        chunk_index,  # SparseVectorWriter = same QdrantChunkIndex
    )

    service.process_version(version.id)

    # --- 验证 PostgreSQL ---
    with e2e_uow_factory() as uow:
        v = uow.document_versions.get_by_version_id(version.id)
        assert v is not None
        assert v.parse_status is ParseStatus.READY, f"parse_status={v.parse_status}"
        assert v.index_status is IndexStatus.READY, f"index_status={v.index_status}"
        assert v.processing_token is None, "processing_token 应已清理"
        assert v.processing_started_at is None, "processing_started_at 应已清理"
        chunks = uow.chunks.list_by_version(version.id)

    assert len(chunks) >= 2, f"预期至少 2 个 chunk，实际 {len(chunks)}"
    for c in chunks:
        assert c.project_id == project.id
        assert c.document_id == document.id
        assert c.document_version_id == version.id

    # --- 验证 Qdrant：每个 PG chunk 都有对应 point ---
    points = _scroll_points(qdrant_client, collection_name)
    assert len(points) == len(chunks), f"Qdrant points {len(points)} != PG chunks {len(chunks)}"

    pg_chunk_ids = {str(c.id) for c in chunks}
    for point in points:
        pid_str = str(getattr(point, "id", ""))
        assert pid_str in pg_chunk_ids, f"Qdrant point {pid_str} 无对应 PG chunk"

        vectors = point.vector
        assert isinstance(vectors, dict), "point 应为 named vectors dict"
        assert "" in vectors, "缺少 unnamed dense vector"
        assert SPARSE_VECTOR_NAME in vectors, f"缺少 {SPARSE_VECTOR_NAME} sparse vector"

        payload = point.payload
        assert isinstance(payload, dict)
        assert payload["project_id"] == str(project.id)
        assert payload["document_id"] == str(document.id)
        assert payload["document_version_id"] == str(version.id)
        assert isinstance(payload["chunk_index"], int)
        assert isinstance(payload["text"], str) and len(payload["text"]) > 0
        assert isinstance(payload["char_count"], int) and payload["char_count"] > 0

    # --- 验证 RetrievalService 可查询 ---
    svc = RetrievalService(
        embedding_gateway=_DetEmbed(dim=VECTOR_SIZE),
        sparse_encoder=sparse_encoder,
        retrieval_index=chunk_index,
    )
    results = svc.search(RetrievalQuery(project_id=project.id, text="需求评审"))
    assert len(results) >= 1, "应至少返回 1 条结果"
    assert all(r.project_id == project.id for r in results)

    # --- 错误 project_id 返回空 ---
    empty = svc.search(RetrievalQuery(project_id=uuid4(), text="需求评审"))
    assert len(empty) == 0, "错误 project_id 应返回空结果"


# ==================================================================
# E2E 2：Sparse encoding 失败 — PG chunks 保留 + Qdrant sentinel 不变
# ==================================================================


def test_sparse_encoding_failure_preserves_pg_and_qdrant_e2e(
    e2e_uow_factory: Callable[[], SqlAlchemyUnitOfWork],
    qdrant_client: QdrantClient,
    collection_name: str,
    tmp_path: Path,
) -> None:
    """sparse encoding 失败时 PG chunks 保留、IndexStatus FAILED、Qdrant 不变。"""
    storage = LocalFileStorage(tmp_path, ALLOWED_EXT, MAX_SIZE)
    project, document, version = _seed_version_with_storage(e2e_uow_factory, storage)

    chunk_index = QdrantChunkIndex(
        client=qdrant_client,
        collection_name=collection_name,
        vector_size=VECTOR_SIZE,
    )

    # 第一步：正常摄入，让 PG 有 chunks、Qdrant 有 points
    ok_encoder = LexicalSparseEncoder(k1=1.2)
    ok_service = _build_e2e_service(
        e2e_uow_factory,
        storage,
        ParserRegistry().get,
        RealChunker(chunk_size=64, chunk_overlap=8),
        chunk_index,
        ok_encoder,
        chunk_index,
    )
    ok_service.process_version(version.id)

    with e2e_uow_factory() as uow:
        v = uow.document_versions.get_by_version_id(version.id)
        assert v is not None and v.index_status is IndexStatus.READY
        pg_chunks_before = uow.chunks.list_by_version(version.id)

    assert len(pg_chunks_before) >= 2
    initial_point_count = _count_points(qdrant_client, collection_name)
    assert initial_point_count >= 2

    # 记录 sentinel：每个 point 的 dense vector
    points_before = _scroll_points(qdrant_client, collection_name)
    sentinel_data: dict[str, list[float]] = {}
    for p in points_before:
        pid = str(getattr(p, "id", ""))
        vec = p.vector
        if isinstance(vec, dict):
            sentinel_data[pid] = list(vec.get("", []))
        else:
            sentinel_data[pid] = list(vec) if vec else []

    # 第二步：通过正式 repository 方法进入 retryable 状态
    # 先从 READY/READY reset_index → READY/NOT_INDEXED
    with e2e_uow_factory() as uow:
        uow.document_versions.reset_index(project.id, document.id, version.id)
        uow.commit()

    with e2e_uow_factory() as uow:
        v = uow.document_versions.get_by_version_id(version.id)
        assert v is not None
        assert v.parse_status is ParseStatus.READY
        assert v.index_status is IndexStatus.NOT_INDEXED
        assert v.processing_token is None

    # 第三步：使用 failing encoder 调用 retry_index
    failing_service = _build_e2e_service(
        e2e_uow_factory,
        storage,
        ParserRegistry().get,
        RealChunker(chunk_size=64, chunk_overlap=8),
        chunk_index,
        _FailingSparseEncoder(),
        chunk_index,
    )
    failing_service.retry_index(version.id)

    # --- 验证 PostgreSQL ---
    with e2e_uow_factory() as uow:
        v = uow.document_versions.get_by_version_id(version.id)
        assert v is not None
        assert v.parse_status is ParseStatus.READY, "parse_status 应保持 READY"
        assert v.index_status is IndexStatus.FAILED, (
            f"index_status 应为 FAILED，实际 {v.index_status}"
        )
        assert v.processing_token is None, "processing_token 应已清理"
        chunks_after = uow.chunks.list_by_version(version.id)

    assert len(chunks_after) == len(pg_chunks_before), "PG chunks 数量不得变化"
    assert [c.id for c in chunks_after] == [c.id for c in pg_chunks_before]

    # --- 验证 Qdrant sentinel 不变 ---
    points_after = _scroll_points(qdrant_client, collection_name)
    assert len(points_after) == initial_point_count, (
        f"Qdrant point 数量变化: {initial_point_count} → {len(points_after)}"
    )
    for p in points_after:
        pid = str(getattr(p, "id", ""))
        assert pid in sentinel_data, f"出现新 point {pid}"
        vec = p.vector
        if isinstance(vec, dict):
            dense = list(vec.get("", []))
        else:
            dense = list(vec) if vec else []
        assert dense == sentinel_data[pid], f"point {pid} dense vector 被修改"

    # 确认 sentinel 数量一致（双向）
    point_ids_after = {str(getattr(p, "id", "")) for p in points_after}
    assert point_ids_after == set(sentinel_data.keys()), "point ID 集合变化"


# ==================================================================
# E2E 3：Writer 失败 → retry_index 恢复完整 dense+sparse
# ==================================================================


def test_sparse_writer_failure_then_retry_restores_hybrid_index_e2e(
    e2e_uow_factory: Callable[[], SqlAlchemyUnitOfWork],
    qdrant_client: QdrantClient,
    collection_name: str,
    tmp_path: Path,
) -> None:
    """sparse writer 失败后 PG chunks 保留 → retry_index 恢复完整 hybrid index。"""
    storage = LocalFileStorage(tmp_path, ALLOWED_EXT, MAX_SIZE)
    project, document, version = _seed_version_with_storage(e2e_uow_factory, storage)

    chunk_index = QdrantChunkIndex(
        client=qdrant_client,
        collection_name=collection_name,
        vector_size=VECTOR_SIZE,
    )
    sparse_encoder = LexicalSparseEncoder(k1=1.2)

    # 第一次：sparse writer 失败
    failing_service = _build_e2e_service(
        e2e_uow_factory,
        storage,
        ParserRegistry().get,
        RealChunker(chunk_size=64, chunk_overlap=8),
        chunk_index,  # ChunkIndex: ensure / delete / dense upsert 正常
        sparse_encoder,
        _FailingSparseWriter(),  # SparseVectorWriter: 抛 ChunkIndexError
    )
    failing_service.process_version(version.id)

    # --- 验证第一次失败后 PG 状态 ---
    with e2e_uow_factory() as uow:
        v = uow.document_versions.get_by_version_id(version.id)
        assert v is not None
        assert v.parse_status is ParseStatus.READY, f"parse_status={v.parse_status}"
        assert v.index_status is IndexStatus.FAILED, f"index_status={v.index_status}"
        assert v.processing_token is None, "processing_token 应已清理"
        pg_chunks = uow.chunks.list_by_version(version.id)

    assert len(pg_chunks) >= 2, "PG chunks 必须保留"

    # --- 验证 Qdrant 有 dense-only points（dense upsert 成功，sparse write 失败） ---
    points_after_first = _scroll_points(qdrant_client, collection_name)
    assert len(points_after_first) == len(pg_chunks), (
        f"Qdrant 应有 {len(pg_chunks)} 个 dense point，实际 {len(points_after_first)}"
    )
    # 确认 point ID 与 PG chunks 一致
    point_ids_first = {str(getattr(p, "id", "")) for p in points_after_first}
    assert point_ids_first == {str(c.id) for c in pg_chunks}

    # 确认 payload 正确
    for p in points_after_first:
        assert p.payload["project_id"] == str(project.id)

    # 第二次：retry_index 使用真实 writer 恢复
    recovery_service = _build_e2e_service(
        e2e_uow_factory,
        storage,
        ParserRegistry().get,
        RealChunker(chunk_size=64, chunk_overlap=8),
        chunk_index,
        sparse_encoder,
        chunk_index,  # 全部真实
    )
    recovery_service.retry_index(version.id)

    # --- 验证 retry 后 PG 状态 ---
    with e2e_uow_factory() as uow:
        v = uow.document_versions.get_by_version_id(version.id)
        assert v is not None
        assert v.index_status is IndexStatus.READY, f"index_status={v.index_status}"
        assert v.processing_token is None
        chunks_final = uow.chunks.list_by_version(version.id)

    assert [c.id for c in chunks_final] == [c.id for c in pg_chunks]

    # --- 验证最终 Qdrant：每个 point 同时有 dense + sparse ---
    points_final = _scroll_points(qdrant_client, collection_name)
    assert len(points_final) == len(pg_chunks), (
        f"最终 Qdrant 应有 {len(pg_chunks)} 个 point，实际 {len(points_final)}"
    )

    for p in points_final:
        pid = str(getattr(p, "id", ""))
        vectors = p.vector
        assert isinstance(vectors, dict), f"point {pid} 应为 named vectors dict"
        assert "" in vectors, f"point {pid} 缺少 unnamed dense"
        assert SPARSE_VECTOR_NAME in vectors, f"point {pid} 缺少 text_sparse"
        assert p.payload["text"], f"point {pid} payload text 为空"

    # --- RetrievalService 可获得结果 ---
    svc = RetrievalService(
        embedding_gateway=_DetEmbed(dim=VECTOR_SIZE),
        sparse_encoder=sparse_encoder,
        retrieval_index=chunk_index,
    )
    results = svc.search(RetrievalQuery(project_id=project.id, text="需求评审"))
    assert len(results) >= 1

    # --- 幂等：重复 retry 不产生重复数据 ---
    recovery_service.retry_index(version.id)
    points_idempotent = _scroll_points(qdrant_client, collection_name)
    assert len(points_idempotent) == len(pg_chunks), "重复 retry 不得产生重复 point"
    assert {str(getattr(p, "id", "")) for p in points_idempotent} == {str(c.id) for c in pg_chunks}
