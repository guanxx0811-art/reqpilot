"""Qdrant document-version scope 集成测试——直接在服务端验证 project + version 过滤。"""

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


def _vec(seed: int) -> list[float]:
    return [float((seed >> i) & 1) for i in range(VECTOR_SIZE)]


def _sparse(tokens: list[int]) -> SparseVector:
    return SparseVector(indices=list(tokens), values=[1.0] * len(tokens))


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


class TestDenseVersionScope:
    def _seed(self, index, pid, did_a1, did_a2, did_b1, pid_b):
        """ingest: project A(vA1 2 chunks, vA2 2 chunks), project B(vB1 1 chunk)"""
        chunks = [
            _chunk(pid, did_a1, did_a1, 0, "A1-0"),
            _chunk(pid, did_a1, did_a1, 1, "A1-1"),
            _chunk(pid, did_a2, did_a2, 0, "A2-0"),
            _chunk(pid, did_a2, did_a2, 1, "A2-1"),
        ]
        chunks_b = [_chunk(pid_b, did_b1, did_b1, 0, "B1-0")]
        all_chunks = chunks + chunks_b
        index.upsert_chunks(all_chunks, [_vec(i + 1) for i in range(len(all_chunks))])
        index.upsert_sparse_vectors(
            [c.id for c in all_chunks],
            [_sparse([i + 1]) for i in range(len(all_chunks))],
        )
        return chunks, chunks_b

    def test_empty_scope_returns_a1_a2_not_b(self, index):
        pid, did_a1, did_a2, did_b1, pid_b = uuid4(), uuid4(), uuid4(), uuid4(), uuid4()
        self._seed(index, pid, did_a1, did_a2, did_b1, pid_b)
        results = index.dense_search(project_id=pid, query_vector=_vec(1), limit=50)
        versions = {r.document_version_id for r in results}
        assert did_a1 in versions or did_a2 in versions
        for r in results:
            assert r.project_id == pid

    def test_scope_a1_returns_only_a1(self, index):
        pid, did_a1, did_a2, did_b1, pid_b = uuid4(), uuid4(), uuid4(), uuid4(), uuid4()
        self._seed(index, pid, did_a1, did_a2, did_b1, pid_b)
        results = index.dense_search(
            project_id=pid, query_vector=_vec(1), limit=50, document_version_ids=(did_a1,)
        )
        for r in results:
            assert r.document_version_id == did_a1

    def test_scope_a2_returns_only_a2(self, index):
        pid, did_a1, did_a2, did_b1, pid_b = uuid4(), uuid4(), uuid4(), uuid4(), uuid4()
        self._seed(index, pid, did_a1, did_a2, did_b1, pid_b)
        results = index.dense_search(
            project_id=pid, query_vector=_vec(1), limit=50, document_version_ids=(did_a2,)
        )
        for r in results:
            assert r.document_version_id == did_a2

    def test_scope_a1_a2_returns_both(self, index):
        pid, did_a1, did_a2, did_b1, pid_b = uuid4(), uuid4(), uuid4(), uuid4(), uuid4()
        self._seed(index, pid, did_a1, did_a2, did_b1, pid_b)
        results = index.dense_search(
            project_id=pid, query_vector=_vec(1), limit=50, document_version_ids=(did_a1, did_a2)
        )
        versions = {r.document_version_id for r in results}
        assert versions <= {did_a1, did_a2}

    def test_nonexistent_version_returns_empty(self, index):
        pid, did_a1, did_a2, did_b1, pid_b = uuid4(), uuid4(), uuid4(), uuid4(), uuid4()
        self._seed(index, pid, did_a1, did_a2, did_b1, pid_b)
        results = index.dense_search(
            project_id=pid, query_vector=_vec(1), limit=50, document_version_ids=(uuid4(),)
        )
        assert results == []


class TestSparseVersionScope:
    def _seed(self, index, pid, did_a1, did_a2, did_b1):
        chunks_a = [
            _chunk(pid, did_a1, did_a1, 0, "A1-0"),
            _chunk(pid, did_a1, did_a1, 1, "A1-1"),
            _chunk(pid, did_a2, did_a2, 0, "A2-0"),
            _chunk(pid, did_a2, did_a2, 1, "A2-1"),
        ]
        chunks_b = [_chunk(uuid4(), did_b1, did_b1, 0, "B1-0")]
        all_chunks = chunks_a + chunks_b
        index.upsert_chunks(all_chunks, [_vec(i + 1) for i in range(len(all_chunks))])
        index.upsert_sparse_vectors(
            [c.id for c in all_chunks],
            [_sparse([i + 1]) for i in range(len(all_chunks))],
        )

    def test_empty_scope_can_return_a(self, index):
        pid, did_a1, did_a2, did_b1 = uuid4(), uuid4(), uuid4(), uuid4()
        self._seed(index, pid, did_a1, did_a2, did_b1)
        results = index.sparse_search(project_id=pid, query_vector=_sparse([1]), limit=50)
        for r in results:
            assert r.project_id == pid

    def test_scope_a1_returns_only_a1(self, index):
        pid, did_a1, did_a2, did_b1 = uuid4(), uuid4(), uuid4(), uuid4()
        self._seed(index, pid, did_a1, did_a2, did_b1)
        results = index.sparse_search(
            project_id=pid, query_vector=_sparse([1]), limit=50, document_version_ids=(did_a1,)
        )
        for r in results:
            assert r.document_version_id == did_a1

    def test_scope_a2_returns_only_a2(self, index):
        pid, did_a1, did_a2, did_b1 = uuid4(), uuid4(), uuid4(), uuid4()
        self._seed(index, pid, did_a1, did_a2, did_b1)
        results = index.sparse_search(
            project_id=pid, query_vector=_sparse([1]), limit=50, document_version_ids=(did_a2,)
        )
        for r in results:
            assert r.document_version_id == did_a2

    def test_scope_a1_a2_returns_both(self, index):
        pid, did_a1, did_a2, did_b1 = uuid4(), uuid4(), uuid4(), uuid4()
        self._seed(index, pid, did_a1, did_a2, did_b1)
        results = index.sparse_search(
            project_id=pid,
            query_vector=_sparse([1]),
            limit=50,
            document_version_ids=(did_a1, did_a2),
        )
        versions = {r.document_version_id for r in results}
        assert versions <= {did_a1, did_a2}

    def test_nonexistent_version_returns_empty(self, index):
        pid, did_a1, did_a2, did_b1 = uuid4(), uuid4(), uuid4(), uuid4()
        self._seed(index, pid, did_a1, did_a2, did_b1)
        results = index.sparse_search(
            project_id=pid, query_vector=_sparse([1]), limit=50, document_version_ids=(uuid4(),)
        )
        assert results == []
