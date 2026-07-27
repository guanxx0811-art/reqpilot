"""Qdrant document-version scope 集成测试——服务端验证 project + version 过滤。"""

from __future__ import annotations

from collections.abc import Iterator
from uuid import uuid4

import pytest
from qdrant_client import QdrantClient

from reqpilot.application.ingestion.models import Chunk, make_chunk_id
from reqpilot.domain.retrieval import SparseVector
from reqpilot.infrastructure.vector.qdrant_chunk_index import QdrantChunkIndex

QDRANT_URL = "http://localhost:6333"
VECTOR_SIZE = 4

# 所有 chunks 用相同 dense 向量——保证 query _vec(15) 命中全部
_DENSE = [1.0, 0.0, 1.0, 0.0]
# 共享 sparse token——保证 query _sparse([99]) 命中全部
_SHARED_TOKEN = 99


def _vec_15() -> list[float]:
    return [1.0, 1.0, 1.0, 1.0]


def _sparse_99() -> SparseVector:
    return SparseVector(indices=[_SHARED_TOKEN], values=[1.0])


def _chunk(project_id, document_id, version_id, index, text="t") -> Chunk:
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
    idx = QdrantChunkIndex(
        client=qdrant_client, collection_name=collection_name, vector_size=VECTOR_SIZE
    )
    idx.ensure_collection()
    return idx


def _seed(index, pid, did_a1, did_a2, did_b1, pid_b):
    """ingest: A(vA1 2ch, vA2 2ch), B(vB1 1ch)。所有 chunks 共享 dense+sparse。"""
    chunks = [
        _chunk(pid, did_a1, did_a1, 0, "A1-0"),
        _chunk(pid, did_a1, did_a1, 1, "A1-1"),
        _chunk(pid, did_a2, did_a2, 0, "A2-0"),
        _chunk(pid, did_a2, did_a2, 1, "A2-1"),
    ]
    chunks_b = [_chunk(pid_b, did_b1, did_b1, 0, "B1-0")]
    all_chunks = chunks + chunks_b
    vectors = [_DENSE] * len(all_chunks)
    index.upsert_chunks(all_chunks, vectors)
    sp_vec = SparseVector(indices=[_SHARED_TOKEN], values=[1.0])
    index.upsert_sparse_vectors([c.id for c in all_chunks], [sp_vec] * len(all_chunks))


class TestDenseVersionScope:
    def test_empty_scope_has_a1_a2_not_b(self, index):
        pid, a1, a2, b1, p_b = uuid4(), uuid4(), uuid4(), uuid4(), uuid4()
        _seed(index, pid, a1, a2, b1, p_b)
        results = index.dense_search(pid, _vec_15(), 50)
        assert results
        versions = {r.document_version_id for r in results}
        assert a1 in versions
        assert a2 in versions
        assert all(r.project_id == pid for r in results)

    def test_scope_a1_nonempty_only_a1(self, index):
        pid, a1, a2, b1, p_b = uuid4(), uuid4(), uuid4(), uuid4(), uuid4()
        _seed(index, pid, a1, a2, b1, p_b)
        results = index.dense_search(pid, _vec_15(), 50, document_version_ids=(a1,))
        assert results
        assert all(r.document_version_id == a1 for r in results)

    def test_scope_a2_nonempty_only_a2(self, index):
        pid, a1, a2, b1, p_b = uuid4(), uuid4(), uuid4(), uuid4(), uuid4()
        _seed(index, pid, a1, a2, b1, p_b)
        results = index.dense_search(pid, _vec_15(), 50, document_version_ids=(a2,))
        assert results
        assert all(r.document_version_id == a2 for r in results)

    def test_scope_a1_a2_nonempty_both_present(self, index):
        pid, a1, a2, b1, p_b = uuid4(), uuid4(), uuid4(), uuid4(), uuid4()
        _seed(index, pid, a1, a2, b1, p_b)
        results = index.dense_search(pid, _vec_15(), 50, document_version_ids=(a1, a2))
        assert results
        versions = {r.document_version_id for r in results}
        assert a1 in versions
        assert a2 in versions

    def test_scope_unknown_returns_empty(self, index):
        pid, a1, a2, b1, p_b = uuid4(), uuid4(), uuid4(), uuid4(), uuid4()
        _seed(index, pid, a1, a2, b1, p_b)
        results = index.dense_search(pid, _vec_15(), 50, document_version_ids=(uuid4(),))
        assert results == []


class TestSparseVersionScope:
    def test_empty_scope_has_a1_a2_not_b(self, index):
        pid, a1, a2, b1, p_b = uuid4(), uuid4(), uuid4(), uuid4(), uuid4()
        _seed(index, pid, a1, a2, b1, p_b)
        results = index.sparse_search(pid, _sparse_99(), 50)
        assert results
        versions = {r.document_version_id for r in results}
        assert a1 in versions
        assert a2 in versions
        assert all(r.project_id == pid for r in results)

    def test_scope_a1_nonempty_only_a1(self, index):
        pid, a1, a2, b1, p_b = uuid4(), uuid4(), uuid4(), uuid4(), uuid4()
        _seed(index, pid, a1, a2, b1, p_b)
        results = index.sparse_search(pid, _sparse_99(), 50, document_version_ids=(a1,))
        assert results
        assert all(r.document_version_id == a1 for r in results)

    def test_scope_a2_nonempty_only_a2(self, index):
        pid, a1, a2, b1, p_b = uuid4(), uuid4(), uuid4(), uuid4(), uuid4()
        _seed(index, pid, a1, a2, b1, p_b)
        results = index.sparse_search(pid, _sparse_99(), 50, document_version_ids=(a2,))
        assert results
        assert all(r.document_version_id == a2 for r in results)

    def test_scope_a1_a2_nonempty_both_present(self, index):
        pid, a1, a2, b1, p_b = uuid4(), uuid4(), uuid4(), uuid4(), uuid4()
        _seed(index, pid, a1, a2, b1, p_b)
        results = index.sparse_search(pid, _sparse_99(), 50, document_version_ids=(a1, a2))
        assert results
        versions = {r.document_version_id for r in results}
        assert a1 in versions
        assert a2 in versions

    def test_scope_unknown_returns_empty(self, index):
        pid, a1, a2, b1, p_b = uuid4(), uuid4(), uuid4(), uuid4(), uuid4()
        _seed(index, pid, a1, a2, b1, p_b)
        results = index.sparse_search(pid, _sparse_99(), 50, document_version_ids=(uuid4(),))
        assert results == []
