"""B6 retrieval API schema 单元测试。"""

from __future__ import annotations

from uuid import UUID

import pytest
from pydantic import ValidationError as PydanticValidationError

from apps.api.schemas.retrieval import (
    RetrievalDegradationCode,
    RetrievalEvidenceResponse,
    RetrievalScoreType,
    RetrievalSearchRequest,
    RetrievalSearchResponse,
)


class TestRetrievalSearchRequest:
    def test_valid(self) -> None:
        r = RetrievalSearchRequest(query="hello world")
        assert r.query == "hello world"
        assert r.limit == 10

    def test_strips_query(self) -> None:
        r = RetrievalSearchRequest(query="  hello  ")
        assert r.query == "hello"

    def test_blank_query_rejected(self) -> None:
        with pytest.raises(PydanticValidationError):
            RetrievalSearchRequest(query="   ")

    def test_query_4096_ok(self) -> None:
        r = RetrievalSearchRequest(query="x" * 4096)
        assert len(r.query) == 4096

    def test_query_4097_rejected(self) -> None:
        with pytest.raises(PydanticValidationError):
            RetrievalSearchRequest(query="x" * 4097)

    def test_limit_1_ok(self) -> None:
        r = RetrievalSearchRequest(query="q", limit=1)
        assert r.limit == 1

    def test_limit_100_ok(self) -> None:
        r = RetrievalSearchRequest(query="q", limit=100)
        assert r.limit == 100

    def test_limit_0_rejected(self) -> None:
        with pytest.raises(PydanticValidationError):
            RetrievalSearchRequest(query="q", limit=0)

    def test_limit_101_rejected(self) -> None:
        with pytest.raises(PydanticValidationError):
            RetrievalSearchRequest(query="q", limit=101)

    def test_bool_limit_rejected(self) -> None:
        # Pydantic v2 将 bool 视为 int 子类，需要 validator 显式拒绝
        with pytest.raises(PydanticValidationError, match="不允许 bool"):
            RetrievalSearchRequest(query="q", limit=True)  # type: ignore[arg-type]

    def test_extra_field_rejected(self) -> None:
        with pytest.raises(PydanticValidationError):
            RetrievalSearchRequest(query="q", extra="bad")  # type: ignore[call-arg]


class TestRetrievalEvidenceResponse:
    def test_valid(self) -> None:
        ev = RetrievalEvidenceResponse(
            rank=1,
            reference="doc · version:uuid",
            text="sample text",
            chunk_id=UUID("a0000000-0000-0000-0000-000000000001"),
            document_id=UUID("10000000-0000-0000-0000-000000000001"),
            document_version_id=UUID("11000000-0000-0000-0000-000000000001"),
            source_type="paragraph",
            chunk_index=0,
            score=0.95,
            score_type=RetrievalScoreType.RERANK,
        )
        assert ev.rank == 1
        assert ev.score_type == RetrievalScoreType.RERANK

    def test_score_type_rrf(self) -> None:
        ev = RetrievalEvidenceResponse(
            rank=1,
            reference="r",
            text="t",
            chunk_id=UUID("a0000000-0000-0000-0000-000000000001"),
            document_id=UUID("10000000-0000-0000-0000-000000000001"),
            document_version_id=UUID("11000000-0000-0000-0000-000000000001"),
            source_type="paragraph",
            chunk_index=0,
            score=0.015,
            score_type=RetrievalScoreType.RRF,
        )
        assert ev.score_type == RetrievalScoreType.RRF

    def test_location_fields_nullable(self) -> None:
        ev = RetrievalEvidenceResponse(
            rank=1,
            reference="r",
            text="t",
            chunk_id=UUID("a0000000-0000-0000-0000-000000000001"),
            document_id=UUID("10000000-0000-0000-0000-000000000001"),
            document_version_id=UUID("11000000-0000-0000-0000-000000000001"),
            source_type="paragraph",
            chunk_index=0,
            score=0.5,
            score_type=RetrievalScoreType.RRF,
            page_number=None,
            sheet_name=None,
        )
        assert ev.page_number is None

    def test_extra_field_rejected(self) -> None:
        with pytest.raises(PydanticValidationError):
            RetrievalEvidenceResponse(
                rank=1,
                reference="r",
                text="t",
                chunk_id=UUID("a0000000-0000-0000-0000-000000000001"),
                document_id=UUID("10000000-0000-0000-0000-000000000001"),
                document_version_id=UUID("11000000-0000-0000-0000-000000000001"),
                source_type="paragraph",
                chunk_index=0,
                score=0.5,
                score_type=RetrievalScoreType.RRF,
                source_metadata={},  # type: ignore[call-arg]
            )


class TestDegradationEnum:
    def test_maps_from_domain_values(self) -> None:
        assert (
            RetrievalDegradationCode.QUERY_REWRITE_TRANSIENT_FAILURE
            == "QUERY_REWRITE_TRANSIENT_FAILURE"
        )
        assert RetrievalDegradationCode.RERANK_INPUT_LIMIT == "RERANK_INPUT_LIMIT"


class TestRetrievalSearchResponse:
    def test_valid(self) -> None:
        ev = RetrievalEvidenceResponse(
            rank=1,
            reference="r",
            text="t",
            chunk_id=UUID("a0000000-0000-0000-0000-000000000001"),
            document_id=UUID("10000000-0000-0000-0000-000000000001"),
            document_version_id=UUID("11000000-0000-0000-0000-000000000001"),
            source_type="paragraph",
            chunk_index=0,
            score=0.5,
            score_type=RetrievalScoreType.RRF,
        )
        resp = RetrievalSearchResponse(
            project_id=UUID("00000000-0000-0000-0000-000000000001"),
            original_query="q",
            effective_query="q",
            rewrite_applied=True,
            rerank_applied=False,
            degradations=(),
            evidence=(ev,),
        )
        assert resp.project_id is not None
