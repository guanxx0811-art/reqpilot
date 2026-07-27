"""Candidate 映射测试。"""

from __future__ import annotations

from uuid import uuid4

import pytest

from reqpilot.application.ai.candidate_mapping import (
    CandidateHandle,
    RequirementCandidateCatalog,
)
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
        result = RequirementCandidateCatalog.from_output(output, catalog, pid)
        assert len(result) == 1
        c = result.candidates[0]
        assert c.handle.value == "R1"
        assert c.title == "用户登录"
        assert c.requirement_type is RequirementType.FUNCTIONAL
        assert c.resolved_evidence_ids == (ev.id,)

    def test_from_output_insufficient(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(pid, rid)
        catalog = CitationCatalog.from_evidence_list([ev], pid, rid)

        output = RequirementExtractionOutput(
            candidates=[],
            evidence_sufficient=False,
            insufficient_evidence_reason="原文模糊",
        )
        result = RequirementCandidateCatalog.from_output(output, catalog, pid)
        assert len(result) == 0
        assert result.evidence_sufficient is False
        assert result.insufficient_evidence_reason == "原文模糊"

    def test_unknown_citation_handle_rejected(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(pid, rid)
        catalog = CitationCatalog.from_evidence_list([ev], pid, rid)

        output = RequirementExtractionOutput(
            candidates=[
                RequirementCandidateSchema(
                    title="T",
                    requirement_type=RequirementType.FUNCTIONAL,
                    citation_ids=["E99"],
                )
            ],
            evidence_sufficient=True,
        )
        with pytest.raises(UnknownCitationHandleError):
            RequirementCandidateCatalog.from_output(output, catalog, pid)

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
        result = RequirementCandidateCatalog.from_output(output, catalog, pid)
        assert len(result) == 2
        assert result.candidates[0].handle.value == "R1"
        assert result.candidates[1].handle.value == "R2"

    def test_handle_not_origin_key(self) -> None:
        """R handle 只是临时标识，不作为 origin_key。"""
        assert not hasattr(CandidateHandle("R1"), "origin_key")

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
            RequirementCandidateCatalog.from_output(output, catalog, pid)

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
        result = RequirementCandidateCatalog.from_output(output, catalog, pid)
        c = result.candidates[0]
        assert not hasattr(c, "id")
        assert not hasattr(c, "project_id")
        assert not hasattr(c, "origin_key")
