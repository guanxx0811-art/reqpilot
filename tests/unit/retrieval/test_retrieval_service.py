"""RetrievalService 单元测试，使用 fake/mock 替身。"""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from reqpilot.application.retrieval.retrieval_service import RetrievalService
from reqpilot.domain.errors import ChunkIndexError, EmbeddingError, RetrievalSchemaError
from reqpilot.domain.retrieval import RetrievalQuery, ScoredChunk, SparseVector


def _scored(
    chunk_id: UUID,
    project_id: UUID,
    text: str = "hello",
    score: float = 0.9,
    document_version_id: UUID | None = None,
) -> ScoredChunk:
    return ScoredChunk(
        project_id=project_id,
        document_id=uuid4(),
        document_version_id=document_version_id or uuid4(),
        chunk_id=chunk_id,
        chunk_index=0,
        text=text,
        source_type="paragraph",
        char_count=len(text),
        score=score,
    )


class _FakeEmbedding:
    def __init__(self, dim: int = 4, fail: bool = False) -> None:
        self.dim = dim
        self.fail = fail
        self.calls: list[list[str]] = []

    def embed(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(list(texts))
        if self.fail:
            raise EmbeddingError("fail")
        return [[0.1] * self.dim for _ in texts]


class _FakeSparseEncoder:
    def __init__(self, empty_query: bool = False, fail: bool = False) -> None:
        self.empty_query = empty_query
        self.fail = fail
        self.encode_query_calls: list[str] = []
        self.encode_documents_calls: list[list[str]] = []

    def encode_query(self, text: str) -> SparseVector:
        self.encode_query_calls.append(text)
        if self.fail:
            raise ChunkIndexError("fail")
        if self.empty_query:
            return SparseVector(indices=[], values=[])
        return SparseVector(indices=[1], values=[1.0])

    def encode_documents(self, texts: list[str]) -> list[SparseVector]:
        self.encode_documents_calls.append(list(texts))
        return [SparseVector(indices=[1], values=[1.0]) for _ in texts]


class _FakeRetrievalIndex:
    def __init__(
        self,
        dense_results: list[ScoredChunk] | None = None,
        sparse_results: list[ScoredChunk] | None = None,
        dense_fail: bool = False,
        sparse_fail: bool = False,
    ) -> None:
        self._dense = dense_results or []
        self._sparse = sparse_results or []
        self._dense_fail = dense_fail
        self._sparse_fail = sparse_fail
        self.dense_calls: list[tuple] = []
        self.sparse_calls: list[tuple] = []

    def dense_search(
        self,
        project_id: UUID,
        query_vector: list[float],
        limit: int,
        *,
        document_version_ids: tuple[UUID, ...] = (),
    ) -> list[ScoredChunk]:
        self.dense_calls.append((project_id, query_vector, limit, document_version_ids))
        if self._dense_fail:
            raise ChunkIndexError("fail")
        return list(self._dense)

    def sparse_search(
        self,
        project_id: UUID,
        query_vector: SparseVector,
        limit: int,
        *,
        document_version_ids: tuple[UUID, ...] = (),
    ) -> list[ScoredChunk]:
        self.sparse_calls.append((project_id, query_vector, limit, document_version_ids))
        if self._sparse_fail:
            raise ChunkIndexError("fail")
        return list(self._sparse)


def _service(**overrides: object) -> RetrievalService:
    kw: dict[str, object] = {
        "embedding_gateway": _FakeEmbedding(),
        "sparse_encoder": _FakeSparseEncoder(),
        "retrieval_index": _FakeRetrievalIndex(),
    }
    kw.update(overrides)
    return RetrievalService(**kw)  # type: ignore[arg-type]


# --- normal path ---


def test_normal_dual_search() -> None:
    pid = uuid4()
    cid = uuid4()
    emb = _FakeEmbedding()
    sp = _FakeSparseEncoder()
    sc = _scored(cid, pid)
    idx = _FakeRetrievalIndex(
        dense_results=[sc],
        sparse_results=[sc],
    )
    svc = RetrievalService(
        embedding_gateway=emb,
        sparse_encoder=sp,
        retrieval_index=idx,
    )
    q = RetrievalQuery(project_id=pid, text="test query")
    out = svc.search(q)
    assert len(out) == 1
    assert out[0].chunk_id == cid


def test_embed_receives_query_text() -> None:
    pid = uuid4()
    emb = _FakeEmbedding()
    svc = _service(embedding_gateway=emb)
    svc.search(RetrievalQuery(project_id=pid, text="hello world"))
    assert emb.calls[0] == ["hello world"]


def test_embed_returns_exactly_one_fails_when_two() -> None:
    """embed 返回多于 1 个向量时整体失败。"""

    class _BadEmbed:
        def embed(self, texts: list[str]) -> list[list[float]]:
            return [[0.1] * 4, [0.2] * 4]

    svc = _service(embedding_gateway=_BadEmbed())
    with pytest.raises(EmbeddingError):
        svc.search(RetrievalQuery(project_id=uuid4(), text="x"))


def test_sparse_query_receives_query_text() -> None:
    pid = uuid4()
    sp = _FakeSparseEncoder()
    svc = _service(sparse_encoder=sp)
    svc.search(RetrievalQuery(project_id=pid, text="sparse query"))
    assert sp.encode_query_calls[0] == "sparse query"


def test_project_id_transmitted_to_both_searches() -> None:
    pid = uuid4()
    idx = _FakeRetrievalIndex(
        dense_results=[_scored(uuid4(), pid)],
    )
    svc = _service(retrieval_index=idx)
    svc.search(RetrievalQuery(project_id=pid, text="x"))
    assert idx.dense_calls[0][0] == pid
    assert idx.sparse_calls[0][0] == pid


def test_candidate_limit_respects_max_cap() -> None:
    pid = uuid4()
    idx = _FakeRetrievalIndex()
    svc = RetrievalService(
        embedding_gateway=_FakeEmbedding(),
        sparse_encoder=_FakeSparseEncoder(),
        retrieval_index=idx,
        max_candidate_limit=10,
    )
    svc.search(RetrievalQuery(project_id=pid, text="x", limit=50))
    # candidate_limit = min(max(50, 50*3), 10) = 10
    assert idx.dense_calls[0][2] == 10


def test_candidate_limit_min_multiplier() -> None:
    pid = uuid4()
    idx = _FakeRetrievalIndex()
    svc = _service(retrieval_index=idx)
    svc.search(RetrievalQuery(project_id=pid, text="x", limit=5))
    # candidate_limit = min(max(5, 5*3), 100) = 15
    assert idx.dense_calls[0][2] == 15


def test_empty_sparse_skips_sparse_search() -> None:
    pid = uuid4()
    sp = _FakeSparseEncoder(empty_query=True)
    idx = _FakeRetrievalIndex(dense_results=[_scored(uuid4(), pid)])
    svc = _service(sparse_encoder=sp, retrieval_index=idx)
    out = svc.search(RetrievalQuery(project_id=pid, text="???"))
    assert len(out) == 1
    assert idx.sparse_calls == []


def test_empty_sparse_still_rrf_dense() -> None:
    pid = uuid4()
    cid = uuid4()
    sp = _FakeSparseEncoder(empty_query=True)
    idx = _FakeRetrievalIndex(dense_results=[_scored(cid, pid)])
    svc = _service(sparse_encoder=sp, retrieval_index=idx)
    out = svc.search(RetrievalQuery(project_id=pid, text="???"))
    assert len(out) == 1
    assert out[0].chunk_id == cid


# --- error strategies ---


def test_dense_failure_fails_overall() -> None:
    idx = _FakeRetrievalIndex(dense_fail=True)
    svc = _service(retrieval_index=idx)
    with pytest.raises(ChunkIndexError):
        svc.search(RetrievalQuery(project_id=uuid4(), text="x"))


def test_sparse_failure_fails_overall() -> None:
    idx = _FakeRetrievalIndex(sparse_fail=True)
    svc = _service(retrieval_index=idx)
    with pytest.raises(ChunkIndexError):
        svc.search(RetrievalQuery(project_id=uuid4(), text="x"))


def test_result_limited_to_query_limit() -> None:
    pid = uuid4()
    scored = [_scored(uuid4(), pid, text=f"c{i}") for i in range(10)]
    idx = _FakeRetrievalIndex(dense_results=scored)
    svc = _service(retrieval_index=idx)
    out = svc.search(RetrievalQuery(project_id=pid, text="x", limit=3))
    assert len(out) == 3


# --- constructor validation ---


def test_invalid_candidate_multiplier_zero() -> None:
    with pytest.raises(ValueError):
        RetrievalService(
            embedding_gateway=_FakeEmbedding(),
            sparse_encoder=_FakeSparseEncoder(),
            retrieval_index=_FakeRetrievalIndex(),
            candidate_multiplier=0,
        )


def test_invalid_max_candidate_limit_zero() -> None:
    with pytest.raises(ValueError):
        RetrievalService(
            embedding_gateway=_FakeEmbedding(),
            sparse_encoder=_FakeSparseEncoder(),
            retrieval_index=_FakeRetrievalIndex(),
            max_candidate_limit=0,
        )


def test_invalid_rrf_k_zero() -> None:
    with pytest.raises(ValueError):
        RetrievalService(
            embedding_gateway=_FakeEmbedding(),
            sparse_encoder=_FakeSparseEncoder(),
            retrieval_index=_FakeRetrievalIndex(),
            rrf_k=0,
        )


# --- Scope propagation ---


def test_empty_scope_passed_to_dense() -> None:
    pid = uuid4()
    sc = _scored(uuid4(), pid)
    idx = _FakeRetrievalIndex(dense_results=[sc])
    svc = RetrievalService(
        embedding_gateway=_FakeEmbedding(), sparse_encoder=_FakeSparseEncoder(), retrieval_index=idx
    )
    q = RetrievalQuery(project_id=pid, text="test")
    svc.search(q)
    assert idx.dense_calls[0][3] == ()


def test_single_scope_passed_to_dense() -> None:
    pid = uuid4()
    vid = uuid4()
    sc = _scored(uuid4(), pid, document_version_id=vid)
    idx = _FakeRetrievalIndex(dense_results=[sc])
    svc = RetrievalService(
        embedding_gateway=_FakeEmbedding(), sparse_encoder=_FakeSparseEncoder(), retrieval_index=idx
    )
    q = RetrievalQuery(project_id=pid, text="test", document_version_ids=(vid,))
    svc.search(q)
    assert idx.dense_calls[0][3] == (vid,)


def test_dense_cross_project_rejected() -> None:
    pid = uuid4()
    sc = _scored(uuid4(), uuid4())  # different project
    idx = _FakeRetrievalIndex(dense_results=[sc])
    svc = RetrievalService(
        embedding_gateway=_FakeEmbedding(), sparse_encoder=_FakeSparseEncoder(), retrieval_index=idx
    )
    q = RetrievalQuery(project_id=pid, text="test")
    with pytest.raises(RetrievalSchemaError, match="跨项目"):
        svc.search(q)


def test_dense_out_of_scope_rejected() -> None:
    pid = uuid4()
    vid_a = uuid4()
    vid_b = uuid4()
    sc = _scored(uuid4(), pid, document_version_id=vid_b)
    idx = _FakeRetrievalIndex(dense_results=[sc])
    svc = RetrievalService(
        embedding_gateway=_FakeEmbedding(), sparse_encoder=_FakeSparseEncoder(), retrieval_index=idx
    )
    q = RetrievalQuery(project_id=pid, text="test", document_version_ids=(vid_a,))
    with pytest.raises(RetrievalSchemaError, match="scope"):
        svc.search(q)


def test_dense_scope_error_no_chunk_text() -> None:
    pid = uuid4()
    sc = _scored(uuid4(), uuid4(), text="SECRET")
    idx = _FakeRetrievalIndex(dense_results=[sc])
    svc = RetrievalService(
        embedding_gateway=_FakeEmbedding(), sparse_encoder=_FakeSparseEncoder(), retrieval_index=idx
    )
    q = RetrievalQuery(project_id=pid, text="test")
    with pytest.raises(RetrievalSchemaError) as exc_info:
        svc.search(q)
    assert "SECRET" not in str(exc_info.value)


def test_empty_scope_allows_any_version() -> None:
    pid = uuid4()
    sc1 = _scored(uuid4(), pid, document_version_id=uuid4())
    sc2 = _scored(uuid4(), pid, document_version_id=uuid4())
    idx = _FakeRetrievalIndex(dense_results=[sc1, sc2])
    svc = RetrievalService(
        embedding_gateway=_FakeEmbedding(), sparse_encoder=_FakeSparseEncoder(), retrieval_index=idx
    )
    q = RetrievalQuery(project_id=pid, text="test")
    result = svc.search(q)
    assert len(result) == 2


# --- Sparse scope propagation ---


def test_sparse_single_scope_passed() -> None:
    pid = uuid4()
    vid = uuid4()
    sc = _scored(uuid4(), pid, document_version_id=vid)
    idx = _FakeRetrievalIndex(sparse_results=[sc])
    svc = RetrievalService(
        embedding_gateway=_FakeEmbedding(), sparse_encoder=_FakeSparseEncoder(), retrieval_index=idx
    )
    q = RetrievalQuery(project_id=pid, text="test", document_version_ids=(vid,))
    svc.search(q)
    assert idx.sparse_calls[0][3] == (vid,)


def test_sparse_cross_project_rejected() -> None:
    pid = uuid4()
    sc = _scored(uuid4(), uuid4())
    idx = _FakeRetrievalIndex(sparse_results=[sc])
    svc = RetrievalService(
        embedding_gateway=_FakeEmbedding(), sparse_encoder=_FakeSparseEncoder(), retrieval_index=idx
    )
    q = RetrievalQuery(project_id=pid, text="test")
    with pytest.raises(RetrievalSchemaError, match="跨项目"):
        svc.search(q)


def test_sparse_out_of_scope_rejected() -> None:
    pid = uuid4()
    vid_a = uuid4()
    sc = _scored(uuid4(), pid, document_version_id=uuid4())
    idx = _FakeRetrievalIndex(sparse_results=[sc])
    svc = RetrievalService(
        embedding_gateway=_FakeEmbedding(), sparse_encoder=_FakeSparseEncoder(), retrieval_index=idx
    )
    q = RetrievalQuery(project_id=pid, text="test", document_version_ids=(vid_a,))
    with pytest.raises(RetrievalSchemaError, match="scope"):
        svc.search(q)


# --- Fusion not called on illegal scope ---


def test_dense_illegal_scope_fusion_not_called(monkeypatch) -> None:  # noqa: ANN001
    pid = uuid4()
    sc = _scored(uuid4(), uuid4())
    idx = _FakeRetrievalIndex(dense_results=[sc])
    svc = RetrievalService(
        embedding_gateway=_FakeEmbedding(), sparse_encoder=_FakeSparseEncoder(), retrieval_index=idx
    )
    from reqpilot.application.retrieval import retrieval_service as rs

    monkeypatch.setattr(
        rs, "reciprocal_rank_fusion", lambda *a, **kw: pytest.fail("fusion 不应被调用")
    )
    q = RetrievalQuery(project_id=pid, text="test")
    with pytest.raises(RetrievalSchemaError):
        svc.search(q)


def test_sparse_illegal_scope_fusion_not_called(monkeypatch) -> None:  # noqa: ANN001
    pid = uuid4()
    sc = _scored(uuid4(), uuid4())
    idx = _FakeRetrievalIndex(sparse_results=[sc])
    svc = RetrievalService(
        embedding_gateway=_FakeEmbedding(), sparse_encoder=_FakeSparseEncoder(), retrieval_index=idx
    )
    from reqpilot.application.retrieval import retrieval_service as rs

    monkeypatch.setattr(
        rs, "reciprocal_rank_fusion", lambda *a, **kw: pytest.fail("fusion 不应被调用")
    )
    q = RetrievalQuery(project_id=pid, text="test")
    with pytest.raises(RetrievalSchemaError):
        svc.search(q)
