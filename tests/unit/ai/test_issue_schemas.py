"""Issue Structured Output Schema 测试。"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from reqpilot.application.ai.schemas import (
    IssueAnalysisOutput,
    IssueCandidateSchema,
)
from reqpilot.domain.enums import IssueCategory, IssueSeverity


class TestIssueCandidateSchema:
    def test_minimal_valid_with_citation(self) -> None:
        c = IssueCandidateSchema(
            category=IssueCategory.DIRECT_CONFLICT,
            severity_hint=IssueSeverity.HIGH,
            title="直接冲突",
            description="版本 A 与版本 B 存在冲突。",
            citation_ids=["E1"],
        )
        assert c.category is IssueCategory.DIRECT_CONFLICT
        assert c.severity_hint is IssueSeverity.HIGH
        assert c.citation_ids == ["E1"]
        assert c.requirement_handles == []

    def test_minimal_valid_with_requirement(self) -> None:
        c = IssueCandidateSchema(
            category=IssueCategory.AMBIGUITY,
            severity_hint=IssueSeverity.MEDIUM,
            title="模糊描述",
            description="第 3.2 节描述不明确。",
            requirement_handles=["R1"],
        )
        assert c.requirement_handles == ["R1"]
        assert c.citation_ids == []

    def test_both_refs_valid(self) -> None:
        c = IssueCandidateSchema(
            category=IssueCategory.VERSION_CONFLICT,
            severity_hint=IssueSeverity.HIGH,
            title="版本冲突",
            description="v1 与 v2 存在冲突。",
            requirement_handles=["R1", "R2"],
            citation_ids=["E1", "E3"],
        )
        assert len(c.requirement_handles) == 2
        assert len(c.citation_ids) == 2

    def test_no_ref_raises(self) -> None:
        with pytest.raises(ValidationError, match="至少关联一个"):
            IssueCandidateSchema(
                category=IssueCategory.AMBIGUITY,
                severity_hint=IssueSeverity.MEDIUM,
                title="模糊",
                description="描述",
            )

    def test_invalid_category_raises(self) -> None:
        with pytest.raises(ValidationError):
            IssueCandidateSchema(
                category="invalid",  # type: ignore[arg-type]
                severity_hint=IssueSeverity.MEDIUM,
                title="title",
                description="desc",
                citation_ids=["E1"],
            )

    def test_invalid_citation_handle_raises(self) -> None:
        with pytest.raises(ValidationError, match="非法 citation handle"):
            IssueCandidateSchema(
                category=IssueCategory.AMBIGUITY,
                severity_hint=IssueSeverity.MEDIUM,
                title="title",
                description="desc",
                citation_ids=["X1"],
            )

    def test_duplicate_citation_ids_raises(self) -> None:
        with pytest.raises(ValidationError, match="不允许重复"):
            IssueCandidateSchema(
                category=IssueCategory.AMBIGUITY,
                severity_hint=IssueSeverity.MEDIUM,
                title="title",
                description="desc",
                citation_ids=["E1", "E1"],
            )

    def test_invalid_requirement_handle_raises(self) -> None:
        with pytest.raises(ValidationError, match="非法 requirement handle"):
            IssueCandidateSchema(
                category=IssueCategory.AMBIGUITY,
                severity_hint=IssueSeverity.MEDIUM,
                title="title",
                description="desc",
                requirement_handles=["X1"],
            )

    def test_duplicate_requirement_handles_raises(self) -> None:
        with pytest.raises(ValidationError, match="不允许重复"):
            IssueCandidateSchema(
                category=IssueCategory.AMBIGUITY,
                severity_hint=IssueSeverity.MEDIUM,
                title="title",
                description="desc",
                requirement_handles=["R1", "R1"],
            )

    def test_uuid_not_accepted_as_handle(self) -> None:
        with pytest.raises(ValidationError):
            IssueCandidateSchema(
                category=IssueCategory.AMBIGUITY,
                severity_hint=IssueSeverity.MEDIUM,
                title="title",
                description="desc",
                citation_ids=["550e8400-e29b-41d4-a716-446655440000"],
            )

    def test_blank_title_raises(self) -> None:
        with pytest.raises(ValidationError):
            IssueCandidateSchema(
                category=IssueCategory.AMBIGUITY,
                severity_hint=IssueSeverity.MEDIUM,
                title="   ",
                description="desc",
                citation_ids=["E1"],
            )

    def test_blank_description_raises(self) -> None:
        with pytest.raises(ValidationError):
            IssueCandidateSchema(
                category=IssueCategory.AMBIGUITY,
                severity_hint=IssueSeverity.MEDIUM,
                title="title",
                description="   ",
                citation_ids=["E1"],
            )

    def test_extra_field_raises(self) -> None:
        with pytest.raises(ValidationError):
            IssueCandidateSchema(
                category=IssueCategory.AMBIGUITY,
                severity_hint=IssueSeverity.MEDIUM,
                title="title",
                description="desc",
                citation_ids=["E1"],
                project_id="x",  # type: ignore[call-arg]
            )

    def test_prompt_injection_must_have_evidence(self) -> None:
        """Prompt Injection Risk 仍必须引用触发风险的 Evidence。"""
        c = IssueCandidateSchema(
            category=IssueCategory.PROMPT_INJECTION_RISK,
            severity_hint=IssueSeverity.CRITICAL,
            title="检测到 Prompt Injection 风险",
            description="文档第 5 节包含可能修改系统行为的指令。",
            citation_ids=["E5"],
        )
        assert c.citation_ids == ["E5"]


class TestIssueAnalysisOutput:
    def test_sufficient_with_issues(self) -> None:
        out = IssueAnalysisOutput(
            issues=[
                IssueCandidateSchema(
                    category=IssueCategory.DIRECT_CONFLICT,
                    severity_hint=IssueSeverity.HIGH,
                    title="冲突",
                    description="描述冲突。",
                    citation_ids=["E1"],
                )
            ],
            analysis_sufficient=True,
        )
        assert out.analysis_sufficient is True
        assert len(out.issues) == 1
        assert out.reason is None

    def test_sufficient_empty_issues_ok(self) -> None:
        """analysis_sufficient=true 时 issues 允许为空（无 Issue）。"""
        out = IssueAnalysisOutput(
            issues=[],
            analysis_sufficient=True,
        )
        assert out.issues == []
        assert out.reason is None

    def test_sufficient_with_reason_raises(self) -> None:
        with pytest.raises(ValidationError, match="reason 必须为空"):
            IssueAnalysisOutput(
                issues=[],
                analysis_sufficient=True,
                reason="不应该有 reason",
            )

    def test_insufficient_with_reason(self) -> None:
        out = IssueAnalysisOutput(
            issues=[],
            analysis_sufficient=False,
            reason="无法完成分析：证据不足。",
        )
        assert out.analysis_sufficient is False
        assert out.reason == "无法完成分析：证据不足。"

    def test_insufficient_with_issues_raises(self) -> None:
        with pytest.raises(ValidationError, match="issues 必须为空"):
            IssueAnalysisOutput(
                issues=[
                    IssueCandidateSchema(
                        category=IssueCategory.AMBIGUITY,
                        severity_hint=IssueSeverity.LOW,
                        title="title",
                        description="desc",
                        citation_ids=["E1"],
                    )
                ],
                analysis_sufficient=False,
                reason="不应有 issues",
            )

    def test_insufficient_without_reason_raises(self) -> None:
        with pytest.raises(ValidationError, match="reason 不能为空"):
            IssueAnalysisOutput(
                issues=[],
                analysis_sufficient=False,
            )

    def test_insufficient_blank_reason_raises(self) -> None:
        with pytest.raises(ValidationError):
            IssueAnalysisOutput(
                issues=[],
                analysis_sufficient=False,
                reason="   ",
            )

    def test_extra_field_raises(self) -> None:
        with pytest.raises(ValidationError):
            IssueAnalysisOutput(
                issues=[],
                analysis_sufficient=True,
                project_id="x",  # type: ignore[call-arg]
            )

    def test_strict_bool_true(self) -> None:
        out = IssueAnalysisOutput(issues=[], analysis_sufficient=True)
        assert out.analysis_sufficient is True

    def test_strict_bool_false(self) -> None:
        out = IssueAnalysisOutput(issues=[], analysis_sufficient=False, reason="no data")
        assert out.analysis_sufficient is False
