"""AnalysisDecisionRepository Protocol。"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from reqpilot.domain.analysis_decisions.entity import (
    AnalysisDecision,
    AnalysisDecisionIssueLink,
)


class AnalysisDecisionRepository(Protocol):
    def create(self, decision: AnalysisDecision) -> AnalysisDecision: ...

    def get_by_origin_key(
        self, project_id: UUID, review_run_id: UUID, origin_key: str
    ) -> AnalysisDecision | None: ...

    def list_by_review_run(
        self, project_id: UUID, review_run_id: UUID
    ) -> list[AnalysisDecision]: ...

    def link_issues(self, links: Sequence[AnalysisDecisionIssueLink]) -> None: ...

    def list_issue_ids(self, project_id: UUID, analysis_decision_id: UUID) -> frozenset[UUID]: ...

    def list_by_issue_ids(
        self, project_id: UUID, issue_ids: frozenset[UUID]
    ) -> list[AnalysisDecision]:
        """列出与任一 Issue 关联的 AnalysisDecision（去重）。"""
        ...
