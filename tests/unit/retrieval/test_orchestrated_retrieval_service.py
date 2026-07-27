"""OrchestratedRetrievalService 单元测试——含错误分级。"""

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
    ModelConfigurationError,
    ModelProtocolError,
)
from reqpilot.domain.retrieval import DegradationCode, RetrievalQuery, ScoredChunk, SparseVector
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
        self,
        project_id: UUID,
        query_vector: list[float],
        limit: int,
        *,
        document_version_ids: tuple[UUID, ...] = (),
    ) -> list[ScoredChunk]:
        self.dense_calls.append((project_id, query_vector, limit, document_version_ids))
        if self._fail:
            raise ChunkIndexError("fail")
        return list(self._results)

    def sparse_search(
        self,
        project_id: UUID,
        query_vector: SparseVector,
        limit: int,
        *,
        document_version_ids: tuple[UUID, ...] = (),
    ) -> list[ScoredChunk]:
        self.sparse_calls.append((project_id, query_vector, limit, document_version_ids))
        if self._fail:
            raise ChunkIndexError("fail")
        return []


def _build_orchestrated(
    *,
    rewrite_result: str | None = None,
    rewrite_fail_transient: bool = False,
    rewrite_fail_invalid_output: bool = False,
    rewrite_fail_protocol: bool = False,
    rewrite_fail_auth: bool = False,
    rerank_scores: list[float] | None = None,
    rerank_fail_transient: bool = False,
    rerank_fail_input_limit: bool = False,
    rerank_fail_config: bool = False,
    rerank_fail_auth: bool = False,
    rerank_fail_protocol: bool = False,
    retrieval_results: list[ScoredChunk] | None = None,
    retrieval_fail: bool = False,
) -> OrchestratedRetrievalService:
    rw_gw = FakeQueryRewriteGateway(
        result=rewrite_result,
        fail_transient=rewrite_fail_transient,
        fail_invalid_output=rewrite_fail_invalid_output,
        fail_protocol=rewrite_fail_protocol,
        fail_auth=rewrite_fail_auth,
    )
    rr_gw = FakeRerankGateway(
        scores=rerank_scores,
        fail_transient=rerank_fail_transient,
        fail_input_limit=rerank_fail_input_limit,
        fail_config=rerank_fail_config,
        fail_auth=rerank_fail_auth,
        fail_protocol=rerank_fail_protocol,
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


# ==================================================================
# Rewrite fallback (可降级)
# ==================================================================


def test_rewrite_transient_fallback() -> None:
    pid = uuid4()
    sc = _scored(project_id=pid)
    svc = _build_orchestrated(
        rewrite_fail_transient=True, rerank_scores=[0.9], retrieval_results=[sc]
    )
    query = RetrievalQuery(project_id=pid, text="original query")
    result = svc.search(query)
    assert not result.rewrite_applied
    assert result.effective_query == "original query"
    assert DegradationCode.QUERY_REWRITE_TRANSIENT_FAILURE in result.degradations


def test_rewrite_invalid_output_fallback() -> None:
    pid = uuid4()
    sc = _scored(project_id=pid)
    svc = _build_orchestrated(
        rewrite_fail_invalid_output=True, rerank_scores=[0.5], retrieval_results=[sc]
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


def test_rewrite_protocol_fail_closed() -> None:
    pid = uuid4()
    svc = _build_orchestrated(rewrite_fail_protocol=True)
    query = RetrievalQuery(project_id=pid, text="query")
    with pytest.raises(ModelProtocolError):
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


def test_empty_retrieval_skips_rerank() -> None:
    pid = uuid4()
    svc = _build_orchestrated(rewrite_result="good query", retrieval_results=[])
    query = RetrievalQuery(project_id=pid, text="query")
    result = svc.search(query)
    assert not result.rerank_applied
    assert result.evidence == ()
    assert result.reranked_chunks == ()


# ==================================================================
# Rerank fallback (可降级)
# ==================================================================


def test_rerank_transient_fallback_to_rrf() -> None:
    pid = uuid4()
    sc = _scored(project_id=pid, score=0.015)
    svc = _build_orchestrated(rerank_fail_transient=True, retrieval_results=[sc])
    query = RetrievalQuery(project_id=pid, text="original")
    result = svc.search(query)
    assert not result.rerank_applied
    assert DegradationCode.RERANK_TRANSIENT_FAILURE in result.degradations
    assert len(result.evidence) == 1
    assert result.evidence[0].chunk.score < 0.04  # RRF score


def test_rerank_input_limit_fallback() -> None:
    pid = uuid4()
    sc = _scored(project_id=pid)
    svc = _build_orchestrated(rerank_fail_input_limit=True, retrieval_results=[sc])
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
    svc = _build_orchestrated(rerank_fail_auth=True, retrieval_results=[sc])
    query = RetrievalQuery(project_id=pid, text="query")
    with pytest.raises(ModelAuthenticationError):
        svc.search(query)


def test_rerank_config_fail_closed_not_input_limit() -> None:
    """ModelConfigurationError 不是 RerankInputLimitError，必须 fail-closed。"""
    pid = uuid4()
    sc = _scored(project_id=pid)
    svc = _build_orchestrated(rerank_fail_config=True, retrieval_results=[sc])
    query = RetrievalQuery(project_id=pid, text="query")
    with pytest.raises(ModelConfigurationError):
        svc.search(query)


def test_rerank_protocol_fail_closed() -> None:
    pid = uuid4()
    sc = _scored(project_id=pid)
    svc = _build_orchestrated(rerank_fail_protocol=True, retrieval_results=[sc])
    query = RetrievalQuery(project_id=pid, text="query")
    with pytest.raises(ModelProtocolError):
        svc.search(query)


# ==================================================================
# Score semantics
# ==================================================================


def test_selector_uses_rerank_score_when_rerank_applied() -> None:
    pid = uuid4()
    sc = _scored(project_id=pid, text="content", score=0.01)
    svc = _build_orchestrated(rerank_scores=[0.98], retrieval_results=[sc])
    query = RetrievalQuery(project_id=pid, text="q")
    result = svc.search(query)
    assert result.rerank_applied
    assert result.evidence[0].chunk.score == 0.98
    assert result.reranked_chunks[0].chunk.score < 0.04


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
    assert result.degradations[0] == DegradationCode.QUERY_REWRITE_TRANSIENT_FAILURE
    assert result.degradations[1] == DegradationCode.RERANK_TRANSIENT_FAILURE


# ==================================================================
# Scope propagation tests
# ==================================================================


def _build_with_index(
    *,
    rewrite_result: str | None = None,
    rerank_scores: list[float] | None = None,
    retrieval_results: list[ScoredChunk] | None = None,
) -> tuple[OrchestratedRetrievalService, _FakeRetrievalIndex]:
    rw_gw = FakeQueryRewriteGateway(result=rewrite_result)
    rr_gw = FakeRerankGateway(scores=rerank_scores)
    idx = _FakeRetrievalIndex(results=retrieval_results)
    retrieval_svc = RetrievalService(
        embedding_gateway=_FakeEmbedding(),
        sparse_encoder=_FakeSparseEncoder(),
        retrieval_index=idx,
    )
    svc = OrchestratedRetrievalService(
        query_rewriter=QueryRewriter(rw_gw),
        retrieval_service=retrieval_svc,
        rerank_service=RerankService(rr_gw),
        evidence_selector=EvidenceSelector(),
    )
    return svc, idx


def _make_scored(cid, pid, vid=None, text="hello") -> ScoredChunk:
    vid = vid or uuid4()
    return ScoredChunk(
        project_id=pid,
        document_id=uuid4(),
        document_version_id=vid,
        chunk_id=cid,
        chunk_index=0,
        text=text,
        source_type="pdf",
        char_count=len(text),
        score=0.9,
    )


def test_scope_rewrite_success_preserved() -> None:
    pid, v1, v2 = uuid4(), uuid4(), uuid4()
    sc = _make_scored(uuid4(), pid, v1)
    svc, idx = _build_with_index(rewrite_result="rewritten", retrieval_results=[sc])
    q = RetrievalQuery(project_id=pid, text="original", document_version_ids=(v1, v2))
    svc.search(q)
    doc_ids = idx.dense_calls[0][3]
    assert doc_ids == (v1, v2)


def test_scope_rewrite_transient_fallback_preserved() -> None:
    pid, v1 = uuid4(), uuid4()
    sc = _make_scored(uuid4(), pid, v1)
    rw_gw = FakeQueryRewriteGateway(fail_transient=True)
    rr_gw = FakeRerankGateway()
    idx = _FakeRetrievalIndex(results=[sc])
    svc = OrchestratedRetrievalService(
        query_rewriter=QueryRewriter(rw_gw),
        retrieval_service=RetrievalService(
            embedding_gateway=_FakeEmbedding(),
            sparse_encoder=_FakeSparseEncoder(),
            retrieval_index=idx,
        ),
        rerank_service=RerankService(rr_gw),
        evidence_selector=EvidenceSelector(),
    )
    q = RetrievalQuery(project_id=pid, text="orig", document_version_ids=(v1,))
    svc.search(q)
    assert idx.dense_calls[0][3] == (v1,)


def test_scope_rewrite_invalid_output_fallback_preserved() -> None:
    pid, v1 = uuid4(), uuid4()
    sc = _make_scored(uuid4(), pid, v1)
    rw_gw = FakeQueryRewriteGateway(fail_invalid_output=True)
    rr_gw = FakeRerankGateway()
    idx = _FakeRetrievalIndex(results=[sc])
    svc = OrchestratedRetrievalService(
        query_rewriter=QueryRewriter(rw_gw),
        retrieval_service=RetrievalService(
            embedding_gateway=_FakeEmbedding(),
            sparse_encoder=_FakeSparseEncoder(),
            retrieval_index=idx,
        ),
        rerank_service=RerankService(rr_gw),
        evidence_selector=EvidenceSelector(),
    )
    q = RetrievalQuery(project_id=pid, text="orig", document_version_ids=(v1,))
    svc.search(q)
    assert idx.dense_calls[0][3] == (v1,)


def test_scope_empty_retrieval_no_rerank_called() -> None:
    pid, v1 = uuid4(), uuid4()
    svc, idx = _build_with_index(retrieval_results=[])
    q = RetrievalQuery(project_id=pid, text="q", document_version_ids=(v1,))
    result = svc.search(q)
    assert result.evidence == ()
    assert idx.dense_calls[0][3] == (v1,)


def test_scope_rerank_success_chunks_in_scope() -> None:
    pid, v1, v2 = uuid4(), uuid4(), uuid4()
    sc1 = _make_scored(uuid4(), pid, v1)
    sc2 = _make_scored(uuid4(), pid, v2)
    svc, idx = _build_with_index(
        rewrite_result="rw", rerank_scores=[1.0, 0.5], retrieval_results=[sc1, sc2]
    )
    q = RetrievalQuery(project_id=pid, text="q", document_version_ids=(v1, v2))
    result = svc.search(q)
    assert idx.dense_calls[0][3] == (v1, v2)
    for ev in result.evidence:
        assert ev.chunk.document_version_id in (v1, v2)


def test_scope_rerank_transient_fallback_chunks_in_scope() -> None:
    pid, v1 = uuid4(), uuid4()
    sc = _make_scored(uuid4(), pid, v1)
    rw_gw = FakeQueryRewriteGateway(result="rw")
    rr_gw = FakeRerankGateway(fail_transient=True)
    idx = _FakeRetrievalIndex(results=[sc])
    svc = OrchestratedRetrievalService(
        query_rewriter=QueryRewriter(rw_gw),
        retrieval_service=RetrievalService(
            embedding_gateway=_FakeEmbedding(),
            sparse_encoder=_FakeSparseEncoder(),
            retrieval_index=idx,
        ),
        rerank_service=RerankService(rr_gw),
        evidence_selector=EvidenceSelector(),
    )
    q = RetrievalQuery(project_id=pid, text="q", document_version_ids=(v1,))
    result = svc.search(q)
    for ev in result.evidence:
        assert ev.chunk.document_version_id == v1


def test_scope_final_guard_out_of_version_fail_closed() -> None:
    """scope 外 chunk 在 RetrievalService fusion 前防线被拒绝（双层防线第一层）。"""
    pid, v_allowed = uuid4(), uuid4()
    rogue = _make_scored(uuid4(), pid, uuid4())
    svc, _ = _build_with_index(retrieval_results=[rogue])
    q = RetrievalQuery(project_id=pid, text="q", document_version_ids=(v_allowed,))
    from reqpilot.domain.errors import RetrievalSchemaError

    with pytest.raises(RetrievalSchemaError):
        svc.search(q)


def test_scope_final_guard_cross_project_fail_closed() -> None:
    """跨 project chunk 在 RetrievalService fusion 前防线被拒绝。"""
    pid = uuid4()
    rogue = _make_scored(uuid4(), uuid4())
    svc, _ = _build_with_index(retrieval_results=[rogue])
    q = RetrievalQuery(project_id=pid, text="q")
    from reqpilot.domain.errors import RetrievalSchemaError

    with pytest.raises(RetrievalSchemaError):
        svc.search(q)


def test_query_rewriter_only_receives_text() -> None:
    pid, v1 = uuid4(), uuid4()
    sc = _make_scored(uuid4(), pid, v1)
    rw_gw = FakeQueryRewriteGateway(result="rw")
    rr_gw = FakeRerankGateway()
    idx = _FakeRetrievalIndex(results=[sc])
    svc = OrchestratedRetrievalService(
        query_rewriter=QueryRewriter(rw_gw),
        retrieval_service=RetrievalService(
            embedding_gateway=_FakeEmbedding(),
            sparse_encoder=_FakeSparseEncoder(),
            retrieval_index=idx,
        ),
        rerank_service=RerankService(rr_gw),
        evidence_selector=EvidenceSelector(),
    )
    q = RetrievalQuery(project_id=pid, text="query text only", document_version_ids=(v1,))
    svc.search(q)
    assert rw_gw.calls == ["query text only"]


# ==================================================================
# Orchestrated final guard — 绕过 RetrievalService 第一层防线
# ==================================================================
# RetrievalService guard: fusion 前第一道防线
# Orchestrated guard: 针对错误/替代下游实现的第二道防线


class _StubRetrievalService:
    """绕过第一层 guard 的 Stub——直接返回配置的 ScoredChunk。"""

    def __init__(self, results: list[ScoredChunk]) -> None:
        self._results = results
        self.last_query: RetrievalQuery | None = None

    def search(self, query: RetrievalQuery) -> list[ScoredChunk]:
        self.last_query = query
        return list(self._results)


def _stub_svc(results: list[ScoredChunk]) -> _StubRetrievalService:
    return _StubRetrievalService(results)


def test_orchestrated_final_guard_version_mismatch() -> None:
    """Rogue chunk 到达 Orchestrated 自身 guard（Stub 绕过第一层）。"""
    pid, v1 = uuid4(), uuid4()
    rogue = _make_scored(uuid4(), pid, uuid4())
    stub = _stub_svc([rogue])
    rw_gw = FakeQueryRewriteGateway(result="rw")
    rr_gw = FakeRerankGateway()
    called_rerank = False

    class _SpyRerank(RerankService):
        def rerank(self, *args, **kwargs):  # noqa: ANN
            nonlocal called_rerank
            called_rerank = True
            return []

    svc = OrchestratedRetrievalService(
        query_rewriter=QueryRewriter(rw_gw),
        retrieval_service=stub,
        rerank_service=_SpyRerank(rr_gw),
        evidence_selector=EvidenceSelector(),
    )
    q = RetrievalQuery(project_id=pid, text="q", document_version_ids=(v1,))
    with pytest.raises(ModelConfigurationError):
        svc.search(q)
    assert stub.last_query is not None
    assert stub.last_query.document_version_ids == (v1,)
    assert not called_rerank


def test_orchestrated_final_guard_project_mismatch() -> None:
    """跨 project rogue chunk 到达 Orchestrated 自身 guard。"""
    pid = uuid4()
    rogue = _make_scored(uuid4(), uuid4())
    stub = _stub_svc([rogue])
    svc = OrchestratedRetrievalService(
        query_rewriter=QueryRewriter(FakeQueryRewriteGateway()),
        retrieval_service=stub,
        rerank_service=RerankService(FakeRerankGateway()),
        evidence_selector=EvidenceSelector(),
    )
    q = RetrievalQuery(project_id=pid, text="q")
    with pytest.raises(ModelConfigurationError):
        svc.search(q)


def test_orchestrated_rerank_input_limit_fallback_scope() -> None:
    """rerank input-limit fallback 后 Evidence 仍在 scope。"""
    pid, v1, v2 = uuid4(), uuid4(), uuid4()
    sc1 = _make_scored(uuid4(), pid, v1)
    sc2 = _make_scored(uuid4(), pid, v2)
    rr_gw = FakeRerankGateway(fail_input_limit=True)
    idx = _FakeRetrievalIndex(results=[sc1, sc2])
    svc = OrchestratedRetrievalService(
        query_rewriter=QueryRewriter(FakeQueryRewriteGateway()),
        retrieval_service=RetrievalService(
            embedding_gateway=_FakeEmbedding(),
            sparse_encoder=_FakeSparseEncoder(),
            retrieval_index=idx,
        ),
        rerank_service=RerankService(rr_gw),
        evidence_selector=EvidenceSelector(),
    )
    q = RetrievalQuery(project_id=pid, text="q", document_version_ids=(v1, v2))
    result = svc.search(q)
    assert not result.rerank_applied
    for ev in result.evidence:
        assert ev.chunk.document_version_id in (v1, v2)
    assert DegradationCode.RERANK_INPUT_LIMIT in result.degradations
