"""ReviewDecisionRepository SQLAlchemy 实现。"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from reqpilot.domain.reviews.review_decision import (
    HumanReviewDecision,
    ReviewDecision,
)
from reqpilot.infrastructure.database.models.review_decision import (
    ReviewDecisionRecord,
)


class SqlAlchemyReviewDecisionRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, decision: ReviewDecision) -> ReviewDecision:
        record = _decision_to_record(decision)
        self._session.add(record)
        self._session.flush()
        return _record_to_decision(record)

    def get_by_id(self, project_id: UUID, decision_id: UUID) -> ReviewDecision | None:
        stmt = select(ReviewDecisionRecord).where(
            ReviewDecisionRecord.project_id == project_id,
            ReviewDecisionRecord.id == decision_id,
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _record_to_decision(record) if record else None

    def get_for_review_run(self, project_id: UUID, review_run_id: UUID) -> ReviewDecision | None:
        stmt = select(ReviewDecisionRecord).where(
            ReviewDecisionRecord.project_id == project_id,
            ReviewDecisionRecord.review_run_id == review_run_id,
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _record_to_decision(record) if record else None

    def get_by_submission(
        self,
        project_id: UUID,
        review_run_id: UUID,
        submission_id: UUID,
    ) -> ReviewDecision | None:
        stmt = select(ReviewDecisionRecord).where(
            ReviewDecisionRecord.project_id == project_id,
            ReviewDecisionRecord.review_run_id == review_run_id,
            ReviewDecisionRecord.submission_id == submission_id,
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _record_to_decision(record) if record else None


def _record_to_decision(record: ReviewDecisionRecord) -> ReviewDecision:
    return ReviewDecision(
        id=record.id,
        project_id=record.project_id,
        review_run_id=record.review_run_id,
        workflow_execution_id=record.workflow_execution_id,
        submission_id=record.submission_id,
        decision=HumanReviewDecision(record.decision),
        comment=record.comment,
        actor_id=record.actor_id,
        decided_at=record.decided_at,
        created_at=record.created_at,
    )


def _decision_to_record(decision: ReviewDecision) -> ReviewDecisionRecord:
    return ReviewDecisionRecord(
        id=decision.id,
        project_id=decision.project_id,
        review_run_id=decision.review_run_id,
        workflow_execution_id=decision.workflow_execution_id,
        submission_id=decision.submission_id,
        decision=decision.decision.value,
        comment=decision.comment,
        actor_id=decision.actor_id,
        decided_at=decision.decided_at,
    )
