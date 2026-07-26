"""Phase 3 B5 领域类型单元测试。"""

from __future__ import annotations

from uuid import uuid4

import pytest

from reqpilot.domain.retrieval.entity import EvidenceCandidate, ScoredChunk
from reqpilot.domain.retrieval.model_types import (
    DegradationCode,
    OrchestratedRetrievalResult,
    QueryRewriteResponse,
    RerankedChunk,
    RerankScore,
    reranked_to_scored,
)


def _scored(**overrides: object) -> ScoredChunk:
    defaults: dict[str, object] = {
        "project_id": uuid4(),
        "document_id": uuid4(),
        "document_version_id": uuid4(),
        "chunk_id": uuid4(),
        "chunk_index": 0,
        "text": "test text",
        "source_type": "paragraph",
        "char_count": 9,
        "score": 0.02,
    }
    defaults.update({k: v for k, v in overrides.items() if v is not None})
    return ScoredChunk(**defaults)  # type: ignore[arg-type]


# ==================================================================
# QueryRewriteResponse
# ==================================================================


class TestQueryRewriteResponse:
    def test_valid(self) -> None:
        r = QueryRewriteResponse(rewritten_query="hello")
        assert r.validated_rewrite() == "hello"

    def test_strips_whitespace(self) -> None:
        r = QueryRewriteResponse(rewritten_query="   hello world   ")
        assert r.validated_rewrite() == "hello world"

    def test_blank_rejected(self) -> None:
        r = QueryRewriteResponse(rewritten_query="   ")
        with pytest.raises(ValueError, match="不能为空白"):
            r.validated_rewrite()

    def test_over_4096_rejected(self) -> None:
        r = QueryRewriteResponse(rewritten_query="x" * 4097)
        with pytest.raises(ValueError, match="4096"):
            r.validated_rewrite()

    def test_exactly_4096_accepted(self) -> None:
        r = QueryRewriteResponse(rewritten_query="x" * 4096)
        assert r.validated_rewrite() == "x" * 4096

    def test_extra_field_rejected(self) -> None:
        with pytest.raises(ValueError):
            QueryRewriteResponse(rewritten_query="ok", extra="bad")  # type: ignore[call-arg]


# ==================================================================
# RerankScore
# ==================================================================


class TestRerankScore:
    def test_valid(self) -> None:
        rs = RerankScore(index=0, relevance_score=0.95)
        assert rs.index == 0
        assert rs.relevance_score == 0.95

    def test_bool_index_rejected(self) -> None:
        with pytest.raises(ValueError, match="bool"):
            RerankScore(index=True, relevance_score=0.5)  # type: ignore[arg-type]

    def test_negative_index_rejected(self) -> None:
        with pytest.raises(ValueError, match=">="):
            RerankScore(index=-1, relevance_score=0.5)

    def test_nan_score_rejected(self) -> None:
        with pytest.raises(ValueError, match="有限"):
            RerankScore(index=0, relevance_score=float("nan"))

    def test_inf_score_rejected(self) -> None:
        with pytest.raises(ValueError, match="有限"):
            RerankScore(index=0, relevance_score=float("inf"))

    def test_bool_score_rejected(self) -> None:
        with pytest.raises(ValueError, match="bool"):
            RerankScore(index=0, relevance_score=True)  # type: ignore[arg-type]


# ==================================================================
# RerankedChunk
# ==================================================================


class TestRerankedChunk:
    def test_valid(self) -> None:
        sc = _scored()
        rc = RerankedChunk(chunk=sc, rerank_score=0.9, rerank_rank=1)
        assert rc.chunk is sc
        assert rc.rerank_score == 0.9
        assert rc.rerank_rank == 1

    def test_rank_starts_at_1(self) -> None:
        sc = _scored()
        with pytest.raises(ValueError, match=">= 1"):
            RerankedChunk(chunk=sc, rerank_score=0.5, rerank_rank=0)

    def test_bool_rank_rejected(self) -> None:
        sc = _scored()
        with pytest.raises(ValueError, match="bool"):
            RerankedChunk(chunk=sc, rerank_score=0.5, rerank_rank=True)  # type: ignore[arg-type]

    def test_nan_rerank_score_rejected(self) -> None:
        sc = _scored()
        with pytest.raises(ValueError, match="有限"):
            RerankedChunk(chunk=sc, rerank_score=float("nan"), rerank_rank=1)

    def test_original_score_preserved(self) -> None:
        sc = _scored(score=0.03)
        rc = RerankedChunk(chunk=sc, rerank_score=0.99, rerank_rank=1)
        assert rc.chunk.score == 0.03
        assert rc.rerank_score == 0.99

    def test_input_not_modified(self) -> None:
        sc = _scored(score=0.03)
        original_score = sc.score
        RerankedChunk(chunk=sc, rerank_score=0.88, rerank_rank=1)
        assert sc.score == original_score


# ==================================================================
# reranked_to_scored
# ==================================================================


class TestRerankedToScored:
    def test_score_replaced_with_rerank(self) -> None:
        sc = _scored(score=0.01)
        rc = RerankedChunk(chunk=sc, rerank_score=0.999, rerank_rank=1)
        converted = reranked_to_scored(rc)
        assert converted.score == 0.999
        assert converted.chunk_id == sc.chunk_id
        assert converted.text == sc.text

    def test_other_fields_identical(self) -> None:
        sc = _scored(text="unchanged text", char_count=14)
        rc = RerankedChunk(chunk=sc, rerank_score=0.5, rerank_rank=1)
        converted = reranked_to_scored(rc)
        assert converted.text == "unchanged text"
        assert converted.char_count == 14
        assert converted.project_id == sc.project_id
        assert converted.document_id == sc.document_id


# ==================================================================
# DegradationCode
# ==================================================================


class TestDegradationCode:
    def test_values_are_stable_strings(self) -> None:
        assert DegradationCode.QUERY_REWRITE_TRANSIENT_FAILURE == "QUERY_REWRITE_TRANSIENT_FAILURE"
        assert DegradationCode.QUERY_REWRITE_INVALID_OUTPUT == "QUERY_REWRITE_INVALID_OUTPUT"
        assert DegradationCode.RERANK_TRANSIENT_FAILURE == "RERANK_TRANSIENT_FAILURE"
        assert DegradationCode.RERANK_INPUT_LIMIT == "RERANK_INPUT_LIMIT"


# ==================================================================
# OrchestratedRetrievalResult
# ==================================================================


class TestOrchestratedRetrievalResult:
    def test_valid_minimal(self) -> None:
        result = OrchestratedRetrievalResult(
            original_query="test query",
            effective_query="test query",
            rewrite_applied=False,
            rerank_applied=False,
            degradations=(),
            evidence=(),
            reranked_chunks=(),
        )
        assert result.original_query == "test query"
        assert not result.rewrite_applied

    def test_effective_must_equal_original_when_no_rewrite(self) -> None:
        with pytest.raises(ValueError, match="effective_query"):
            OrchestratedRetrievalResult(
                original_query="original",
                effective_query="different",
                rewrite_applied=False,
                rerank_applied=False,
                degradations=(),
                evidence=(),
                reranked_chunks=(),
            )

    def test_rewrite_applied_allows_different_effective(self) -> None:
        sc = _scored()
        ev = EvidenceCandidate(chunk=sc, reference="ref")
        result = OrchestratedRetrievalResult(
            original_query="original",
            effective_query="rewritten better",
            rewrite_applied=True,
            rerank_applied=True,
            degradations=(),
            evidence=(ev,),
            reranked_chunks=(),
        )
        assert result.rewrite_applied
        assert result.effective_query == "rewritten better"
