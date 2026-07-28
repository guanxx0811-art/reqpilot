"""AnalysisDecision 领域实体——AI/规则形成的正式分析结论。

区别于 ReviewDecision（人工 approve/reject 操作记录）。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

from reqpilot.domain.enums import RiskLevel
from reqpilot.domain.issues.entity import _assert_timezone_aware

_ORIGIN_KEY_PATTERN = re.compile(r"^[a-zA-Z0-9_:][a-zA-Z0-9_\-:]{0,127}$")
_ORIGIN_KEY_MAX_LEN = 128
_SUMMARY_MAX_LEN = 500
_RATIONALE_MAX_LEN = 4000
_RECOMMENDATION_MAX_LEN = 2000


def _validate_origin_key(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("origin_key 不能为空")
    key = value.strip()
    if len(key) > _ORIGIN_KEY_MAX_LEN:
        raise ValueError(f"origin_key 最大 {_ORIGIN_KEY_MAX_LEN} chars，实际: {len(key)}")
    if not _ORIGIN_KEY_PATTERN.fullmatch(key):
        raise ValueError(f"origin_key 只允许 ASCII 字母、数字、下划线、连字符和冒号，实际: {key!r}")
    return key


@dataclass(frozen=True, slots=True)
class AnalysisDecision:
    """AI/规则分析形成的正式分析结论。

    完全不可变。区别于 ReviewDecision（人工操作记录）。
    confidence 本批不加入，避免未定义评分语义。
    """

    project_id: UUID
    review_run_id: UUID
    origin_key: str
    summary: str
    rationale: str
    risk_level: RiskLevel
    id: UUID = field(default_factory=uuid4)
    recommendation: str | None = None
    created_at: datetime | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.project_id, UUID):
            raise ValueError("project_id 必须为 UUID")
        if not isinstance(self.review_run_id, UUID):
            raise ValueError("review_run_id 必须为 UUID")
        if not isinstance(self.id, UUID):
            raise ValueError("id 必须为 UUID")
        if not isinstance(self.risk_level, RiskLevel):
            raise ValueError(f"risk_level 必须为 RiskLevel，实际: {type(self.risk_level).__name__}")

        # summary
        if not isinstance(self.summary, str) or not self.summary.strip():
            raise ValueError("summary 不能为空白")
        summary = self.summary.strip()
        if len(summary) > _SUMMARY_MAX_LEN:
            raise ValueError(f"summary 最大 {_SUMMARY_MAX_LEN} chars，实际: {len(summary)}")
        object.__setattr__(self, "summary", summary)

        # rationale
        if not isinstance(self.rationale, str) or not self.rationale.strip():
            raise ValueError("rationale 不能为空白")
        rationale = self.rationale.strip()
        if len(rationale) > _RATIONALE_MAX_LEN:
            raise ValueError(f"rationale 最大 {_RATIONALE_MAX_LEN} chars，实际: {len(rationale)}")
        object.__setattr__(self, "rationale", rationale)

        # recommendation
        if self.recommendation is not None:
            if not isinstance(self.recommendation, str):
                raise ValueError("recommendation 必须为 str 或 None")
            rec = self.recommendation.strip()
            if not rec:
                raise ValueError("recommendation 如提供则不能为空白")
            if len(rec) > _RECOMMENDATION_MAX_LEN:
                raise ValueError(
                    f"recommendation 最大 {_RECOMMENDATION_MAX_LEN} chars，实际: {len(rec)}"
                )
            object.__setattr__(self, "recommendation", rec)

        # origin_key
        object.__setattr__(self, "origin_key", _validate_origin_key(self.origin_key))

        # timezone
        _assert_timezone_aware(self.created_at, "created_at")


@dataclass(frozen=True, slots=True)
class AnalysisDecisionIssueLink:
    """AnalysisDecision 与 Issue 的 N:M 关联。"""

    project_id: UUID
    analysis_decision_id: UUID
    issue_id: UUID

    def __post_init__(self) -> None:
        if not isinstance(self.project_id, UUID):
            raise ValueError("project_id 必须为 UUID")
        if not isinstance(self.analysis_decision_id, UUID):
            raise ValueError("analysis_decision_id 必须为 UUID")
        if not isinstance(self.issue_id, UUID):
            raise ValueError("issue_id 必须为 UUID")
