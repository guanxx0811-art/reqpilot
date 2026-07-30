"""WorkOrderReviewSubmissionRepository SQLAlchemy 实现。"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from reqpilot.domain.errors import ConflictError
from reqpilot.domain.work_orders.review_submission import (
    SubmissionType,
    WorkOrderReviewSubmission,
)
from reqpilot.infrastructure.database.models.work_order_review_submission import (
    WorkOrderReviewSubmissionRecord,
)


class SqlAlchemyWorkOrderReviewSubmissionRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, submission: WorkOrderReviewSubmission) -> WorkOrderReviewSubmission:
        record = _to_record(submission)
        self._session.add(record)
        try:
            self._session.flush()
        except Exception as e:
            if _is_unique_violation(e):
                raise ConflictError(f"submission_id {submission.submission_id} 冲突") from e
            raise
        return _to_entity(record)

    def get_by_submission_id(
        self,
        project_id: UUID,
        work_order_id: UUID,
        review_run_id: UUID,
        submission_id: UUID,
    ) -> WorkOrderReviewSubmission | None:
        return self._get_existing_by_keys(project_id, work_order_id, review_run_id, submission_id)

    def _get_existing(
        self, submission: WorkOrderReviewSubmission
    ) -> WorkOrderReviewSubmission | None:
        return self._get_existing_by_keys(
            submission.project_id,
            submission.work_order_id,
            submission.review_run_id,
            submission.submission_id,
        )

    def _get_existing_by_keys(
        self,
        project_id: UUID,
        work_order_id: UUID,
        review_run_id: UUID,
        submission_id: UUID,
    ) -> WorkOrderReviewSubmission | None:
        stmt = select(WorkOrderReviewSubmissionRecord).where(
            WorkOrderReviewSubmissionRecord.project_id == project_id,
            WorkOrderReviewSubmissionRecord.work_order_id == work_order_id,
            WorkOrderReviewSubmissionRecord.review_run_id == review_run_id,
            WorkOrderReviewSubmissionRecord.submission_id == submission_id,
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _to_entity(record) if record else None


def _to_record(s: WorkOrderReviewSubmission) -> WorkOrderReviewSubmissionRecord:
    return WorkOrderReviewSubmissionRecord(
        id=s.id,
        project_id=s.project_id,
        work_order_id=s.work_order_id,
        review_run_id=s.review_run_id,
        submission_id=s.submission_id,
        submission_type=s.submission_type.value,
        payload_fingerprint=s.payload_fingerprint,
        decisions_count=s.decisions_count,
        actor_id=s.actor_id,
    )


def _to_entity(r: WorkOrderReviewSubmissionRecord) -> WorkOrderReviewSubmission:
    return WorkOrderReviewSubmission(
        id=r.id,
        project_id=r.project_id,
        work_order_id=r.work_order_id,
        review_run_id=r.review_run_id,
        submission_id=r.submission_id,
        submission_type=SubmissionType(r.submission_type),
        payload_fingerprint=r.payload_fingerprint,
        decisions_count=r.decisions_count,
        actor_id=r.actor_id,
        created_at=r.created_at,
        completed_at=r.completed_at,
    )


def _is_unique_violation(exc: Exception) -> bool:
    msg = str(exc).lower()
    return "unique" in msg and ("violat" in msg or "duplicate" in msg)
