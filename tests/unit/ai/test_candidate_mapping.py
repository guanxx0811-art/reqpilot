"""Candidate 映射测试。"""

from __future__ import annotations

from uuid import uuid4

import pytest

from reqpilot.application.ai.candidate_mapping import (
    CandidateHandle,
    HandledRequirementCandidate,
    RequirementCandidateCatalog,
)
from reqpilot.application.ai.errors import InvalidCandidateCountError


class TestCandidateHandle:
    def test_r1_valid(self) -> None:
        h = CandidateHandle("R1")
        assert h.value == "R1"

    def test_r50_valid(self) -> None:
        h = CandidateHandle("R50")
        assert h.value == "R50"

    def test_r0_invalid(self) -> None:
        with pytest.raises(ValueError):
            CandidateHandle("R0")

    def test_format_invalid(self) -> None:
        with pytest.raises(ValueError):
            CandidateHandle("S1")


class TestRequirementCandidateCatalog:
    def _make_candidate(self, **kw) -> HandledRequirementCandidate:
        defaults = dict(
            handle=CandidateHandle("R1"),
            title="T",
            requirement_type="functional",
        )
        defaults.update(kw)
        return HandledRequirementCandidate(**defaults)

    def test_from_candidates(self) -> None:
        c1 = self._make_candidate(
            citation_ids=("E1",),
            insufficient_evidence=False,
        )
        c2 = self._make_candidate(
            citation_ids=("E2",),
            insufficient_evidence=False,
        )
        catalog = RequirementCandidateCatalog.from_candidates([c1, c2], uuid4())
        assert len(catalog) == 2
        assert catalog.candidates[0].handle.value == "R1"
        assert catalog.candidates[1].handle.value == "R2"

    def test_max_50(self) -> None:
        candidates = [
            self._make_candidate(
                citation_ids=("E1",),
                insufficient_evidence=False,
            )
            for _ in range(50)
        ]
        catalog = RequirementCandidateCatalog.from_candidates(candidates, uuid4())
        assert len(catalog) == 50

    def test_exceeds_50(self) -> None:
        candidates = [
            self._make_candidate(
                citation_ids=("E1",),
                insufficient_evidence=False,
            )
            for _ in range(51)
        ]
        with pytest.raises(InvalidCandidateCountError):
            RequirementCandidateCatalog.from_candidates(candidates, uuid4())

    def test_insufficient_evidence_with_citation_rejected(self) -> None:
        with pytest.raises(ValueError, match="citation_ids 必须为空"):
            self._make_candidate(
                insufficient_evidence=True,
                insufficient_evidence_reason="原文模糊",
                citation_ids=("E1",),
            )

    def test_sufficient_without_citation_rejected(self) -> None:
        with pytest.raises(ValueError, match="不能为空"):
            self._make_candidate(
                insufficient_evidence=False,
                citation_ids=(),
            )

    def test_insufficient_without_reason_rejected(self) -> None:
        with pytest.raises(ValueError, match="不能为空"):
            self._make_candidate(
                insufficient_evidence=True,
                citation_ids=(),
                insufficient_evidence_reason=None,
            )

    def test_handle_not_origin_key(self) -> None:
        """R handle 不作为 origin_key。"""
        c = self._make_candidate(
            citation_ids=("E1",),
            insufficient_evidence=False,
        )
        catalog = RequirementCandidateCatalog.from_candidates([c], uuid4())
        # R handle 只是临时标识
        assert catalog.candidates[0].handle.value == "R1"
        assert catalog.candidates[0].handle.value.startswith("R")
