"""Phase 3 B2 Qdrant 混合检索真实集成测试。

仅依赖真实 Qdrant 容器（localhost:6333），不连接 PostgreSQL，不调用真实
embedding/LLM/rerank。每测试使用唯一 reqpilot_test_<hex> collection，结束删除，
不触碰默认 reqpilot_chunks。dense 向量与 sparse 向量均使用确定性构造。
"""

from __future__ import annotations

from collections.abc import Iterator
from uuid import UUID, uuid4

import pytest
from qdrant_client import QdrantClient
from qdrant_client.http.models import Distance, SparseIndexParams, SparseVectorParams, VectorParams

from reqpilot.application.ingestion.models import Chunk, make_chunk_id
from reqpilot.domain.errors import ChunkIndexError, RetrievalSchemaError
from reqpilot.domain.retrieval import SparseVector
from reqpilot.infrastructure.vector.qdrant_chunk_index import (
    SPARSE_VECTOR_NAME,
    QdrantChunkIndex,
)

QDRANT_URL = "http://localhost:6333"
VECTOR_SIZE = 4


def _vec(seed: int) -> list[float]:
    """确定性 VECTOR_SIZE 维单位/非负向量；seed>=1。"""
    assert seed >= 1
    return [float((seed >> i) & 1) for i in range(VECTOR_SIZE)]


def _sparse(tokens: list[int]) -> SparseVector:
    """确定性 sparse vector：每个 token 权重固定为 1.0。"""
    return SparseVector(indices=list(tokens), values=[1.0] * len(tokens))


def _chunk(
    *,
    project_id: UUID,
    document_id: UUID,
    version_id: UUID,
    index: int,
    text: str,
) -> Chunk:
    return Chunk(
        id=make_chunk_id(version_id, index),
        project_id=project_id,
        document_id=document_id,
        document_version_id=version_id,
        chunk_index=index,
        text=text,
        source_type="paragraph",
        char_count=len(text),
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
    name = f"reqpilot_test_{uuid4().hex[:8]}"
    try:
        yield name
    finally:
        if qdrant_client.collection_exists(name):
            qdrant_client.delete_collection(name)


@pytest.fixture
def index(qdrant_client: QdrantClient, collection_name: str) -> QdrantChunkIndex:
    return QdrantChunkIndex(
        client=qdrant_client,
        collection_name=collection_name,
        vector_size=VECTOR_SIZE,
    )


def test_new_collection_has_dense_and_sparse_schema(
    qdrant_client: QdrantClient, collection_name: str, index: QdrantChunkIndex
) -> None:
    index.ensure_collection()
    info = qdrant_client.get_collection(collection_name)
    vp = info.config.params.vectors
    assert isinstance(vp, VectorParams)
    assert vp.size == VECTOR_SIZE
    assert vp.distance == Distance.COSINE
    sparse = info.config.params.sparse_vectors
    assert SPARSE_VECTOR_NAME in sparse
    assert sparse[SPARSE_VECTOR_NAME].modifier.value == "idf"


def test_sparse_write_preserves_dense_and_payload(
    qdrant_client: QdrantClient, collection_name: str, index: QdrantChunkIndex
) -> None:
    index.ensure_collection()
    project_id = uuid4()
    document_id = uuid4()
    version_id = uuid4()
    chunk = _chunk(
        project_id=project_id,
        document_id=document_id,
        version_id=version_id,
        index=0,
        text="alpha chunk",
    )
    index.upsert_chunks([chunk], [_vec(1)])

    index.upsert_sparse_vectors([chunk.id], [_sparse([10, 20])])

    retrieved = qdrant_client.retrieve(
        collection_name, ids=[str(chunk.id)], with_payload=True, with_vectors=True
    )
    assert len(retrieved) == 1
    point = retrieved[0]
    # payload 完整保留
    assert point.payload["text"] == "alpha chunk"
    assert point.payload["project_id"] == str(project_id)
    # dense vector 保留（unnamed 存为 "" 键）
    vectors = point.vector
    assert isinstance(vectors, dict)
    assert "" in vectors
    assert len(vectors[""]) == VECTOR_SIZE
    assert SPARSE_VECTOR_NAME in vectors


def test_sparse_search_returns_scored_chunk(
    qdrant_client: QdrantClient, collection_name: str, index: QdrantChunkIndex
) -> None:
    index.ensure_collection()
    project_id = uuid4()
    document_id = uuid4()
    version_id = uuid4()
    match = _chunk(
        project_id=project_id,
        document_id=document_id,
        version_id=version_id,
        index=0,
        text="match chunk",
    )
    other = _chunk(
        project_id=project_id,
        document_id=document_id,
        version_id=version_id,
        index=1,
        text="other chunk",
    )
    index.upsert_chunks([match, other], [_vec(1), _vec(2)])
    index.upsert_sparse_vectors([match.id, other.id], [_sparse([10, 20]), _sparse([30])])

    out = index.sparse_search(project_id, _sparse([10, 20]), 5)
    assert out
    top = out[0]
    assert top.chunk_id == match.id
    assert top.project_id == project_id
    assert top.document_id == document_id
    assert top.document_version_id == version_id
    assert top.text == "match chunk"
    assert top.score > 0.0
    assert top.chunk_index == 0


def test_dense_search_still_works(
    qdrant_client: QdrantClient, collection_name: str, index: QdrantChunkIndex
) -> None:
    index.ensure_collection()
    project_id = uuid4()
    document_id = uuid4()
    version_id = uuid4()
    chunk = _chunk(
        project_id=project_id,
        document_id=document_id,
        version_id=version_id,
        index=0,
        text="dense target",
    )
    index.upsert_chunks([chunk], [_vec(1)])
    index.upsert_sparse_vectors([chunk.id], [_sparse([10])])

    out = index.dense_search(project_id, _vec(1), 5)
    assert len(out) == 1
    assert out[0].chunk_id == chunk.id
    assert out[0].score == pytest.approx(1.0)


def test_both_searches_enforce_project_isolation(
    qdrant_client: QdrantClient, collection_name: str, index: QdrantChunkIndex
) -> None:
    index.ensure_collection()
    project_a = uuid4()
    project_b = uuid4()
    document_id = uuid4()
    version_a = uuid4()
    version_b = uuid4()
    chunk_a = _chunk(
        project_id=project_a, document_id=document_id, version_id=version_a, index=0, text="a"
    )
    chunk_b = _chunk(
        project_id=project_b, document_id=document_id, version_id=version_b, index=0, text="b"
    )
    index.upsert_chunks([chunk_a, chunk_b], [_vec(1), _vec(1)])
    index.upsert_sparse_vectors([chunk_a.id, chunk_b.id], [_sparse([10, 20]), _sparse([10, 20])])

    dense_a = index.dense_search(project_a, _vec(1), 5)
    dense_b = index.dense_search(project_b, _vec(1), 5)
    assert {s.chunk_id for s in dense_a} == {chunk_a.id}
    assert {s.chunk_id for s in dense_b} == {chunk_b.id}

    sparse_a = index.sparse_search(project_a, _sparse([10, 20]), 5)
    sparse_b = index.sparse_search(project_b, _sparse([10, 20]), 5)
    assert {s.chunk_id for s in sparse_a} == {chunk_a.id}
    assert {s.chunk_id for s in sparse_b} == {chunk_b.id}


def test_sparse_search_on_collection_without_sparse_raises(
    qdrant_client: QdrantClient, collection_name: str
) -> None:
    # 模拟 Phase 2 既有 collection：仅 dense，无 sparse schema。
    qdrant_client.create_collection(
        collection_name,
        vectors_config=VectorParams(size=VECTOR_SIZE, distance=Distance.COSINE),
    )
    index = QdrantChunkIndex(
        client=qdrant_client, collection_name=collection_name, vector_size=VECTOR_SIZE
    )
    with pytest.raises(RetrievalSchemaError):
        index.sparse_search(uuid4(), _sparse([1]), 5)


def test_upgrade_sparse_schema_absent_raises_rebuild_required(
    qdrant_client: QdrantClient, collection_name: str
) -> None:
    # Qdrant v1.18.3 不支持向既有 collection 动态新增 sparse vector field；
    # upgrade_sparse_schema 必须抛 RetrievalSchemaError，且不得修改/删除 collection。
    qdrant_client.create_collection(
        collection_name,
        vectors_config=VectorParams(size=VECTOR_SIZE, distance=Distance.COSINE),
    )
    index = QdrantChunkIndex(
        client=qdrant_client, collection_name=collection_name, vector_size=VECTOR_SIZE
    )
    with pytest.raises(RetrievalSchemaError):
        index.upgrade_sparse_schema()
    # collection 仍存在且仍无 sparse schema
    assert qdrant_client.collection_exists(collection_name)
    info = qdrant_client.get_collection(collection_name)
    assert info.config.params.sparse_vectors in (None, {})


def test_upgrade_sparse_schema_idempotent_when_present(
    qdrant_client: QdrantClient, collection_name: str, index: QdrantChunkIndex
) -> None:
    index.ensure_collection()  # 新建即含 sparse
    index.upgrade_sparse_schema()  # 幂等，不抛错
    info = qdrant_client.get_collection(collection_name)
    assert SPARSE_VECTOR_NAME in info.config.params.sparse_vectors


def test_delete_version_removes_sparse_vector_with_point(
    qdrant_client: QdrantClient, collection_name: str, index: QdrantChunkIndex
) -> None:
    index.ensure_collection()
    project_id = uuid4()
    document_id = uuid4()
    version_id = uuid4()
    chunk = _chunk(
        project_id=project_id,
        document_id=document_id,
        version_id=version_id,
        index=0,
        text="doomed",
    )
    index.upsert_chunks([chunk], [_vec(1)])
    index.upsert_sparse_vectors([chunk.id], [_sparse([10])])

    index.delete_document_version(project_id, version_id)

    assert qdrant_client.count(collection_name, exact=True).count == 0
    # sparse_search 在删除后无命中
    out = index.sparse_search(project_id, _sparse([10]), 5)
    assert out == []


def test_sparse_search_without_idf_raises(
    qdrant_client: QdrantClient, collection_name: str
) -> None:
    """text_sparse 存在但未启用 IDF → sparse_search 抛 RetrievalSchemaError。"""
    qdrant_client.create_collection(
        collection_name,
        vectors_config=VectorParams(size=VECTOR_SIZE, distance=Distance.COSINE),
        sparse_vectors_config={
            SPARSE_VECTOR_NAME: SparseVectorParams(index=SparseIndexParams()),
        },
    )
    index = QdrantChunkIndex(
        client=qdrant_client, collection_name=collection_name, vector_size=VECTOR_SIZE
    )
    with pytest.raises(RetrievalSchemaError):
        index.sparse_search(uuid4(), _sparse([1]), 5)


def test_upsert_sparse_vectors_without_idf_raises(
    qdrant_client: QdrantClient, collection_name: str
) -> None:
    """text_sparse 存在但未启用 IDF → upsert_sparse_vectors 抛 RetrievalSchemaError。"""
    qdrant_client.create_collection(
        collection_name,
        vectors_config=VectorParams(size=VECTOR_SIZE, distance=Distance.COSINE),
        sparse_vectors_config={
            SPARSE_VECTOR_NAME: SparseVectorParams(index=SparseIndexParams()),
        },
    )
    index = QdrantChunkIndex(
        client=qdrant_client, collection_name=collection_name, vector_size=VECTOR_SIZE
    )
    with pytest.raises(RetrievalSchemaError):
        index.upsert_sparse_vectors([uuid4()], [_sparse([1])])


def test_upsert_sparse_vectors_count_mismatch_raises(
    qdrant_client: QdrantClient, collection_name: str, index: QdrantChunkIndex
) -> None:
    index.ensure_collection()
    with pytest.raises(ChunkIndexError):
        index.upsert_sparse_vectors([uuid4(), uuid4()], [_sparse([1])])
