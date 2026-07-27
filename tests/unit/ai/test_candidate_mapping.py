"""Candidate 映射测试。"""

from __future__ import annotations

from uuid import uuid4

import pytest

from reqpilot.application.ai.candidate_mapping import RequirementCandidateCatalog
from reqpilot.application.ai.citation_mapping import CitationCatalog
from reqpilot.application.ai.errors import (
    DuplicateRequirementCandidateError,
    UnknownCitationHandleError,
)
from reqpilot.application.ai.schemas import (
    RequirementCandidateSchema,
    RequirementExtractionOutput,
)
from reqpilot.domain.enums import RequirementType
from reqpilot.domain.evidence.entity import Evidence


def _make_evidence(project_id, review_run_id, chunk_id=None, text="ev") -> Evidence:
    return Evidence(
        project_id=project_id,
        review_run_id=review_run_id,
        document_id=uuid4(),
        document_version_id=uuid4(),
        chunk_id=chunk_id or uuid4(),
        chunk_index=0,
        text_snapshot=text,
        reference_snapshot="ref",
        source_type="pdf",
    )


class TestDirectConstructorStrictBool:
    pid = uuid4()
    rid = uuid4()

    @pytest.mark.parametrize(
        "bad_value",
        ["true", "false", 1, 0, 1.0, 0.0, None, object()],
    )
    def test_non_bool_evidence_sufficient_rejected(self, bad_value: object) -> None:
        with pytest.raises(ValueError, match="必须为 bool"):
            RequirementCandidateCatalog(
                candidates=(),
                project_id=self.pid,
                review_run_id=self.rid,
                evidence_sufficient=bad_value,  # type: ignore[arg-type]
            )

    def test_true_with_empty_candidates_legal(self) -> None:
        catalog = RequirementCandidateCatalog(
            candidates=(),
            project_id=self.pid,
            review_run_id=self.rid,
            evidence_sufficient=True,
        )
        assert len(catalog) == 0
        assert catalog.evidence_sufficient is True
        assert catalog.insufficient_evidence_reason is None

    def test_false_legal(self) -> None:
        catalog = RequirementCandidateCatalog(
            candidates=(),
            project_id=self.pid,
            review_run_id=self.rid,
            evidence_sufficient=False,
            insufficient_evidence_reason="原文模糊",
        )
        assert len(catalog) == 0
        assert catalog.evidence_sufficient is False

    def test_false_blank_reason_rejected(self) -> None:
        with pytest.raises(ValueError):
            RequirementCandidateCatalog(
                candidates=(),
                project_id=self.pid,
                review_run_id=self.rid,
                evidence_sufficient=False,
                insufficient_evidence_reason="   ",
            )

    def test_true_with_reason_rejected(self) -> None:
        with pytest.raises(ValueError):
            RequirementCandidateCatalog(
                candidates=(),
                project_id=self.pid,
                review_run_id=self.rid,
                evidence_sufficient=True,
                insufficient_evidence_reason="should not be here",
            )


class TestCandidateMapper:
    def test_from_output_sufficient(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(pid, rid)
        catalog = CitationCatalog.from_evidence_list([ev], pid, rid)

        output = RequirementExtractionOutput(
            candidates=[
                RequirementCandidateSchema(
                    title="用户登录",
                    requirement_type=RequirementType.FUNCTIONAL,
                    citation_ids=["E1"],
                )
            ],
            evidence_sufficient=True,
        )
        result = RequirementCandidateCatalog.from_output(output, catalog)
        assert len(result) == 1
        c = result.candidates[0]
        assert c.handle.value == "R1"
        assert c.resolved_evidence_ids == (ev.id,)
        assert result.project_id == pid
        assert result.review_run_id == rid

    def test_from_output_insufficient(self) -> None:
        pid = uuid4()
        rid = uuid4()
        catalog = CitationCatalog.from_evidence_list([_make_evidence(pid, rid)], pid, rid)
        output = RequirementExtractionOutput(
            candidates=[], evidence_sufficient=False, insufficient_evidence_reason="原文模糊"
        )
        result = RequirementCandidateCatalog.from_output(output, catalog)
        assert len(result) == 0
        assert result.evidence_sufficient is False
        assert result.project_id == pid
        assert result.review_run_id == rid

    def test_unknown_citation_rejected(self) -> None:
        pid = uuid4()
        rid = uuid4()
        catalog = CitationCatalog.from_evidence_list([_make_evidence(pid, rid)], pid, rid)
        output = RequirementExtractionOutput(
            candidates=[
                RequirementCandidateSchema(
                    title="T", requirement_type=RequirementType.FUNCTIONAL, citation_ids=["E99"]
                )
            ],
            evidence_sufficient=True,
        )
        with pytest.raises(UnknownCitationHandleError):
            RequirementCandidateCatalog.from_output(output, catalog)

    def test_multiple_candidates_r_handles(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev1 = _make_evidence(pid, rid)
        ev2 = _make_evidence(pid, rid)
        catalog = CitationCatalog.from_evidence_list([ev1, ev2], pid, rid)
        output = RequirementExtractionOutput(
            candidates=[
                RequirementCandidateSchema(
                    title="T1", requirement_type=RequirementType.FUNCTIONAL, citation_ids=["E1"]
                ),
                RequirementCandidateSchema(
                    title="T2", requirement_type=RequirementType.DATA, citation_ids=["E2"]
                ),
            ],
            evidence_sufficient=True,
        )
        result = RequirementCandidateCatalog.from_output(output, catalog)
        assert result.candidates[0].handle.value == "R1"
        assert result.candidates[1].handle.value == "R2"

    def test_duplicate_candidate_rejected(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(pid, rid)
        catalog = CitationCatalog.from_evidence_list([ev], pid, rid)
        c = RequirementCandidateSchema(
            title="Same", requirement_type=RequirementType.FUNCTIONAL, citation_ids=["E1"]
        )
        output = RequirementExtractionOutput(candidates=[c, c], evidence_sufficient=True)
        with pytest.raises(DuplicateRequirementCandidateError):
            RequirementCandidateCatalog.from_output(output, catalog)

    def test_no_uuid_generated(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(pid, rid)
        catalog = CitationCatalog.from_evidence_list([ev], pid, rid)
        output = RequirementExtractionOutput(
            candidates=[
                RequirementCandidateSchema(
                    title="T", requirement_type=RequirementType.FUNCTIONAL, citation_ids=["E1"]
                )
            ],
            evidence_sufficient=True,
        )
        result = RequirementCandidateCatalog.from_output(output, catalog)
        c = result.candidates[0]
        assert not hasattr(c, "id")
        assert not hasattr(c, "project_id")
        assert not hasattr(c, "origin_key")
