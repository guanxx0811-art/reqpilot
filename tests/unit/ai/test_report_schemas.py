"""Report Structured Output Schema 测试。"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from reqpilot.application.ai.schemas import (
    ActionItemCandidateSchema,
    AnalysisDecisionCandidateSchema,
    ReviewReportOutput,
)


class TestAnalysisDecisionCandidateSchema:
    def test_minimal_valid_with_issue(self) -> None:
        d = AnalysisDecisionCandidateSchema(
            summary="版本冲突结论",
            rationale="版本 A 与版本 B 存在直接冲突，建议采用版本 B。",
            issue_handles=["I1"],
        )
        assert d.summary == "版本冲突结论"
        assert d.issue_handles == ["I1"]

    def test_minimal_valid_with_citation(self) -> None:
        d = AnalysisDecisionCandidateSchema(
            summary="结论",
            rationale="理由描述。",
            citation_ids=["E1", "E2"],
        )
        assert d.citation_ids == ["E1", "E2"]

    def test_with_recommendation(self) -> None:
        d = AnalysisDecisionCandidateSchema(
            summary="结论",
            rationale="理由",
            issue_handles=["I1"],
            recommendation="建议采用方案 B。",
        )
        assert d.recommendation == "建议采用方案 B。"

    def test_no_ref_raises(self) -> None:
        with pytest.raises(ValidationError, match="至少一个 Issue 或 Evidence"):
            AnalysisDecisionCandidateSchema(
                summary="结论",
                rationale="理由",
            )

    def test_invalid_issue_handle_raises(self) -> None:
        with pytest.raises(ValidationError, match="非法 issue handle"):
            AnalysisDecisionCandidateSchema(
                summary="结论",
                rationale="理由",
                issue_handles=["X1"],
            )

    def test_invalid_citation_handle_raises(self) -> None:
        with pytest.raises(ValidationError, match="非法 citation handle"):
            AnalysisDecisionCandidateSchema(
                summary="结论",
                rationale="理由",
                citation_ids=["X1"],
            )

    def test_issue_handle_not_e_handle(self) -> None:
        """I1 不应被接受为 citation handle。"""
        with pytest.raises(ValidationError, match="非法 citation handle"):
            AnalysisDecisionCandidateSchema(
                summary="结论",
                rationale="理由",
                citation_ids=["I1"],
            )

    def test_blank_summary_raises(self) -> None:
        with pytest.raises(ValidationError):
            AnalysisDecisionCandidateSchema(
                summary="   ",
                rationale="理由",
                issue_handles=["I1"],
            )

    def test_blank_rationale_raises(self) -> None:
        with pytest.raises(ValidationError):
            AnalysisDecisionCandidateSchema(
                summary="摘要",
                rationale="   ",
                issue_handles=["I1"],
            )

    def test_blank_recommendation_raises(self) -> None:
        with pytest.raises(ValidationError):
            AnalysisDecisionCandidateSchema(
                summary="摘要",
                rationale="理由",
                issue_handles=["I1"],
                recommendation="   ",
            )

    def test_duplicate_issue_handles_raises(self) -> None:
        with pytest.raises(ValidationError, match="不允许重复"):
            AnalysisDecisionCandidateSchema(
                summary="摘要",
                rationale="理由",
                issue_handles=["I1", "I1"],
            )

    def test_extra_field_raises(self) -> None:
        with pytest.raises(ValidationError):
            AnalysisDecisionCandidateSchema(
                summary="摘要",
                rationale="理由",
                issue_handles=["I1"],
                project_id="x",  # type: ignore[call-arg]
            )


class TestActionItemCandidateSchema:
    def test_minimal_valid(self) -> None:
        ai = ActionItemCandidateSchema(
            description="更新认证模块文档以消除版本冲突。",
            source_issue_handles=["I1"],
        )
        assert ai.source_issue_handles == ["I1"]

    def test_multiple_issue_sources(self) -> None:
        ai = ActionItemCandidateSchema(
            description="综合修复多个问题。",
            source_issue_handles=["I1", "I2"],
        )
        assert len(ai.source_issue_handles) == 2

    def test_no_issue_raises(self) -> None:
        with pytest.raises(ValidationError, match="至少一个 Issue"):
            ActionItemCandidateSchema(
                description="没有关联 Issue 的 ActionItem。",
            )

    def test_invalid_issue_handle_raises(self) -> None:
        with pytest.raises(ValidationError, match="非法 issue handle"):
            ActionItemCandidateSchema(
                description="desc",
                source_issue_handles=["R1"],  # R handle 不是 I handle
            )

    def test_blank_description_raises(self) -> None:
        with pytest.raises(ValidationError):
            ActionItemCandidateSchema(
                description="   ",
                source_issue_handles=["I1"],
            )

    def test_duplicate_issue_handles_raises(self) -> None:
        with pytest.raises(ValidationError, match="不允许重复"):
            ActionItemCandidateSchema(
                description="desc",
                source_issue_handles=["I1", "I1"],
            )

    def test_extra_field_raises(self) -> None:
        with pytest.raises(ValidationError):
            ActionItemCandidateSchema(
                description="desc",
                source_issue_handles=["I1"],
                status="open",  # type: ignore[call-arg]
            )


class TestReviewReportOutput:
    def test_minimal_valid(self) -> None:
        rpt = ReviewReportOutput(
            decision=AnalysisDecisionCandidateSchema(
                summary="分析结论",
                rationale="分析理由",
                issue_handles=["I1"],
            ),
        )
        assert rpt.decision.summary == "分析结论"
        assert rpt.action_items == []

    def test_with_action_items(self) -> None:
        rpt = ReviewReportOutput(
            decision=AnalysisDecisionCandidateSchema(
                summary="结论",
                rationale="理由",
                issue_handles=["I1"],
            ),
            action_items=[
                ActionItemCandidateSchema(
                    description="修复第一个问题。",
                    source_issue_handles=["I1"],
                ),
                ActionItemCandidateSchema(
                    description="修复第二个问题。",
                    source_issue_handles=["I2"],
                ),
            ],
        )
        assert len(rpt.action_items) == 2

    def test_duplicate_action_items_raises(self) -> None:
        with pytest.raises(ValidationError, match="重复 ActionItem"):
            ReviewReportOutput(
                decision=AnalysisDecisionCandidateSchema(
                    summary="结论",
                    rationale="理由",
                    issue_handles=["I1"],
                ),
                action_items=[
                    ActionItemCandidateSchema(
                        description="相同描述。",
                        source_issue_handles=["I1"],
                    ),
                    ActionItemCandidateSchema(
                        description="相同描述。",
                        source_issue_handles=["I1"],
                    ),
                ],
            )

    def test_extra_field_raises(self) -> None:
        with pytest.raises(ValidationError):
            ReviewReportOutput(
                decision=AnalysisDecisionCandidateSchema(
                    summary="结论",
                    rationale="理由",
                    issue_handles=["I1"],
                ),
                project_id="x",  # type: ignore[call-arg]
            )

    def test_decision_unknown_issue_handle(self) -> None:
        """Report 不允许引入 IssueAnalysisOutput 中不存在的 Issue handle。

        这个约束在 schema 层面通过 handle 格式校验部分保障；
        完整的 cross-catalog 验证由后续 ReportCatalog 实现。
        """
        # schema 层面：I999 格式合法，但需要在 catalog 层面验证存在性
        d = AnalysisDecisionCandidateSchema(
            summary="结论",
            rationale="理由",
            issue_handles=["I999"],
        )
        assert d.issue_handles == ["I999"]
        # 此处仅验证 schema 不拒绝合法格式的 I handle；
        # cross-catalog 验证由 application service 层负责
