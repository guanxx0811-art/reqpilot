"""Phase 3 B3 混合检索真实集成测试。

使用真实 Qdrant + FakeEmbeddingGateway / FakeSparseEncoder（基于 hashlib，跨进程稳定）。
不调用真实外部 API。每测试使用唯一 reqpilot_test_<hex> collection。
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from uuid import UUID, uuid4

import pytest
from qdrant_client import QdrantClient

from reqpilot.application.ingestion.models import Chunk, make_chunk_id
from reqpilot.application.retrieval.retrieval_service import RetrievalService
from reqpilot.domain.document_versions.entity import DocumentVersion
from reqpilot.domain.enums import DocumentType, IndexStatus, ParseStatus, SourceKind
from reqpilot.domain.retrieval import RetrievalQuery, SparseVector
from reqpilot.infrastructure.vector.qdrant_chunk_index import (
    SPARSE_VECTOR_NAME,
    QdrantChunkIndex,
)

QDRANT_URL = "http://localhost:6333"
VECTOR_SIZE = 4
EMBED_DIM = VECTOR_SIZE


def _stable_hash(text: str) -> int:
    """SHA-256 稳定哈希，跨进程相同输入产生相同输出。"""
    return int.from_bytes(hashlib.sha256(text.encode("utf-8")).digest()[:8], "little")


# --- deterministic dense embedding ---
class _DetEmbed:
    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        out: list[list[float]] = []
        for t in texts:
            h = _stable_hash(t)
            v: list[float] = []
            for i in range(EMBED_DIM):
                v.append(float((h >> (i * 8)) & 0xFF) / 255.0)
            out.append(v)
        return out


# --- deterministic sparse encoder (hashlib-based) ---
class _DetSparseEncoder:
    def encode_documents(self, texts: list[str]) -> list[SparseVector]:
        result: list[SparseVector] = []
        for t in texts:
            result.append(self._encode(t))
        return result

    def encode_query(self, text: str) -> SparseVector:
        return self._encode(text)

    def _encode(self, text: str) -> SparseVector:
        tokens = text.casefold().split()
        indices: list[int] = []
        for t in tokens:
            idx = _stable_hash(f"det-{t}") & 0x7FFFFFFF
            indices.append(idx)
        indices = sorted(set(indices))
        return SparseVector(indices=indices, values=[1.0] * len(indices))


def _version(project_id: UUID, document_id: UUID) -> DocumentVersion:
    return DocumentVersion(
        project_id=project_id,
        document_id=document_id,
        document_type=DocumentType.TXT,
        source_kind=SourceKind.FILE,
        version_number=1,
        filename="test.txt",
        parse_status=ParseStatus.READY,
        index_status=IndexStatus.READY,
    )


def _chunk(version_id: UUID, project_id: UUID, document_id: UUID, idx: int, text: str) -> Chunk:
    return Chunk(
        id=make_chunk_id(version_id, idx),
        project_id=project_id,
        document_id=document_id,
        document_version_id=version_id,
        chunk_index=idx,
        text=text,
        source_type="paragraph",
        char_count=len(text),
    )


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
def index(qdrant_client: QdrantClient, collection_name: str) -> QdrantChunkIndex:
    idx = QdrantChunkIndex(
        client=qdrant_client,
        collection_name=collection_name,
        vector_size=VECTOR_SIZE,
    )
    idx.ensure_collection()
    return idx


# --- 默认 collection 保护 ---

DEFAULT_COL = "reqpilot_chunks"


@pytest.fixture(autouse=True)
def _guard_default_collection(
    qdrant_client: QdrantClient, request: pytest.FixtureRequest
) -> Iterator[None]:
    """验证测试不创建/删除/修改默认 reqpilot_chunks collection。"""
    existed_before = qdrant_client.collection_exists(DEFAULT_COL)
    count_before: int | None = None
    if existed_before:
        count_before = qdrant_client.count(DEFAULT_COL, exact=True).count
    yield
    exists_after = qdrant_client.collection_exists(DEFAULT_COL)
    if existed_before:
        assert exists_after, f"默认 collection {DEFAULT_COL} 被删除"
        count_after = qdrant_client.count(DEFAULT_COL, exact=True).count
        assert count_after == count_before, (
            f"默认 collection {DEFAULT_COL} point count 变化: {count_before} → {count_after}"
        )
    else:
        assert not exists_after, f"默认 collection {DEFAULT_COL} 被意外创建"


# --- tests ---


def test_ingestion_writes_both_dense_and_sparse(
    qdrant_client: QdrantClient,
    collection_name: str,
    index: QdrantChunkIndex,
) -> None:
    """摄入后 point 同时包含 unnamed dense 和 text_sparse。"""
    pid = uuid4()
    did = uuid4()
    vid = uuid4()
    chunk = _chunk(vid, pid, did, 0, "hello world test")

    emb = _DetEmbed()
    enc = _DetSparseEncoder()
    vectors = emb.embed([chunk.text])
    sp_vecs = enc.encode_documents([chunk.text])

    index.upsert_chunks([chunk], vectors)
    index.upsert_sparse_vectors([chunk.id], sp_vecs)

    retrieved = qdrant_client.retrieve(
        collection_name, ids=[str(chunk.id)], with_payload=True, with_vectors=True
    )
    assert len(retrieved) == 1
    point = retrieved[0]
    vectors = point.vector
    assert isinstance(vectors, dict)
    assert "" in vectors  # unnamed dense
    assert SPARSE_VECTOR_NAME in vectors  # text_sparse
    assert point.payload["text"] == "hello world test"


def test_retrieval_service_dense_and_sparse_search(
    qdrant_client: QdrantClient,
    collection_name: str,
    index: QdrantChunkIndex,
) -> None:
    """RetrievalService 双路检索 + RRF 融合。"""
    pid = uuid4()
    did = uuid4()
    vid = uuid4()

    c1 = _chunk(vid, pid, did, 0, "alpha beta gamma")
    c2 = _chunk(vid, pid, did, 1, "delta epsilon zeta")

    emb = _DetEmbed()
    enc = _DetSparseEncoder()

    index.upsert_chunks(
        [c1, c2],
        emb.embed([c1.text, c2.text]),
    )
    index.upsert_sparse_vectors(
        [c1.id, c2.id],
        enc.encode_documents([c1.text, c2.text]),
    )

    svc = RetrievalService(
        embedding_gateway=emb,
        sparse_encoder=enc,
        retrieval_index=index,
    )
    out = svc.search(RetrievalQuery(project_id=pid, text="alpha"))
    assert len(out) >= 1
    assert out[0].project_id == pid


def test_project_isolation_in_retrieval(
    qdrant_client: QdrantClient,
    collection_name: str,
    index: QdrantChunkIndex,
) -> None:
    """不同 project 间检索隔离。"""
    pid_a = uuid4()
    pid_b = uuid4()
    did = uuid4()

    c_a = _chunk(uuid4(), pid_a, did, 0, "alpha project a")
    c_b = _chunk(uuid4(), pid_b, did, 0, "alpha project b")

    emb = _DetEmbed()
    enc = _DetSparseEncoder()

    index.upsert_chunks([c_a, c_b], emb.embed([c_a.text, c_b.text]))
    index.upsert_sparse_vectors(
        [c_a.id, c_b.id],
        enc.encode_documents([c_a.text, c_b.text]),
    )

    svc = RetrievalService(
        embedding_gateway=emb,
        sparse_encoder=enc,
        retrieval_index=index,
    )
    out_a = svc.search(RetrievalQuery(project_id=pid_a, text="alpha"))
    assert all(s.project_id == pid_a for s in out_a)
    out_b = svc.search(RetrievalQuery(project_id=pid_b, text="alpha"))
    assert all(s.project_id == pid_b for s in out_b)


def test_backfill_adds_sparse_to_dense_only_point(
    qdrant_client: QdrantClient,
    collection_name: str,
    index: QdrantChunkIndex,
) -> None:
    """既有 dense-only point 经 backfill 获得 text_sparse。"""
    pid = uuid4()
    vid = uuid4()
    did = uuid4()
    chunk = _chunk(vid, pid, did, 0, "hello world")

    # 只写 dense（模拟 Phase 2）
    emb = _DetEmbed()
    index.upsert_chunks([chunk], emb.embed([chunk.text]))

    # 验证初始状态：只有 dense
    point_before = qdrant_client.retrieve(collection_name, ids=[str(chunk.id)], with_vectors=True)[
        0
    ]
    vectors_before = point_before.vector
    # unnamed dense 单独存在时返回 list（非 dict）
    assert isinstance(vectors_before, list)
    assert len(vectors_before) == VECTOR_SIZE

    # backfill sparse
    enc = _DetSparseEncoder()
    sp_vecs = enc.encode_documents([chunk.text])
    index.upsert_sparse_vectors([chunk.id], sp_vecs)

    # 验证 backfill 后
    point_after = qdrant_client.retrieve(
        collection_name, ids=[str(chunk.id)], with_vectors=True, with_payload=True
    )[0]
    vectors_after = point_after.vector
    assert isinstance(vectors_after, dict)
    assert "" in vectors_after  # dense 保留
    assert SPARSE_VECTOR_NAME in vectors_after  # sparse 已添加
    assert point_after.payload["text"] == "hello world"


def test_backfill_idempotent(
    qdrant_client: QdrantClient,
    collection_name: str,
    index: QdrantChunkIndex,
) -> None:
    """重复 backfill 幂等。"""
    pid = uuid4()
    vid = uuid4()
    did = uuid4()
    chunk = _chunk(vid, pid, did, 0, "hello")
    emb = _DetEmbed()
    enc = _DetSparseEncoder()

    index.upsert_chunks([chunk], emb.embed([chunk.text]))
    sp = enc.encode_documents([chunk.text])
    index.upsert_sparse_vectors([chunk.id], sp)
    # 第二次写入相同数据应无报错
    index.upsert_sparse_vectors([chunk.id], sp)


def test_rrf_output_deterministic(
    qdrant_client: QdrantClient,
    collection_name: str,
    index: QdrantChunkIndex,
) -> None:
    """RRF 融合输出确定。"""
    pid = uuid4()
    did = uuid4()
    vid = uuid4()
    c1 = _chunk(vid, pid, did, 0, "foo bar")
    c2 = _chunk(vid, pid, did, 1, "foo baz")
    emb = _DetEmbed()
    enc = _DetSparseEncoder()

    index.upsert_chunks([c1, c2], emb.embed([c1.text, c2.text]))
    index.upsert_sparse_vectors(
        [c1.id, c2.id],
        enc.encode_documents([c1.text, c2.text]),
    )

    svc = RetrievalService(
        embedding_gateway=emb,
        sparse_encoder=enc,
        retrieval_index=index,
    )
    out1 = svc.search(RetrievalQuery(project_id=pid, text="foo"))
    out2 = svc.search(RetrievalQuery(project_id=pid, text="foo"))
    assert [s.chunk_id for s in out1] == [s.chunk_id for s in out2]
    assert [s.score for s in out1] == [s.score for s in out2]


def test_default_collection_not_touched(qdrant_client: QdrantClient) -> None:
    """默认 reqpilot_chunks 未被测试创建或修改。"""
    assert not qdrant_client.collection_exists("reqpilot_chunks")


def test_empty_sparse_query_runs_dense_only(
    qdrant_client: QdrantClient,
    collection_name: str,
    index: QdrantChunkIndex,
) -> None:
    """空 sparse query 不调用 sparse_search 但仍执行 dense+RFF。"""
    pid = uuid4()
    did = uuid4()
    vid = uuid4()
    chunk = _chunk(vid, pid, did, 0, "test chunk content")
    emb = _DetEmbed()
    enc = _DetSparseEncoder()

    index.upsert_chunks([chunk], emb.embed([chunk.text]))
    index.upsert_sparse_vectors([chunk.id], enc.encode_documents([chunk.text]))

    # 空 query sparse encoder
    class _EmptySparseEncoder:
        def encode_documents(self, texts: list[str]) -> list[SparseVector]:
            return [SparseVector(indices=[1], values=[1.0]) for _ in texts]

        def encode_query(self, text: str) -> SparseVector:
            return SparseVector(indices=[], values=[])

    svc = RetrievalService(
        embedding_gateway=emb,
        sparse_encoder=_EmptySparseEncoder(),
        retrieval_index=index,
    )
    out = svc.search(RetrievalQuery(project_id=pid, text="???"))
    assert len(out) >= 1
    assert out[0].project_id == pid
