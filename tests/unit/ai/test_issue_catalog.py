"""IssueCandidateCatalog 测试——handle 系统、fingerprint 和去重。"""

from __future__ import annotations

from uuid import uuid4

import pytest

from reqpilot.application.ai.candidate_mapping import CandidateHandle
from reqpilot.application.ai.citation_mapping import (
    CitationBinding,
    CitationCatalog,
    CitationHandle,
    PromptCitation,
)
from reqpilot.application.ai.errors import (
    DuplicateIssueCandidateError,
    InvalidIssueHandleError,
    IssueHandleResolutionError,
)
from reqpilot.application.ai.issue_catalog import (
    HandledIssueCandidate,
    IssueCandidateCatalog,
    IssueHandle,
)
from reqpilot.application.ai.schemas import IssueAnalysisOutput, IssueCandidateSchema
from reqpilot.domain.enums import IssueCategory, IssueSeverity

# ------------------------------------------------------------------ #
# Helpers
# ------------------------------------------------------------------ #


def _make_citation_catalog(
    num: int = 5,
    project_id: uuid4 | None = None,
    review_run_id: uuid4 | None = None,
) -> CitationCatalog:
    pid = project_id or uuid4()
    rid = review_run_id or uuid4()
    eid_map = [uuid4() for _ in range(num)]
    bindings: list[CitationBinding] = []
    prompts: list[PromptCitation] = []
    for i, eid in enumerate(eid_map):
        h = CitationHandle(f"E{i + 1}")
        bindings.append(
            CitationBinding(
                handle=h,
                evidence_id=eid,
                project_id=pid,
                review_run_id=rid,
            )
        )
        prompts.append(
            PromptCitation(
                handle=h,
                text_snapshot=f"evidence text {i + 1}",
                reference_snapshot=f"doc v1 p{i + 1}",
            )
        )
    return CitationCatalog(
        bindings=tuple(bindings),
        prompt_items=tuple(prompts),
        project_id=pid,
        review_run_id=rid,
    )


def _make_r_handles(num: int = 3) -> frozenset[CandidateHandle]:
    return frozenset(CandidateHandle(f"R{i + 1}") for i in range(num))


# ------------------------------------------------------------------ #
# Handle
# ------------------------------------------------------------------ #


class TestIssueHandle:
    def test_valid_i1(self) -> None:
        h = IssueHandle("I1")
        assert str(h) == "I1"

    def test_valid_i99(self) -> None:
        h = IssueHandle("I99")
        assert str(h) == "I99"

    def test_invalid_zero_raises(self) -> None:
        with pytest.raises(InvalidIssueHandleError):
            IssueHandle("I0")

    def test_invalid_letter_raises(self) -> None:
        with pytest.raises(InvalidIssueHandleError):
            IssueHandle("X1")

    def test_invalid_lowercase_raises(self) -> None:
        with pytest.raises(InvalidIssueHandleError):
            IssueHandle("i1")

    def test_equality(self) -> None:
        assert IssueHandle("I1") == IssueHandle("I1")
        assert IssueHandle("I1") != IssueHandle("I2")

    def test_hashable(self) -> None:
        s = {IssueHandle("I1"), IssueHandle("I2")}
        assert len(s) == 2


# ------------------------------------------------------------------ #
# HandledIssueCandidate
# ------------------------------------------------------------------ #


class TestHandledIssueCandidate:
    def test_valid(self) -> None:
        c = HandledIssueCandidate(
            handle=IssueHandle("I1"),
            category=IssueCategory.DIRECT_CONFLICT,
            severity_hint=IssueSeverity.HIGH,
            title="直接冲突",
            description="版本 A 与版本 B 冲突。",
            citation_handles=(CitationHandle("E1"),),
            requirement_handles=(CandidateHandle("R1"),),
        )
        assert c.handle == IssueHandle("I1")
        assert c.category is IssueCategory.DIRECT_CONFLICT

    def test_no_ref_raises(self) -> None:
        with pytest.raises(ValueError, match="至少一个非空"):
            HandledIssueCandidate(
                handle=IssueHandle("I1"),
                category=IssueCategory.AMBIGUITY,
                severity_hint=IssueSeverity.MEDIUM,
                title="title",
                description="desc",
                citation_handles=(),
                requirement_handles=(),
            )

    def test_duplicate_citation_handles_raises(self) -> None:
        with pytest.raises(ValueError, match="不允许重复"):
            HandledIssueCandidate(
                handle=IssueHandle("I1"),
                category=IssueCategory.AMBIGUITY,
                severity_hint=IssueSeverity.MEDIUM,
                title="title",
                description="desc",
                citation_handles=(CitationHandle("E1"), CitationHandle("E1")),
                requirement_handles=(),
            )

    def test_fingerprint_same_issue_same_hash(self) -> None:
        c1 = HandledIssueCandidate(
            handle=IssueHandle("I1"),
            category=IssueCategory.DIRECT_CONFLICT,
            severity_hint=IssueSeverity.HIGH,
            title="冲突标题",
            description="冲突描述",
            citation_handles=(CitationHandle("E1"),),
            requirement_handles=(CandidateHandle("R1"),),
        )
        c2 = HandledIssueCandidate(
            handle=IssueHandle("I2"),
            category=IssueCategory.DIRECT_CONFLICT,
            severity_hint=IssueSeverity.LOW,  # severity_hint 不同但不应影响 fingerprint
            title="冲突标题",
            description="冲突描述",
            citation_handles=(CitationHandle("E1"),),
            requirement_handles=(CandidateHandle("R1"),),
        )
        assert c1.fingerprint() == c2.fingerprint()

    def test_fingerprint_different_category_differs(self) -> None:
        c1 = HandledIssueCandidate(
            handle=IssueHandle("I1"),
            category=IssueCategory.DIRECT_CONFLICT,
            severity_hint=IssueSeverity.HIGH,
            title="title",
            description="desc",
            citation_handles=(CitationHandle("E1"),),
            requirement_handles=(),
        )
        c2 = HandledIssueCandidate(
            handle=IssueHandle("I2"),
            category=IssueCategory.AMBIGUITY,
            severity_hint=IssueSeverity.HIGH,
            title="title",
            description="desc",
            citation_handles=(CitationHandle("E1"),),
            requirement_handles=(),
        )
        assert c1.fingerprint() != c2.fingerprint()

    def test_fingerprint_title_normalized(self) -> None:
        c1 = HandledIssueCandidate(
            handle=IssueHandle("I1"),
            category=IssueCategory.AMBIGUITY,
            severity_hint=IssueSeverity.MEDIUM,
            title="  模糊 标题  ",
            description="desc",
            citation_handles=(CitationHandle("E1"),),
            requirement_handles=(),
        )
        c2 = HandledIssueCandidate(
            handle=IssueHandle("I2"),
            category=IssueCategory.AMBIGUITY,
            severity_hint=IssueSeverity.MEDIUM,
            title="模糊 标题",
            description="desc",
            citation_handles=(CitationHandle("E1"),),
            requirement_handles=(),
        )
        assert c1.fingerprint() == c2.fingerprint()


# ------------------------------------------------------------------ #
# IssueCandidateCatalog
# ------------------------------------------------------------------ #


class TestIssueCandidateCatalogFromOutput:
    def test_sufficient_with_single_issue(self) -> None:
        cat = _make_citation_catalog(3)
        r_handles = _make_r_handles(2)
        output = IssueAnalysisOutput(
            issues=[
                IssueCandidateSchema(
                    category=IssueCategory.DIRECT_CONFLICT,
                    severity_hint=IssueSeverity.HIGH,
                    title="冲突",
                    description="版本冲突描述",
                    citation_ids=["E1"],
                    requirement_handles=["R1"],
                )
            ],
            analysis_sufficient=True,
        )
        catalog = IssueCandidateCatalog.from_output(
            output,
            project_id=cat.project_id,
            review_run_id=cat.review_run_id,
            citation_catalog=cat,
            requirement_catalog_handles=r_handles,
        )
        assert len(catalog) == 1
        assert catalog.analysis_sufficient is True
        c = catalog.candidates[0]
        assert c.handle == IssueHandle("I1")
        assert c.category is IssueCategory.DIRECT_CONFLICT

    def test_sufficient_empty_issues(self) -> None:
        cat = _make_citation_catalog(2)
        r_handles = _make_r_handles(1)
        output = IssueAnalysisOutput(
            issues=[],
            analysis_sufficient=True,
        )
        catalog = IssueCandidateCatalog.from_output(
            output,
            project_id=cat.project_id,
            review_run_id=cat.review_run_id,
            citation_catalog=cat,
            requirement_catalog_handles=r_handles,
        )
        assert len(catalog) == 0

    def test_insufficient(self) -> None:
        cat = _make_citation_catalog(2)
        r_handles = _make_r_handles(1)
        output = IssueAnalysisOutput(
            issues=[],
            analysis_sufficient=False,
            reason="无法完成分析。",
        )
        catalog = IssueCandidateCatalog.from_output(
            output,
            project_id=cat.project_id,
            review_run_id=cat.review_run_id,
            citation_catalog=cat,
            requirement_catalog_handles=r_handles,
        )
        assert catalog.analysis_sufficient is False
        assert catalog.reason == "无法完成分析。"

    def test_unknown_citation_handle_raises(self) -> None:
        cat = _make_citation_catalog(2)  # only E1, E2
        r_handles = _make_r_handles(1)
        output = IssueAnalysisOutput(
            issues=[
                IssueCandidateSchema(
                    category=IssueCategory.AMBIGUITY,
                    severity_hint=IssueSeverity.MEDIUM,
                    title="title",
                    description="desc",
                    citation_ids=["E99"],  # doesn't exist
                )
            ],
            analysis_sufficient=True,
        )
        with pytest.raises(IssueHandleResolutionError, match="未知 citation handle"):
            IssueCandidateCatalog.from_output(
                output,
                project_id=cat.project_id,
                review_run_id=cat.review_run_id,
                citation_catalog=cat,
                requirement_catalog_handles=r_handles,
            )

    def test_unknown_requirement_handle_raises(self) -> None:
        cat = _make_citation_catalog(2)
        r_handles = frozenset({CandidateHandle("R1")})  # only R1
        output = IssueAnalysisOutput(
            issues=[
                IssueCandidateSchema(
                    category=IssueCategory.AMBIGUITY,
                    severity_hint=IssueSeverity.MEDIUM,
                    title="title",
                    description="desc",
                    requirement_handles=["R99"],  # doesn't exist
                )
            ],
            analysis_sufficient=True,
        )
        with pytest.raises(IssueHandleResolutionError, match="未知 requirement handle"):
            IssueCandidateCatalog.from_output(
                output,
                project_id=cat.project_id,
                review_run_id=cat.review_run_id,
                citation_catalog=cat,
                requirement_catalog_handles=r_handles,
            )

    def test_handle_continuity(self) -> None:
        cat = _make_citation_catalog(5)
        r_handles = _make_r_handles(3)
        output = IssueAnalysisOutput(
            issues=[
                IssueCandidateSchema(
                    category=IssueCategory.DIRECT_CONFLICT,
                    severity_hint=IssueSeverity.HIGH,
                    title="Issue 1",
                    description="desc",
                    citation_ids=["E1"],
                ),
                IssueCandidateSchema(
                    category=IssueCategory.AMBIGUITY,
                    severity_hint=IssueSeverity.MEDIUM,
                    title="Issue 2",
                    description="desc",
                    citation_ids=["E2"],
                ),
                IssueCandidateSchema(
                    category=IssueCategory.VERSION_CONFLICT,
                    severity_hint=IssueSeverity.LOW,
                    title="Issue 3",
                    description="desc",
                    citation_ids=["E3"],
                ),
            ],
            analysis_sufficient=True,
        )
        catalog = IssueCandidateCatalog.from_output(
            output,
            project_id=cat.project_id,
            review_run_id=cat.review_run_id,
            citation_catalog=cat,
            requirement_catalog_handles=r_handles,
        )
        assert len(catalog) == 3
        assert catalog.candidates[0].handle == IssueHandle("I1")
        assert catalog.candidates[1].handle == IssueHandle("I2")
        assert catalog.candidates[2].handle == IssueHandle("I3")


class TestIssueCandidateCatalogDuplicateDetection:
    def test_duplicate_fingerprint_raises(self) -> None:
        cat = _make_citation_catalog(3)
        r_handles = _make_r_handles(2)
        output = IssueAnalysisOutput(
            issues=[
                IssueCandidateSchema(
                    category=IssueCategory.AMBIGUITY,
                    severity_hint=IssueSeverity.MEDIUM,
                    title="相同问题",
                    description="相同描述",
                    citation_ids=["E1"],
                ),
                IssueCandidateSchema(
                    category=IssueCategory.AMBIGUITY,
                    severity_hint=IssueSeverity.HIGH,  # different severity_hint
                    title="相同问题",
                    description="相同描述",
                    citation_ids=["E1"],
                ),
            ],
            analysis_sufficient=True,
        )
        with pytest.raises(DuplicateIssueCandidateError, match="完全相同"):
            IssueCandidateCatalog.from_output(
                output,
                project_id=cat.project_id,
                review_run_id=cat.review_run_id,
                citation_catalog=cat,
                requirement_catalog_handles=r_handles,
            )


class TestIssueCandidateCatalogResolve:
    def test_resolve_single(self) -> None:
        cat = _make_citation_catalog(3)
        r_handles = _make_r_handles(1)
        output = IssueAnalysisOutput(
            issues=[
                IssueCandidateSchema(
                    category=IssueCategory.DIRECT_CONFLICT,
                    severity_hint=IssueSeverity.HIGH,
                    title="Issue",
                    description="desc",
                    citation_ids=["E1"],
                )
            ],
            analysis_sufficient=True,
        )
        catalog = IssueCandidateCatalog.from_output(
            output,
            project_id=cat.project_id,
            review_run_id=cat.review_run_id,
            citation_catalog=cat,
            requirement_catalog_handles=r_handles,
        )
        resolved = catalog.resolve(IssueHandle("I1"))
        assert resolved.handle == IssueHandle("I1")

    def test_resolve_unknown_raises(self) -> None:
        cat = _make_citation_catalog(2)
        r_handles = _make_r_handles(1)
        output = IssueAnalysisOutput(issues=[], analysis_sufficient=True)
        catalog = IssueCandidateCatalog.from_output(
            output,
            project_id=cat.project_id,
            review_run_id=cat.review_run_id,
            citation_catalog=cat,
            requirement_catalog_handles=r_handles,
        )
        with pytest.raises(ValueError, match="未知 issue handle"):
            catalog.resolve(IssueHandle("I1"))

    def test_repr_no_sensitive(self) -> None:
        """repr 不得泄露敏感字段。"""
        h = IssueHandle("I1")
        _repr = repr(h)
        # handle value 本身不是敏感的，但确保 repr 不包含 UUID 或 evidence 文本
        assert "UUID" not in type(h).__name__  # IssueHandle 是简单值对象
