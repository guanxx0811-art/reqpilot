"""Phase 3 B3 真实 PostgreSQL + Qdrant 联合 E2E 测试。

使用真实 PG（共享测试库）+ 真实 Qdrant（唯一 reqpilot_test_<hex> collection）
+ FakeEmbeddingGateway（hashlib）+ production LexicalSparseEncoder。
不调用真实外部 API。
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterator
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from qdrant_client import QdrantClient

from reqpilot.application.ingestion.models import Chunk, make_chunk_id
from reqpilot.application.retrieval.retrieval_service import RetrievalService
from reqpilot.application.retrieval.sparse_backfill_service import SparseBackfillService
from reqpilot.domain.document_versions.entity import DocumentVersion
from reqpilot.domain.documents.entity import Document
from reqpilot.domain.enums import DocumentType, IndexStatus, ParseStatus, SourceKind
from reqpilot.domain.projects.entity import Project
from reqpilot.domain.retrieval import RetrievalQuery
from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from reqpilot.infrastructure.retrieval.lexical_sparse_encoder import LexicalSparseEncoder
from reqpilot.infrastructure.vector.qdrant_chunk_index import (
    SPARSE_VECTOR_NAME,
    QdrantChunkIndex,
)

QDRANT_URL = "http://localhost:6333"
VECTOR_SIZE = 4
STALE_TIMEOUT = timedelta(minutes=5)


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
