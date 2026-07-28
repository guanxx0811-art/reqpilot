"""AssessReviewRiskService——确定性风险评估，不调用 LLM。"""

from __future__ import annotations

from reqpilot.application.ai.issue_catalog import IssueCandidateCatalog
from reqpilot.domain.enums import IssueCategory, IssueSeverity, RiskLevel

_FORCE_HIGH_CATEGORIES = frozenset(
    {
        IssueCategory.PROMPT_INJECTION_RISK,
        IssueCategory.DATA_PRIVACY_CONFLICT,
        IssueCategory.PERMISSION_CONFLICT,
        IssueCategory.INSUFFICIENT_EVIDENCE,
    }
)


class AssessReviewRiskService:
    """确定性风险聚合——基于 IssueCandidateCatalog，不调用模型。"""

    def execute(self, issue_catalog: IssueCandidateCatalog) -> RiskLevel:
        if not issue_catalog.analysis_sufficient:
            return RiskLevel.HIGH

        if not issue_catalog.candidates:
            return RiskLevel.LOW

        has_critical = False
        has_high = False

        for c in issue_catalog.candidates:
            severity = c.severity_hint
            if severity is IssueSeverity.CRITICAL:
                has_critical = True
            elif severity is IssueSeverity.HIGH:
                has_high = True

            if c.category in _FORCE_HIGH_CATEGORIES:
                has_high = True

        if has_critical:
            return RiskLevel.CRITICAL
        if has_high:
            return RiskLevel.HIGH

        for c in issue_catalog.candidates:
            if c.severity_hint is IssueSeverity.MEDIUM:
                return RiskLevel.MEDIUM

        return RiskLevel.LOW
