"""QdrantChunkIndex 单元测试，使用 fake client，不连接真实 Qdrant。"""

from __future__ import annotations

import json
from uuid import UUID, uuid4

import pytest
from qdrant_client.http.models import (
    Distance,
    Filter,
    Modifier,
    SparseVectorParams,
    VectorParams,
)

from reqpilot.application.ingestion.models import Chunk, make_chunk_id
from reqpilot.domain.errors import ChunkIndexError, RetrievalSchemaError
from reqpilot.domain.retrieval import SparseVector
from reqpilot.infrastructure.vector.qdrant_chunk_index import (
    SPARSE_VECTOR_NAME,
    QdrantChunkIndex,
)


def _make_chunk(vid: UUID, chunk_index: int, **overrides: object) -> Chunk:
    defaults: dict[str, object] = {
        "id": make_chunk_id(vid, chunk_index),
        "project_id": uuid4(),
        "document_id": uuid4(),
        "document_version_id": vid,
        "chunk_index": chunk_index,
        "text": "hello",
        "source_type": "paragraph",
        "char_count": 5,
    }
    defaults.update(overrides)
    return Chunk(**defaults)  # type: ignore[arg-type]


class _FakeCollectionInfo:
    def __init__(
        self,
        size: int,
        distance: Distance,
        sparse_vectors: dict[str, SparseVectorParams] | None = None,
    ) -> None:
        vp = VectorParams(size=size, distance=distance)
        sv = sparse_vectors

        class _Params:
            vectors = vp
            sparse_vectors = sv

        class _Config:
            params = _Params()

        self.config = _Config()


class _FakePoint:
    def __init__(self, point_id: str, payload: dict[str, object], score: float = 0.0) -> None:
        self.id = point_id
        self.payload = payload
        self.score = score


class _FakeQueryResponse:
    def __init__(self, points: list[_FakePoint]) -> None:
        self.points = points


def _idf_sparse_params() -> SparseVectorParams:
    from qdrant_client.http.models import SparseIndexParams

    return SparseVectorParams(index=SparseIndexParams(), modifier=Modifier.IDF)


class _FakeQdrantClient:
    def __init__(
        self,
        *,
        exists: bool = False,
        info_size: int = 1024,
        info_distance: Distance = Distance.COSINE,
        search_points: list[_FakePoint] | None = None,
        sparse_vectors: dict[str, SparseVectorParams] | None = None,
    ) -> None:
        self._exists = exists
        self._info_size = info_size
        self._info_distance = info_distance
        self._info = _FakeCollectionInfo(info_size, info_distance, sparse_vectors)
        self._search_points = list(search_points) if search_points else []
        self.calls: list[tuple] = []
        self.upserted: list[object] = []
        self.updated_vectors: list[object] = []
        self.last_sparse_config: dict[str, SparseVectorParams] | None = None

    def collection_exists(self, name: str) -> bool:
        self.calls.append(("collection_exists", name))
        return self._exists

    def get_collection(self, name: str) -> _FakeCollectionInfo:
        self.calls.append(("get_collection", name))
        return self._info

    def create_collection(
        self,
        name: str,
        *,
        vectors_config: object = None,
        sparse_vectors_config: dict[str, SparseVectorParams] | None = None,
        **kw: object,
    ) -> None:
        self.calls.append(("create_collection", name, vectors_config))
        self.last_sparse_config = sparse_vectors_config
        if sparse_vectors_config:
            self._info = _FakeCollectionInfo(
                self._info_size, self._info_distance, sparse_vectors_config
            )

    def update_collection(
        self,
        name: str,
        *,
        sparse_vectors_config: dict[str, SparseVectorParams] | None = None,
        **kw: object,
    ) -> None:
        self.calls.append(("update_collection", name, sparse_vectors_config))
        if sparse_vectors_config:
            self._info = _FakeCollectionInfo(
                self._info_size, self._info_distance, sparse_vectors_config
            )

    def upsert(self, name: str, *, points: list[object], wait: bool = True, **kw: object) -> None:
        self.calls.append(("upsert", name, wait))
        self.upserted.extend(points)

    def update_vectors(
        self, name: str, *, points: list[object], wait: bool = True, **kw: object
    ) -> None:
        self.calls.append(("update_vectors", name, wait))
        self.updated_vectors.extend(points)

    def query_points(
        self,
        name: str,
        *,
        query: object = None,
        query_filter: object = None,
        limit: int | None = None,
        using: str | None = None,
        **kw: object,
    ) -> _FakeQueryResponse:
        self.calls.append(("query_points", name, query_filter, limit, using))
        return _FakeQueryResponse(list(self._search_points))

    def delete(
        self, name: str, *, points_selector: object, wait: bool = True, **kw: object
    ) -> None:
        self.calls.append(("delete", name, points_selector, wait))


def _filter_keys(flt: Filter) -> set[str]:
    assert flt.must is not None
    return {fc.key for fc in flt.must}


def test_construct_makes_no_network_call() -> None:
    client = _FakeQdrantClient()
    QdrantChunkIndex(client=client, vector_size=1024)
    assert client.calls == []


def test_ensure_collection_creates_with_correct_params() -> None:
    client = _FakeQdrantClient(exists=False)
    idx = QdrantChunkIndex(client=client, vector_size=1024)
    idx.ensure_collection()
    create_calls = [c for c in client.calls if c[0] == "create_collection"]
    assert len(create_calls) == 1
    _, name, vc = create_calls[0]
    assert name == "reqpilot_chunks"
    assert isinstance(vc, VectorParams)
    assert vc.size == 1024
    assert vc.distance == Distance.COSINE


def test_ensure_collection_idempotent_when_matching() -> None:
    client = _FakeQdrantClient(exists=True, info_size=1024, info_distance=Distance.COSINE)
    idx = QdrantChunkIndex(client=client, vector_size=1024)
    idx.ensure_collection()
    assert not any(c[0] == "create_collection" for c in client.calls)


def test_ensure_collection_fails_on_dimension_mismatch() -> None:
    client = _FakeQdrantClient(exists=True, info_size=512, info_distance=Distance.COSINE)
    idx = QdrantChunkIndex(client=client, vector_size=1024)
    with pytest.raises(ChunkIndexError):
        idx.ensure_collection()
    assert not any(c[0] == "create_collection" for c in client.calls)


def test_upsert_uses_chunk_id_and_payload() -> None:
    client = _FakeQdrantClient()
    idx = QdrantChunkIndex(client=client, vector_size=4)
    vid = uuid4()
    chunk = _make_chunk(vid, 0)
    idx.upsert_chunks([chunk], [[0.1, 0.2, 0.3, 0.4]])
    assert len(client.upserted) == 1
    point = client.upserted[0]
    assert point.id == str(chunk.id)  # type: ignore[attr-defined]
    payload = point.payload  # type: ignore[attr-defined]
    assert payload["project_id"] == str(chunk.project_id)
    assert payload["document_id"] == str(chunk.document_id)
    assert payload["document_version_id"] == str(chunk.document_version_id)
    assert payload["chunk_index"] == 0
    assert payload["text"] == chunk.text
    assert payload["source_type"] == chunk.source_type
    assert payload["char_count"] == 5
    assert payload["heading_path"] == []


def test_payload_metadata_json_serializable() -> None:
    client = _FakeQdrantClient()
    idx = QdrantChunkIndex(client=client, vector_size=4)
    vid = uuid4()
    chunk = _make_chunk(vid, 0, source_metadata={"a": [1, 2], "b": {"c": "x"}})
    idx.upsert_chunks([chunk], [[0.1, 0.2, 0.3, 0.4]])
    payload = client.upserted[0].payload  # type: ignore[attr-defined]
    assert payload["source_metadata"] == {"a": [1, 2], "b": {"c": "x"}}
    assert json.dumps(payload["source_metadata"]) is not None


def test_upsert_rejects_count_mismatch() -> None:
    client = _FakeQdrantClient()
    idx = QdrantChunkIndex(client=client, vector_size=4)
    vid = uuid4()
    chunk = _make_chunk(vid, 0)
    with pytest.raises(ChunkIndexError):
        idx.upsert_chunks([chunk], [])
    assert client.upserted == []


def test_upsert_rejects_wrong_dimension() -> None:
    client = _FakeQdrantClient()
    idx = QdrantChunkIndex(client=client, vector_size=4)
    vid = uuid4()
    chunk = _make_chunk(vid, 0)
    with pytest.raises(ChunkIndexError):
        idx.upsert_chunks([chunk], [[0.1, 0.2]])


def test_search_enforces_project_id_filter() -> None:
    client = _FakeQdrantClient()
    idx = QdrantChunkIndex(client=client, vector_size=4)
    vid = uuid4()
    chunk = _make_chunk(vid, 0)
    idx.upsert_chunks([chunk], [[0.1, 0.2, 0.3, 0.4]])
    client._search_points = [
        _FakePoint(str(chunk.id), dict(client.upserted[0].payload))  # type: ignore[attr-defined]
    ]
    out = idx.search(chunk.project_id, [0.1, 0.2, 0.3, 0.4], 5)
    assert len(out) == 1
    assert out[0].id == chunk.id
    qp = [c for c in client.calls if c[0] == "query_points"][0]
    flt = qp[2]
    assert isinstance(flt, Filter)
    assert "project_id" in _filter_keys(flt)
    assert qp[3] == 5


def test_delete_document_version_filters_project_and_version() -> None:
    client = _FakeQdrantClient()
    idx = QdrantChunkIndex(client=client, vector_size=4)
    pid, vid = uuid4(), uuid4()
    idx.delete_document_version(pid, vid)
    del_calls = [c for c in client.calls if c[0] == "delete"]
    assert len(del_calls) == 1
    flt = del_calls[0][2]
    assert isinstance(flt, Filter)
    assert _filter_keys(flt) == {"project_id", "document_version_id"}
    vals = {fc.key: fc.match.value for fc in flt.must}  # type: ignore[union-attr]
    assert vals["project_id"] == str(pid)
    assert vals["document_version_id"] == str(vid)


def test_delete_document_filters_project_and_document() -> None:
    client = _FakeQdrantClient()
    idx = QdrantChunkIndex(client=client, vector_size=4)
    pid, did = uuid4(), uuid4()
    idx.delete_document(pid, did)
    del_calls = [c for c in client.calls if c[0] == "delete"]
    assert len(del_calls) == 1
    flt = del_calls[0][2]
    assert isinstance(flt, Filter)
    assert _filter_keys(flt) == {"project_id", "document_id"}


def test_underlying_exception_converted() -> None:
    class _BoomClient(_FakeQdrantClient):
        def collection_exists(self, name: str) -> bool:
            raise RuntimeError("boom http://secret:pass@host payload-leak")

    client = _BoomClient()
    idx = QdrantChunkIndex(client=client, vector_size=1024)
    with pytest.raises(ChunkIndexError) as exc:
        idx.ensure_collection()
    msg = str(exc.value)
    assert "boom" not in msg
    assert "secret" not in msg
    assert "payload-leak" not in msg
    assert exc.value.__cause__ is None


def test_rejects_blank_collection_name() -> None:
    client = _FakeQdrantClient()
    with pytest.raises(ValueError):
        QdrantChunkIndex(client=client, collection_name="   ")


def test_search_rejects_non_positive_limit() -> None:
    client = _FakeQdrantClient()
    idx = QdrantChunkIndex(client=client, vector_size=4)
    with pytest.raises(ChunkIndexError):
        idx.search(uuid4(), [0.1, 0.2, 0.3, 0.4], 0)
    with pytest.raises(ChunkIndexError):
        idx.search(uuid4(), [0.1, 0.2, 0.3, 0.4], -1)
    assert client.calls == []


def test_upsert_rejects_bool_element() -> None:
    client = _FakeQdrantClient()
    idx = QdrantChunkIndex(client=client, vector_size=4)
    chunk = _make_chunk(uuid4(), 0)
    with pytest.raises(ChunkIndexError):
        idx.upsert_chunks([chunk], [[True, 0.2, 0.3, 0.4]])
    assert client.upserted == []


def test_upsert_rejects_string_element() -> None:
    client = _FakeQdrantClient()
    idx = QdrantChunkIndex(client=client, vector_size=4)
    chunk = _make_chunk(uuid4(), 0)
    with pytest.raises(ChunkIndexError):
        idx.upsert_chunks([chunk], [["x", 0.2, 0.3, 0.4]])
    assert client.upserted == []


def test_upsert_rejects_nan_element() -> None:
    client = _FakeQdrantClient()
    idx = QdrantChunkIndex(client=client, vector_size=4)
    chunk = _make_chunk(uuid4(), 0)
    with pytest.raises(ChunkIndexError):
        idx.upsert_chunks([chunk], [[float("nan"), 0.2, 0.3, 0.4]])
    assert client.upserted == []


def test_upsert_rejects_inf_element() -> None:
    client = _FakeQdrantClient()
    idx = QdrantChunkIndex(client=client, vector_size=4)
    chunk = _make_chunk(uuid4(), 0)
    with pytest.raises(ChunkIndexError):
        idx.upsert_chunks([chunk], [[float("inf"), 0.2, 0.3, 0.4]])
    assert client.upserted == []


def test_search_rejects_invalid_vector_element() -> None:
    client = _FakeQdrantClient()
    idx = QdrantChunkIndex(client=client, vector_size=4)
    with pytest.raises(ChunkIndexError):
        idx.search(uuid4(), [True, 0.2, 0.3, 0.4], 5)
    with pytest.raises(ChunkIndexError):
        idx.search(uuid4(), ["x", 0.2, 0.3, 0.4], 5)
    with pytest.raises(ChunkIndexError):
        idx.search(uuid4(), [float("nan"), 0.2, 0.3, 0.4], 5)
    assert client.calls == []


def test_empty_upsert_does_not_call_client() -> None:
    client = _FakeQdrantClient()
    idx = QdrantChunkIndex(client=client, vector_size=4)
    idx.upsert_chunks([], [])
    assert client.calls == []


def test_named_vector_collection_rejected() -> None:
    class _NamedInfo:
        def __init__(self) -> None:
            class _Params:
                vectors = {"text": VectorParams(size=1024, distance=Distance.COSINE)}

            class _Config:
                params = _Params()

            self.config = _Config()

    client = _FakeQdrantClient(exists=True)
    client._info = _NamedInfo()
    idx = QdrantChunkIndex(client=client, vector_size=1024)
    with pytest.raises(ChunkIndexError):
        idx.ensure_collection()
    assert not any(c[0] == "create_collection" for c in client.calls)


def test_upsert_passes_wait_true() -> None:
    client = _FakeQdrantClient()
    idx = QdrantChunkIndex(client=client, vector_size=4)
    chunk = _make_chunk(uuid4(), 0)
    idx.upsert_chunks([chunk], [[0.1, 0.2, 0.3, 0.4]])
    upsert_calls = [c for c in client.calls if c[0] == "upsert"]
    assert len(upsert_calls) == 1
    assert upsert_calls[0][2] is True


def test_delete_passes_wait_true() -> None:
    client = _FakeQdrantClient()
    idx = QdrantChunkIndex(client=client, vector_size=4)
    idx.delete_document_version(uuid4(), uuid4())
    del_calls = [c for c in client.calls if c[0] == "delete"]
    assert len(del_calls) == 1
    assert del_calls[0][3] is True


# --- Phase 3 B2: sparse schema / dense_search / sparse_search / writer ---


def _scored_payload(chunk: Chunk) -> dict[str, object]:
    return {
        "project_id": str(chunk.project_id),
        "document_id": str(chunk.document_id),
        "document_version_id": str(chunk.document_version_id),
        "chunk_index": chunk.chunk_index,
        "text": chunk.text,
        "source_type": chunk.source_type,
        "char_count": chunk.char_count,
        "page_number": chunk.page_number,
        "slide_number": chunk.slide_number,
        "sheet_name": chunk.sheet_name,
        "cell_range": chunk.cell_range,
        "heading_path": list(chunk.heading_path),
        "source_metadata": {},
    }


def test_ensure_collection_new_collection_configures_sparse_with_idf() -> None:
    client = _FakeQdrantClient(exists=False)
    idx = QdrantChunkIndex(client=client, vector_size=4)
    idx.ensure_collection()
    assert client.last_sparse_config is not None
    sp = client.last_sparse_config[SPARSE_VECTOR_NAME]
    assert sp.modifier == Modifier.IDF


def test_dense_search_returns_scored_chunk_with_score_and_project_filter() -> None:
    client = _FakeQdrantClient(exists=True, info_size=4)
    idx = QdrantChunkIndex(client=client, vector_size=4)
    vid = uuid4()
    chunk = _make_chunk(vid, 0)
    point = _FakePoint(str(chunk.id), _scored_payload(chunk), score=0.91)
    client._search_points = [point]
    out = idx.dense_search(chunk.project_id, [0.1, 0.2, 0.3, 0.4], 5)
    assert len(out) == 1
    sc = out[0]
    assert sc.chunk_id == chunk.id
    assert sc.project_id == chunk.project_id
    assert sc.document_id == chunk.document_id
    assert sc.document_version_id == chunk.document_version_id
    assert sc.score == 0.91
    qp = [c for c in client.calls if c[0] == "query_points"][0]
    assert qp[3] == 5
    assert qp[4] is None  # dense 不传 using
    assert "project_id" in _filter_keys(qp[2])


def test_dense_search_rejects_non_positive_limit() -> None:
    client = _FakeQdrantClient(exists=True, info_size=4)
    idx = QdrantChunkIndex(client=client, vector_size=4)
    with pytest.raises(ChunkIndexError):
        idx.dense_search(uuid4(), [0.1, 0.2, 0.3, 0.4], 0)
    assert not any(c[0] == "query_points" for c in client.calls)


def test_dense_search_rejects_non_finite_score() -> None:
    client = _FakeQdrantClient(exists=True, info_size=4)
    idx = QdrantChunkIndex(client=client, vector_size=4)
    vid = uuid4()
    chunk = _make_chunk(vid, 0)
    client._search_points = [_FakePoint(str(chunk.id), _scored_payload(chunk), score=float("nan"))]
    with pytest.raises(ChunkIndexError):
        idx.dense_search(chunk.project_id, [0.1, 0.2, 0.3, 0.4], 5)


def test_sparse_search_empty_vector_returns_empty_without_query() -> None:
    client = _FakeQdrantClient(
        exists=True, info_size=4, sparse_vectors={SPARSE_VECTOR_NAME: _idf_sparse_params()}
    )
    idx = QdrantChunkIndex(client=client, vector_size=4)
    out = idx.sparse_search(uuid4(), SparseVector(indices=[], values=[]), 5)
    assert out == []
    assert not any(c[0] == "query_points" for c in client.calls)


def test_sparse_search_missing_schema_raises_retrieval_schema_error() -> None:
    client = _FakeQdrantClient(exists=True, info_size=4)  # 无 sparse_vectors
    idx = QdrantChunkIndex(client=client, vector_size=4)
    with pytest.raises(RetrievalSchemaError):
        idx.sparse_search(uuid4(), SparseVector(indices=[1], values=[0.5]), 5)
    assert not any(c[0] == "query_points" for c in client.calls)


def test_sparse_search_uses_named_vector_and_project_filter() -> None:
    client = _FakeQdrantClient(
        exists=True, info_size=4, sparse_vectors={SPARSE_VECTOR_NAME: _idf_sparse_params()}
    )
    idx = QdrantChunkIndex(client=client, vector_size=4)
    vid = uuid4()
    chunk = _make_chunk(vid, 0)
    client._search_points = [_FakePoint(str(chunk.id), _scored_payload(chunk), score=1.2)]
    out = idx.sparse_search(chunk.project_id, SparseVector(indices=[1, 2], values=[0.5, 0.6]), 3)
    assert len(out) == 1
    assert out[0].score == 1.2
    assert out[0].chunk_id == chunk.id
    qp = [c for c in client.calls if c[0] == "query_points"][0]
    assert qp[3] == 3
    assert qp[4] == SPARSE_VECTOR_NAME
    assert "project_id" in _filter_keys(qp[2])


def test_sparse_search_rejects_non_positive_limit() -> None:
    client = _FakeQdrantClient(
        exists=True, info_size=4, sparse_vectors={SPARSE_VECTOR_NAME: _idf_sparse_params()}
    )
    idx = QdrantChunkIndex(client=client, vector_size=4)
    with pytest.raises(ChunkIndexError):
        idx.sparse_search(uuid4(), SparseVector(indices=[1], values=[0.5]), 0)


def test_upsert_sparse_vectors_uses_update_vectors_wait_true() -> None:
    client = _FakeQdrantClient(
        exists=True, info_size=4, sparse_vectors={SPARSE_VECTOR_NAME: _idf_sparse_params()}
    )
    idx = QdrantChunkIndex(client=client, vector_size=4)
    cid = uuid4()
    idx.upsert_sparse_vectors([cid], [SparseVector(indices=[1, 2], values=[0.5, 0.6])])
    uv = [c for c in client.calls if c[0] == "update_vectors"]
    assert len(uv) == 1
    assert uv[0][2] is True  # wait=True
    assert len(client.updated_vectors) == 1


def test_upsert_sparse_vectors_rejects_count_mismatch() -> None:
    client = _FakeQdrantClient(
        exists=True, info_size=4, sparse_vectors={SPARSE_VECTOR_NAME: _idf_sparse_params()}
    )
    idx = QdrantChunkIndex(client=client, vector_size=4)
    with pytest.raises(ChunkIndexError):
        idx.upsert_sparse_vectors([uuid4(), uuid4()], [SparseVector(indices=[1], values=[0.5])])
    assert client.updated_vectors == []


def test_upsert_sparse_vectors_rejects_empty_vector() -> None:
    client = _FakeQdrantClient(
        exists=True, info_size=4, sparse_vectors={SPARSE_VECTOR_NAME: _idf_sparse_params()}
    )
    idx = QdrantChunkIndex(client=client, vector_size=4)
    with pytest.raises(ChunkIndexError):
        idx.upsert_sparse_vectors([uuid4()], [SparseVector(indices=[], values=[])])


def test_upsert_sparse_vectors_missing_schema_raises() -> None:
    client = _FakeQdrantClient(exists=True, info_size=4)  # 无 sparse
    idx = QdrantChunkIndex(client=client, vector_size=4)
    with pytest.raises(RetrievalSchemaError):
        idx.upsert_sparse_vectors([uuid4()], [SparseVector(indices=[1], values=[0.5])])


def test_upgrade_sparse_schema_absent_raises_rebuild_required() -> None:
    # Qdrant 不支持动态新增 vector field；absent 时必须抛 rebuild-required。
    client = _FakeQdrantClient(exists=True, info_size=4)  # 无 sparse
    idx = QdrantChunkIndex(client=client, vector_size=4)
    with pytest.raises(RetrievalSchemaError):
        idx.upgrade_sparse_schema()
    assert not any(c[0] == "update_collection" for c in client.calls)
    assert not any(c[0] == "create_collection" for c in client.calls)


def test_upgrade_sparse_schema_idempotent_when_present() -> None:
    client = _FakeQdrantClient(
        exists=True, info_size=4, sparse_vectors={SPARSE_VECTOR_NAME: _idf_sparse_params()}
    )
    idx = QdrantChunkIndex(client=client, vector_size=4)
    idx.upgrade_sparse_schema()
    assert not any(c[0] == "update_collection" for c in client.calls)


def test_ensure_collection_existing_without_sparse_does_not_raise() -> None:
    # Phase 2 既有 collection（无 sparse）ensure_collection 不应报错也不应自动升级。
    client = _FakeQdrantClient(exists=True, info_size=4)  # 无 sparse
    idx = QdrantChunkIndex(client=client, vector_size=4)
    idx.ensure_collection()
    assert not any(c[0] == "create_collection" for c in client.calls)
    assert not any(c[0] == "update_collection" for c in client.calls)


def test_ensure_collection_existing_with_non_idf_sparse_raises() -> None:
    bad = {SPARSE_VECTOR_NAME: SparseVectorParams(modifier=None)}
    client = _FakeQdrantClient(exists=True, info_size=4, sparse_vectors=bad)
    idx = QdrantChunkIndex(client=client, vector_size=4)
    with pytest.raises(RetrievalSchemaError):
        idx.ensure_collection()


# --- Phase 3 B2 加固：sparse schema 不兼容校验 ---


def test_sparse_search_rejects_non_idf_sparse() -> None:
    """text_sparse 存在但未启用 IDF → sparse_search 抛 RetrievalSchemaError。"""
    bad = {SPARSE_VECTOR_NAME: SparseVectorParams(modifier=None)}
    client = _FakeQdrantClient(exists=True, info_size=4, sparse_vectors=bad)
    idx = QdrantChunkIndex(client=client, vector_size=4)
    with pytest.raises(RetrievalSchemaError):
        idx.sparse_search(uuid4(), SparseVector(indices=[1], values=[0.5]), 5)
    assert not any(c[0] == "query_points" for c in client.calls)


def test_upsert_sparse_vectors_rejects_non_idf_sparse() -> None:
    """text_sparse 存在但未启用 IDF → upsert_sparse_vectors 抛 RetrievalSchemaError。"""
    bad = {SPARSE_VECTOR_NAME: SparseVectorParams(modifier=None)}
    client = _FakeQdrantClient(exists=True, info_size=4, sparse_vectors=bad)
    idx = QdrantChunkIndex(client=client, vector_size=4)
    with pytest.raises(RetrievalSchemaError):
        idx.upsert_sparse_vectors([uuid4()], [SparseVector(indices=[1], values=[0.5])])
    assert client.updated_vectors == []


def test_upgrade_sparse_schema_rejects_non_sparse_vector_params_type() -> None:
    """text_sparse 的值不是 SparseVectorParams → upgrade 抛 RetrievalSchemaError。"""
    bad: dict[str, object] = {SPARSE_VECTOR_NAME: "not-a-params-object"}
    client = _FakeQdrantClient(exists=True, info_size=4, sparse_vectors=bad)  # type: ignore[arg-type]
    idx = QdrantChunkIndex(client=client, vector_size=4)
    with pytest.raises(RetrievalSchemaError):
        idx.upgrade_sparse_schema()


# --- Phase 3 B2 加固：char_count 必填校验 ---


def _make_payload(chunk: Chunk, **overrides: object) -> dict[str, object]:
    """构造 payload，可选覆盖字段；不含 overrides 时与 _scored_payload 一致。"""
    base: dict[str, object] = {
        "project_id": str(chunk.project_id),
        "document_id": str(chunk.document_id),
        "document_version_id": str(chunk.document_version_id),
        "chunk_index": chunk.chunk_index,
        "text": chunk.text,
        "source_type": chunk.source_type,
        "char_count": chunk.char_count,
        "page_number": chunk.page_number,
        "slide_number": chunk.slide_number,
        "sheet_name": chunk.sheet_name,
        "cell_range": chunk.cell_range,
        "heading_path": list(chunk.heading_path),
        "source_metadata": {},
    }
    base.update(overrides)
    return base


def test_point_to_scored_chunk_missing_char_count_raises() -> None:
    """payload 缺 char_count → dense_search 抛 ChunkIndexError。"""
    client = _FakeQdrantClient(exists=True, info_size=4)
    idx = QdrantChunkIndex(client=client, vector_size=4)
    chunk = _make_chunk(uuid4(), 0, text="hello world", char_count=11)
    payload = _make_payload(chunk)
    del payload["char_count"]
    client._search_points = [_FakePoint(str(chunk.id), payload, score=0.5)]
    with pytest.raises(ChunkIndexError):
        idx.dense_search(chunk.project_id, [0.1, 0.2, 0.3, 0.4], 5)


def test_point_to_scored_chunk_non_int_char_count_raises() -> None:
    """char_count 非整数（字符串）→ dense_search 抛 ChunkIndexError。"""
    client = _FakeQdrantClient(exists=True, info_size=4)
    idx = QdrantChunkIndex(client=client, vector_size=4)
    chunk = _make_chunk(uuid4(), 0, text="hello world", char_count=11)
    payload = _make_payload(chunk, char_count="abc")
    client._search_points = [_FakePoint(str(chunk.id), payload, score=0.5)]
    with pytest.raises(ChunkIndexError):
        idx.dense_search(chunk.project_id, [0.1, 0.2, 0.3, 0.4], 5)


def test_point_to_scored_chunk_char_count_mismatch_raises() -> None:
    """char_count 与 len(text) 不一致 → dense_search 抛 ChunkIndexError。"""
    client = _FakeQdrantClient(exists=True, info_size=4)
    idx = QdrantChunkIndex(client=client, vector_size=4)
    chunk = _make_chunk(uuid4(), 0, text="hello world", char_count=11)
    payload = _make_payload(chunk, char_count=999)
    client._search_points = [_FakePoint(str(chunk.id), payload, score=0.5)]
    with pytest.raises(ChunkIndexError):
        idx.dense_search(chunk.project_id, [0.1, 0.2, 0.3, 0.4], 5)


def test_point_to_scored_chunk_valid_payload_succeeds() -> None:
    """完整合法 payload 正常转换为 ScoredChunk。"""
    client = _FakeQdrantClient(exists=True, info_size=4)
    idx = QdrantChunkIndex(client=client, vector_size=4)
    chunk = _make_chunk(uuid4(), 0, text="hello world", char_count=11)
    payload = _make_payload(chunk)
    client._search_points = [_FakePoint(str(chunk.id), payload, score=0.91)]
    out = idx.dense_search(chunk.project_id, [0.1, 0.2, 0.3, 0.4], 5)
    assert len(out) == 1
    assert out[0].chunk_id == chunk.id
    assert out[0].score == 0.91
    assert out[0].char_count == 11


# --- Phase 3 B2 加固：collection_name 注入验证 ---


def test_operations_use_injected_collection_name() -> None:
    """ensure_collection、sparse_search、upsert_sparse_vectors 均使用注入的 collection_name。"""
    custom = "my_custom_collection"
    client = _FakeQdrantClient(
        exists=True,
        info_size=4,
        sparse_vectors={SPARSE_VECTOR_NAME: _idf_sparse_params()},
    )
    idx = QdrantChunkIndex(client=client, collection_name=custom, vector_size=4)

    # ensure_collection
    idx.ensure_collection()
    # sparse_search
    chunk = _make_chunk(uuid4(), 0)
    client._search_points = [_FakePoint(str(chunk.id), _scored_payload(chunk), score=0.5)]
    idx.sparse_search(chunk.project_id, SparseVector(indices=[1], values=[0.5]), 5)
    # upsert_sparse_vectors
    idx.upsert_sparse_vectors([uuid4()], [SparseVector(indices=[1], values=[0.5])])

    for call in client.calls:
        name = call[1]
        assert name == custom, f"{call[0]} 使用了 {name}，预期 {custom}"
