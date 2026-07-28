"""AnalysisDecision 领域实体测试。"""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from reqpilot.domain.analysis_decisions.entity import (
    AnalysisDecision,
    AnalysisDecisionIssueLink,
)
from reqpilot.domain.enums import RiskLevel


class TestAnalysisDecisionConstruction:
    def test_minimal_valid(self) -> None:
        ad = AnalysisDecision(
            project_id=uuid4(),
            review_run_id=uuid4(),
            origin_key="ad:test:001",
            summary="版本 A 与版本 B 存在冲突",
            rationale="第 3.2 节两者对认证方式的描述互斥。",
            risk_level=RiskLevel.HIGH,
        )
        assert ad.summary == "版本 A 与版本 B 存在冲突"
        assert ad.risk_level is RiskLevel.HIGH
        assert ad.recommendation is None
        assert isinstance(ad.id, UUID)

    def test_with_recommendation(self) -> None:
        ad = AnalysisDecision(
            project_id=uuid4(),
            review_run_id=uuid4(),
            origin_key="ad:test:002",
            summary="冲突",
            rationale="理由",
            risk_level=RiskLevel.MEDIUM,
            recommendation="建议采用版本 B 的表述",
        )
        assert ad.recommendation == "建议采用版本 B 的表述"

    def test_summary_blank_raises(self) -> None:
        with pytest.raises(ValueError, match="summary 不能为空白"):
            AnalysisDecision(
                project_id=uuid4(),
                review_run_id=uuid4(),
                origin_key="ad:test:003",
                summary="   ",
                rationale="理由",
                risk_level=RiskLevel.LOW,
            )

    def test_summary_too_long_raises(self) -> None:
        with pytest.raises(ValueError, match="summary 最大 500"):
            AnalysisDecision(
                project_id=uuid4(),
                review_run_id=uuid4(),
                origin_key="ad:test:004",
                summary="a" * 501,
                rationale="理由",
                risk_level=RiskLevel.LOW,
            )

    def test_rationale_blank_raises(self) -> None:
        with pytest.raises(ValueError, match="rationale 不能为空白"):
            AnalysisDecision(
                project_id=uuid4(),
                review_run_id=uuid4(),
                origin_key="ad:test:005",
                summary="摘要",
                rationale="   ",
                risk_level=RiskLevel.LOW,
            )

    def test_rationale_too_long_raises(self) -> None:
        with pytest.raises(ValueError, match="rationale 最大 4000"):
            AnalysisDecision(
                project_id=uuid4(),
                review_run_id=uuid4(),
                origin_key="ad:test:006",
                summary="摘要",
                rationale="a" * 4001,
                risk_level=RiskLevel.LOW,
            )

    def test_recommendation_blank_raises(self) -> None:
        with pytest.raises(ValueError, match="如提供则不能为空白"):
            AnalysisDecision(
                project_id=uuid4(),
                review_run_id=uuid4(),
                origin_key="ad:test:007",
                summary="摘要",
                rationale="理由",
                risk_level=RiskLevel.LOW,
                recommendation="   ",
            )

    def test_recommendation_too_long_raises(self) -> None:
        with pytest.raises(ValueError, match="recommendation 最大 2000"):
            AnalysisDecision(
                project_id=uuid4(),
                review_run_id=uuid4(),
                origin_key="ad:test:008",
                summary="摘要",
                rationale="理由",
                risk_level=RiskLevel.LOW,
                recommendation="a" * 2001,
            )

    def test_origin_key_blank_raises(self) -> None:
        with pytest.raises(ValueError, match="origin_key 不能为空"):
            AnalysisDecision(
                project_id=uuid4(),
                review_run_id=uuid4(),
                origin_key="   ",
                summary="摘要",
                rationale="理由",
                risk_level=RiskLevel.LOW,
            )

    def test_risk_level_invalid_raises(self) -> None:
        with pytest.raises(ValueError, match="risk_level 必须为 RiskLevel"):
            AnalysisDecision(
                project_id=uuid4(),
                review_run_id=uuid4(),
                origin_key="ad:test:009",
                summary="摘要",
                rationale="理由",
                risk_level="not_enum",  # type: ignore[arg-type]
            )

    def test_timezone_naive_created_at_raises(self) -> None:
        with pytest.raises(ValueError, match="timezone-aware"):
            AnalysisDecision(
                project_id=uuid4(),
                review_run_id=uuid4(),
                origin_key="ad:test:010",
                summary="摘要",
                rationale="理由",
                risk_level=RiskLevel.LOW,
                created_at=datetime(2025, 1, 1),
            )

    def test_timezone_aware_created_at_ok(self) -> None:
        now = datetime.now(UTC)
        ad = AnalysisDecision(
            project_id=uuid4(),
            review_run_id=uuid4(),
            origin_key="ad:test:011",
            summary="摘要",
            rationale="理由",
            risk_level=RiskLevel.LOW,
            created_at=now,
        )
        assert ad.created_at == now


class TestAnalysisDecisionImmutable:
    def test_cannot_set_summary(self) -> None:
        ad = AnalysisDecision(
            project_id=uuid4(),
            review_run_id=uuid4(),
            origin_key="ad:imm:001",
            summary="摘要",
            rationale="理由",
            risk_level=RiskLevel.LOW,
        )
        with pytest.raises(FrozenInstanceError):
            ad.summary = "新摘要"  # type: ignore[misc]

    def test_cannot_set_risk_level(self) -> None:
        ad = AnalysisDecision(
            project_id=uuid4(),
            review_run_id=uuid4(),
            origin_key="ad:imm:002",
            summary="摘要",
            rationale="理由",
            risk_level=RiskLevel.LOW,
        )
        with pytest.raises(FrozenInstanceError):
            ad.risk_level = RiskLevel.HIGH  # type: ignore[misc]


class TestAnalysisDecisionVsReviewDecision:
    """AnalysisDecision 是 AI 分析结论，不是人工审核记录。"""

    def test_has_no_decision_field(self) -> None:
        ad = AnalysisDecision(
            project_id=uuid4(),
            review_run_id=uuid4(),
            origin_key="ad:vs:001",
            summary="摘要",
            rationale="理由",
            risk_level=RiskLevel.LOW,
        )
        # AnalysisDecision 不含 decision（approve/reject）字段
        assert not hasattr(ad, "decision")

    def test_has_no_submission_id(self) -> None:
        ad = AnalysisDecision(
            project_id=uuid4(),
            review_run_id=uuid4(),
            origin_key="ad:vs:002",
            summary="摘要",
            rationale="理由",
            risk_level=RiskLevel.LOW,
        )
        assert not hasattr(ad, "submission_id")


class TestAnalysisDecisionIssueLink:
    def test_valid(self) -> None:
        link = AnalysisDecisionIssueLink(
            project_id=uuid4(),
            analysis_decision_id=uuid4(),
            issue_id=uuid4(),
        )
        assert isinstance(link.project_id, UUID)

    def test_analysis_decision_id_not_uuid_raises(self) -> None:
        with pytest.raises(ValueError, match="analysis_decision_id 必须为 UUID"):
            AnalysisDecisionIssueLink(
                project_id=uuid4(),
                analysis_decision_id="x",  # type: ignore[arg-type]
                issue_id=uuid4(),
            )
