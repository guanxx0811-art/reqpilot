"""OrchestratedRetrievalService 单元测试。"""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from reqpilot.application.retrieval.evidence_selector import EvidenceSelector
from reqpilot.application.retrieval.orchestrated_retrieval_service import (
    OrchestratedRetrievalService,
)
from reqpilot.application.retrieval.query_rewriter import QueryRewriter
from reqpilot.application.retrieval.rerank_service import RerankService
from reqpilot.application.retrieval.retrieval_service import RetrievalService
from reqpilot.domain.errors import (
    ChunkIndexError,
    ModelAuthenticationError,
)
from reqpilot.domain.retrieval import (
    DegradationCode,
    RetrievalQuery,
    ScoredChunk,
    SparseVector,
)
from tests.unit.retrieval.b5_fakes import FakeQueryRewriteGateway, FakeRerankGateway, _scored


class _FakeEmbedding:
    def embed(self, texts: list[str]) -> list[list[float]]:
        return [[0.1] * 4 for _ in texts]


class _FakeSparseEncoder:
    def encode_query(self, text: str) -> SparseVector:
        return SparseVector(indices=[1], values=[1.0])

    def encode_documents(self, texts: list[str]) -> list[SparseVector]:
        return [SparseVector(indices=[1], values=[1.0]) for _ in texts]


class _FakeRetrievalIndex:
    def __init__(self, results: list[ScoredChunk] | None = None, fail: bool = False) -> None:
        self._results = results or []
        self._fail = fail
        self.dense_calls: list[tuple] = []
        self.sparse_calls: list[tuple] = []

    def dense_search(
        self, project_id: UUID, query_vector: list[float], limit: int
    ) -> list[ScoredChunk]:
        self.dense_calls.append((project_id, query_vector, limit))
        if self._fail:
            raise ChunkIndexError("fail")
        return list(self._results)

    def sparse_search(
        self, project_id: UUID, query_vector: SparseVector, limit: int
    ) -> list[ScoredChunk]:
        self.sparse_calls.append((project_id, query_vector, limit))
        if self._fail:
            raise ChunkIndexError("fail")
        return []


def _build_orchestrated(
    *,
    rewrite_result: str | None = None,
    rewrite_fail_transient: bool = False,
    rewrite_fail_protocol: bool = False,
    rewrite_fail_auth: bool = False,
    rerank_scores: list[float] | None = None,
    rerank_fail_transient: bool = False,
    rerank_fail_config: bool = False,
    rerank_fail_auth: bool = False,
    retrieval_results: list[ScoredChunk] | None = None,
    retrieval_fail: bool = False,
) -> OrchestratedRetrievalService:
    rw_gw = FakeQueryRewriteGateway(
        result=rewrite_result,
        fail_transient=rewrite_fail_transient,
        fail_protocol=rewrite_fail_protocol,
        fail_auth=rewrite_fail_auth,
    )
    rr_gw = FakeRerankGateway(
        scores=rerank_scores,
        fail_transient=rerank_fail_transient,
        fail_config=rerank_fail_config,
        fail_auth=rerank_fail_auth,
    )
    idx = _FakeRetrievalIndex(results=retrieval_results, fail=retrieval_fail)
    retrieval_svc = RetrievalService(
        embedding_gateway=_FakeEmbedding(),
        sparse_encoder=_FakeSparseEncoder(),
        retrieval_index=idx,
    )
    return OrchestratedRetrievalService(
        query_rewriter=QueryRewriter(rw_gw),
        retrieval_service=retrieval_svc,
        rerank_service=RerankService(rr_gw),
        evidence_selector=EvidenceSelector(),
    )


# ==================================================================
# Normal path
# ==================================================================


def test_normal_full_pipeline() -> None:
    pid = uuid4()
    sc = _scored(project_id=pid, text="test content for retrieval")
    svc = _build_orchestrated(
        rewrite_result="rewritten query",
        rerank_scores=[0.95],
        retrieval_results=[sc],
    )
    query = RetrievalQuery(project_id=pid, text="original query")
    result = svc.search(query)
    assert result.rewrite_applied
    assert result.rerank_applied
    assert result.effective_query == "rewritten query"
    assert len(result.evidence) == 1
    assert len(result.reranked_chunks) == 1
    assert result.degradations == ()


def test_rewrite_same_query_continues() -> None:
    pid = uuid4()
    sc = _scored(project_id=pid)
    svc = _build_orchestrated(
        rewrite_result="same query",
        rerank_scores=[0.5],
        retrieval_results=[sc],
    )
    query = RetrievalQuery(project_id=pid, text="original")
    result = svc.search(query)
    assert result.rewrite_applied
    assert result.effective_query == "same query"


# ==================================================================
# Rewrite fallback
# ==================================================================


def test_rewrite_transient_fallback() -> None:
    pid = uuid4()
    sc = _scored(project_id=pid)
    svc = _build_orchestrated(
        rewrite_fail_transient=True,
        rerank_scores=[0.9],
        retrieval_results=[sc],
    )
    query = RetrievalQuery(project_id=pid, text="original query")
    result = svc.search(query)
    assert not result.rewrite_applied
    assert result.effective_query == "original query"
    assert DegradationCode.QUERY_REWRITE_TRANSIENT_FAILURE in result.degradations
    assert result.rerank_applied  # rerank still applied


def test_rewrite_invalid_output_fallback() -> None:
    pid = uuid4()
    sc = _scored(project_id=pid)
    svc = _build_orchestrated(
        rewrite_fail_protocol=True,
        rerank_scores=[0.5],
        retrieval_results=[sc],
    )
    query = RetrievalQuery(project_id=pid, text="original query")
    result = svc.search(query)
    assert not result.rewrite_applied
    assert DegradationCode.QUERY_REWRITE_INVALID_OUTPUT in result.degradations


# ==================================================================
# Rewrite fail-closed
# ==================================================================


def test_rewrite_auth_fail_closed() -> None:
    pid = uuid4()
    svc = _build_orchestrated(rewrite_fail_auth=True)
    query = RetrievalQuery(project_id=pid, text="query")
    with pytest.raises(ModelAuthenticationError):
        svc.search(query)


# ==================================================================
# Retrieval failure
# ==================================================================


def test_retrieval_failure_propagates() -> None:
    pid = uuid4()
    svc = _build_orchestrated(retrieval_fail=True)
    query = RetrievalQuery(project_id=pid, text="query")
    with pytest.raises(ChunkIndexError):
        svc.search(query)


# ==================================================================
# Empty retrieval
# ==================================================================


def test_empty_retrieval_skips_rerank() -> None:
    pid = uuid4()
    svc = _build_orchestrated(
        rewrite_result="good query",
        retrieval_results=[],
    )
    query = RetrievalQuery(project_id=pid, text="query")
    result = svc.search(query)
    assert not result.rerank_applied
    assert result.evidence == ()
    assert result.reranked_chunks == ()


# ==================================================================
# Rerank fallback
# ==================================================================


def test_rerank_transient_fallback_to_rrf() -> None:
    pid = uuid4()
    sc = _scored(project_id=pid, score=0.015)
    svc = _build_orchestrated(
        rewrite_result="better query",
        rerank_fail_transient=True,
        retrieval_results=[sc],
    )
    query = RetrievalQuery(project_id=pid, text="original")
    result = svc.search(query)
    assert not result.rerank_applied
    assert DegradationCode.RERANK_TRANSIENT_FAILURE in result.degradations
    assert len(result.evidence) == 1
    assert result.reranked_chunks == ()
    # EvidenceSelector consumed RRF score (approx 1/(k+1) = 1/61 ≈ 0.0164)
    assert result.evidence[0].chunk.score < 0.04


def test_rerank_input_limit_fallback() -> None:
    pid = uuid4()
    sc = _scored(project_id=pid)
    svc = _build_orchestrated(
        rerank_fail_config=True,  # too many candidates / input limit
        retrieval_results=[sc],
    )
    query = RetrievalQuery(project_id=pid, text="query")
    result = svc.search(query)
    assert not result.rerank_applied
    assert DegradationCode.RERANK_INPUT_LIMIT in result.degradations


# ==================================================================
# Rerank fail-closed
# ==================================================================


def test_rerank_auth_fail_closed() -> None:
    pid = uuid4()
    sc = _scored(project_id=pid)
    svc = _build_orchestrated(
        rerank_fail_auth=True,
        retrieval_results=[sc],
    )
    query = RetrievalQuery(project_id=pid, text="query")
    with pytest.raises(ModelAuthenticationError):
        svc.search(query)


# ==================================================================
# Score semantics
# ==================================================================


def test_selector_uses_rerank_score_when_rerank_applied() -> None:
    pid = uuid4()
    sc = _scored(project_id=pid, text="content", score=0.01)
    svc = _build_orchestrated(
        rerank_scores=[0.98],
        retrieval_results=[sc],
    )
    query = RetrievalQuery(project_id=pid, text="q")
    result = svc.search(query)
    assert result.rerank_applied
    # EvidenceSelector consumed ScoredChunk with rerank_score=0.98
    assert result.evidence[0].chunk.score == 0.98
    # RerankedChunk retains original RRF score (approx 1/61)
    assert result.reranked_chunks[0].chunk.score < 0.04


# ==================================================================
# Degradation order
# ==================================================================


def test_degradations_preserve_occurrence_order() -> None:
    pid = uuid4()
    sc = _scored(project_id=pid)
    svc = _build_orchestrated(
        rewrite_fail_transient=True,
        rerank_fail_transient=True,
        retrieval_results=[sc],
    )
    query = RetrievalQuery(project_id=pid, text="query")
    result = svc.search(query)
    # rewrite degradation first, then rerank
    assert result.degradations[0] == DegradationCode.QUERY_REWRITE_TRANSIENT_FAILURE
    assert result.degradations[1] == DegradationCode.RERANK_TRANSIENT_FAILURE


# ==================================================================
# original/effective query
# ==================================================================


def test_original_query_preserved() -> None:
    pid = uuid4()
    sc = _scored(project_id=pid)
    svc = _build_orchestrated(
        rewrite_result="rewritten much better",
        rerank_scores=[0.5],
        retrieval_results=[sc],
    )
    query = RetrievalQuery(project_id=pid, text="original raw query")
    result = svc.search(query)
    assert result.original_query == "original raw query"
    assert result.effective_query == "rewritten much better"


def test_retrieval_query_not_modified() -> None:
    pid = uuid4()
    sc = _scored(project_id=pid)
    svc = _build_orchestrated(
        rewrite_result="new",
        rerank_scores=[0.9],
        retrieval_results=[sc],
    )
    query = RetrievalQuery(project_id=pid, text="old", limit=5)
    svc.search(query)
    assert query.text == "old"
    assert query.limit == 5
