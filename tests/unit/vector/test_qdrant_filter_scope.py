"""Qdrant filter 结构单元测试——验证 _build_search_filter 返回的 Filter 内容。

payload 事实（来自 ingestion upsert 代码）:
  key="project_id",     value=str(UUID)
  key="document_version_id", value=str(UUID)
"""

from __future__ import annotations

from uuid import uuid4

from qdrant_client.http.models import FieldCondition, Filter, MatchAny, MatchValue

from reqpilot.infrastructure.vector.qdrant_chunk_index import QdrantChunkIndex
from tests.unit.vector.test_qdrant_chunk_index import (
    _FakeQdrantClient,
)


def _sparse(tokens):
    from reqpilot.domain.retrieval import SparseVector

    return SparseVector(indices=list(tokens), values=[1.0] * len(tokens))


class TestPayloadKeys:
    def test_payload_keys_match_ingestion(self) -> None:
        from reqpilot.application.ingestion.models import Chunk, make_chunk_id

        vid = uuid4()
        c = Chunk(
            id=make_chunk_id(vid, 0),
            project_id=uuid4(),
            document_id=uuid4(),
            document_version_id=vid,
            chunk_index=0,
            text="test text",
            source_type="pdf",
            char_count=9,
        )
        client = _FakeQdrantClient(exists=False)
        idx = QdrantChunkIndex(client=client, collection_name="c", vector_size=4)
        payload = idx._build_payload(c)
        assert payload["project_id"] == str(c.project_id)
        assert payload["document_version_id"] == str(c.document_version_id)


class TestFilterStructure:
    def _get_filter(self, client: _FakeQdrantClient) -> Filter:
        for c in client.calls:
            if c[0] == "query_points":
                return c[2]
        raise AssertionError("no query_points call found")

    def _make_index(self, client: _FakeQdrantClient) -> QdrantChunkIndex:
        return QdrantChunkIndex(client=client, collection_name="test", vector_size=4)

    @staticmethod
    def _normalize(f: Filter) -> tuple[tuple[str, str, object], ...]:
        """规范化 Filter 为可比较的不可变结构：(key, match_type, value)。"""
        result: list[tuple[str, str, object]] = []
        for cond in f.must:
            if isinstance(cond, FieldCondition):
                key = cond.key
                match = cond.match
                match_type = type(match).__name__
                if isinstance(match, MatchValue):
                    result.append((key, match_type, match.value))
                elif isinstance(match, MatchAny):
                    result.append((key, match_type, tuple(sorted(match.any))))
        return tuple(sorted(result))

    def test_empty_scope_only_project(self) -> None:
        client = _FakeQdrantClient(exists=False)
        idx = self._make_index(client)
        pid = uuid4()
        idx.dense_search(project_id=pid, query_vector=[0.1] * 4, limit=10, document_version_ids=())
        f = self._get_filter(client)
        keys = {c.key for c in f.must if isinstance(c, FieldCondition)}
        assert keys == {"project_id"}

    def test_empty_scope_project_match_value(self) -> None:
        client = _FakeQdrantClient(exists=False)
        idx = self._make_index(client)
        pid = uuid4()
        idx.dense_search(project_id=pid, query_vector=[0.1] * 4, limit=10, document_version_ids=())
        f = self._get_filter(client)
        for cond in f.must:
            if isinstance(cond, FieldCondition) and cond.key == "project_id":
                assert isinstance(cond.match, MatchValue)
                assert cond.match.value == str(pid)

    def test_empty_scope_no_version_field(self) -> None:
        client = _FakeQdrantClient(exists=False)
        idx = self._make_index(client)
        idx.dense_search(
            project_id=uuid4(), query_vector=[0.1] * 4, limit=10, document_version_ids=()
        )
        f = self._get_filter(client)
        keys = {c.key for c in f.must if isinstance(c, FieldCondition)}
        assert "document_version_id" not in keys

    def test_single_version_has_both_fields(self) -> None:
        client = _FakeQdrantClient(exists=False)
        idx = self._make_index(client)
        vid = uuid4()
        idx.dense_search(
            project_id=uuid4(), query_vector=[0.1] * 4, limit=10, document_version_ids=(vid,)
        )
        f = self._get_filter(client)
        keys = {c.key for c in f.must if isinstance(c, FieldCondition)}
        assert {"project_id", "document_version_id"} <= keys

    def test_single_version_match_any(self) -> None:
        client = _FakeQdrantClient(exists=False)
        idx = self._make_index(client)
        vid = uuid4()
        idx.dense_search(
            project_id=uuid4(), query_vector=[0.1] * 4, limit=10, document_version_ids=(vid,)
        )
        f = self._get_filter(client)
        for cond in f.must:
            if isinstance(cond, FieldCondition) and cond.key == "document_version_id":
                assert isinstance(cond.match, MatchAny)
                assert cond.match.any == [str(vid)]

    def test_multi_version_all_in_match_any(self) -> None:
        client = _FakeQdrantClient(exists=False)
        idx = self._make_index(client)
        v1, v2, v3 = uuid4(), uuid4(), uuid4()
        idx.dense_search(
            project_id=uuid4(),
            query_vector=[0.1] * 4,
            limit=10,
            document_version_ids=(v1, v2, v3),
        )
        f = self._get_filter(client)
        for cond in f.must:
            if isinstance(cond, FieldCondition) and cond.key == "document_version_id":
                assert isinstance(cond.match, MatchAny)
                assert set(cond.match.any) == {str(v1), str(v2), str(v3)}

    def test_dense_sparse_scoped_filter_identical(self) -> None:
        """dense/sparse scoped Filter 完整业务结构相等。"""
        from qdrant_client.http.models import Modifier, SparseIndexParams, SparseVectorParams

        client_d = _FakeQdrantClient(exists=False)
        client_s = _FakeQdrantClient(
            exists=False,
            sparse_vectors={
                "text_sparse": SparseVectorParams(index=SparseIndexParams(), modifier=Modifier.IDF)
            },
        )
        idx_d = self._make_index(client_d)
        idx_s = self._make_index(client_s)
        pid, v1, v2 = uuid4(), uuid4(), uuid4()
        idx_d.dense_search(
            project_id=pid, query_vector=[0.1] * 4, limit=10, document_version_ids=(v1, v2)
        )
        idx_s.sparse_search(
            project_id=pid, query_vector=_sparse([1]), limit=20, document_version_ids=(v1, v2)
        )
        nd = self._normalize(self._get_filter(client_d))
        ns = self._normalize(self._get_filter(client_s))
        assert nd == ns
        assert len(nd) == 2  # project + version

    def test_dense_sparse_empty_scope_filter_identical(self) -> None:
        """dense/sparse empty-scope Filter 完整业务结构相等。"""
        from qdrant_client.http.models import Modifier, SparseIndexParams, SparseVectorParams

        client_d = _FakeQdrantClient(exists=False)
        client_s = _FakeQdrantClient(
            exists=False,
            sparse_vectors={
                "text_sparse": SparseVectorParams(index=SparseIndexParams(), modifier=Modifier.IDF)
            },
        )
        idx_d = self._make_index(client_d)
        idx_s = self._make_index(client_s)
        pid = uuid4()
        idx_d.dense_search(
            project_id=pid, query_vector=[0.1] * 4, limit=10, document_version_ids=()
        )
        idx_s.sparse_search(
            project_id=pid, query_vector=_sparse([1]), limit=20, document_version_ids=()
        )
        nd = self._normalize(self._get_filter(client_d))
        ns = self._normalize(self._get_filter(client_s))
        assert nd == ns
        assert len(nd) == 1  # project only

    def test_scope_does_not_change_limit(self) -> None:
        client = _FakeQdrantClient(exists=False)
        idx = self._make_index(client)
        idx.dense_search(
            project_id=uuid4(), query_vector=[0.1] * 4, limit=42, document_version_ids=(uuid4(),)
        )
        for c in client.calls:
            if c[0] == "query_points":
                assert c[3] == 42  # limit
