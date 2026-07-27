"""Pydantic output schema 测试。"""

from __future__ import annotations

import math

import pytest
from pydantic import ValidationError

from reqpilot.application.ai.schemas import (
    RequirementCandidateSchema,
    RequirementExtractionOutput,
    ReviewIssueAnalysisOutput,
    ReviewIssueItem,
)


class TestRequirementExtractionOutput:
    def test_minimal_valid(self) -> None:
        output = RequirementExtractionOutput(
            candidates=[
                RequirementCandidateSchema(
                    title="用户登录",
                    requirement_type="functional",
                )
            ]
        )
        assert len(output.candidates) == 1
        assert output.candidates[0].title == "用户登录"

    def test_empty_candidates_list(self) -> None:
        output = RequirementExtractionOutput(candidates=[])
        assert output.candidates == []

    def test_full_candidate(self) -> None:
        c = RequirementCandidateSchema(
            title="用户登录",
            requirement_type="functional",
            description="支持邮箱和手机号",
            user_role="普通用户",
            scenario="打开登录页",
            expected_behavior="输入凭据后登录",
            business_rules=["密码至少8位"],
            acceptance_criteria=["正确凭据可登录"],
            risk_level="high",
            confidence=0.95,
            citation_ids=["E1", "E2"],
        )
        assert c.confidence == 0.95
        assert len(c.citation_ids) == 2

    def test_extra_field_rejected(self) -> None:
        with pytest.raises(ValidationError):
            RequirementCandidateSchema(
                title="T",
                requirement_type="functional",
                project_id="xxx",  # type: ignore[call-arg]
            )

    def test_blank_title_rejected(self) -> None:
        with pytest.raises(ValidationError):
            RequirementCandidateSchema(title="   ", requirement_type="functional")

    def test_title_max_200(self) -> None:
        with pytest.raises(ValidationError):
            RequirementCandidateSchema(title="a" * 201, requirement_type="functional")

    def test_confidence_bool_rejected(self) -> None:
        with pytest.raises(ValidationError):
            RequirementCandidateSchema(
                title="T",
                requirement_type="functional",
                confidence=True,  # type: ignore[arg-type]
            )

    def test_confidence_nan_rejected(self) -> None:
        with pytest.raises(ValidationError):
            RequirementCandidateSchema(
                title="T", requirement_type="functional", confidence=math.nan
            )

    def test_confidence_inf_rejected(self) -> None:
        with pytest.raises(ValidationError):
            RequirementCandidateSchema(
                title="T", requirement_type="functional", confidence=float("inf")
            )

    def test_confidence_out_of_range(self) -> None:
        with pytest.raises(ValidationError):
            RequirementCandidateSchema(title="T", requirement_type="functional", confidence=1.5)
        with pytest.raises(ValidationError):
            RequirementCandidateSchema(title="T", requirement_type="functional", confidence=-0.1)

    def test_invalid_citation_format(self) -> None:
        with pytest.raises(ValidationError):
            RequirementCandidateSchema(
                title="T", requirement_type="functional", citation_ids=["E0"]
            )

    def test_duplicate_citation(self) -> None:
        with pytest.raises(ValidationError):
            RequirementCandidateSchema(
                title="T", requirement_type="functional", citation_ids=["E1", "E1"]
            )

    def test_duplicate_business_rules(self) -> None:
        with pytest.raises(ValidationError):
            RequirementCandidateSchema(
                title="T", requirement_type="functional", business_rules=["A", "A"]
            )

    def test_insufficient_evidence_true_needs_reason(self) -> None:
        with pytest.raises(ValidationError):
            RequirementCandidateSchema(
                title="T",
                requirement_type="functional",
                insufficient_evidence=True,
            )

    def test_insufficient_evidence_with_reason(self) -> None:
        c = RequirementCandidateSchema(
            title="T",
            requirement_type="functional",
            insufficient_evidence=True,
            insufficient_evidence_reason="原文模糊",
        )
        assert c.insufficient_evidence is True
        assert c.insufficient_evidence_reason == "原文模糊"

    def test_candidates_max_50(self) -> None:
        candidates = [
            RequirementCandidateSchema(title=f"T{i}", requirement_type="functional")
            for i in range(50)
        ]
        output = RequirementExtractionOutput(candidates=candidates)
        assert len(output.candidates) == 50

    def test_candidates_exceeds_50(self) -> None:
        with pytest.raises(ValidationError):
            RequirementExtractionOutput(
                candidates=[
                    RequirementCandidateSchema(title=f"T{i}", requirement_type="functional")
                    for i in range(51)
                ]
            )


class TestReviewIssueAnalysisOutput:
    def test_valid_issue(self) -> None:
        issue = ReviewIssueItem(
            issue_type="direct_conflict",
            description="两个需求冲突",
            severity="high",
            related_citation_ids=["E1", "E3"],
            suggestion="建议合并",
        )
        assert issue.severity == "high"

    def test_empty_issues(self) -> None:
        output = ReviewIssueAnalysisOutput(issues=[])
        assert output.issues == []

    def test_issues_max_50(self) -> None:
        issues = [
            ReviewIssueItem(issue_type="conflict", description=f"desc{i}", severity="medium")
            for i in range(50)
        ]
        output = ReviewIssueAnalysisOutput(issues=issues)
        assert len(output.issues) == 50
