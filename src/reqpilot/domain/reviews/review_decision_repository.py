"""ReviewDecisionRepository Protocol — immutable decision persistence."""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from reqpilot.domain.reviews.review_decision import ReviewDecision


class ReviewDecisionRepository(Protocol):
    """ReviewDecision 持久化端口。所有读取强制 project_id 过滤。"""

    def create(self, decision: ReviewDecision) -> ReviewDecision: ...

    def get_by_id(self, project_id: UUID, decision_id: UUID) -> ReviewDecision | None: ...

    def get_for_review_run(
        self, project_id: UUID, review_run_id: UUID
    ) -> ReviewDecision | None: ...

    def get_by_submission(
        self, project_id: UUID, review_run_id: UUID, submission_id: UUID
    ) -> ReviewDecision | None: ...
