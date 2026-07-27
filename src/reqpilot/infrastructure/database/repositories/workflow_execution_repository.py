"""WorkflowExecutionRepository SQLAlchemy implementation.

Basic create/query/select operations only.
State transition primitives deferred to later batches.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from reqpilot.domain.errors import ValidationError
from reqpilot.domain.reviews.entity import _assert_timezone_aware
from reqpilot.domain.reviews.workflow_execution import (
    ReviewWorkflowExecution,
    WorkflowExecutionStatus,
)
from reqpilot.infrastructure.database.models.workflow_execution import (
    ReviewWorkflowExecutionRecord,
)

_MAX_LIST_LIMIT = 100


def _validate_limit(limit: int) -> int:
    if isinstance(limit, bool):
        raise ValidationError("limit must be int")
    if not isinstance(limit, int):
        raise ValidationError("limit must be int")
    if limit < 1:
        raise ValidationError(f"limit must be >= 1, got {limit}")
    if limit > _MAX_LIST_LIMIT:
        raise ValidationError(f"limit max {_MAX_LIST_LIMIT}, got {limit}")
    return limit


class SqlAlchemyWorkflowExecutionRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    # -- create --

    def enqueue(self, execution: ReviewWorkflowExecution) -> ReviewWorkflowExecution:
        if execution.status is not WorkflowExecutionStatus.QUEUED:
            raise ValueError(f"enqueue requires QUEUED status, got: {execution.status.value}")
        record = _execution_to_record(execution)
        self._session.add(record)
        self._session.flush()
        return _record_to_execution(record)

    # -- query by id --

    def get_by_id(self, project_id: UUID, execution_id: UUID) -> ReviewWorkflowExecution | None:
        stmt = select(ReviewWorkflowExecutionRecord).where(
            ReviewWorkflowExecutionRecord.project_id == project_id,
            ReviewWorkflowExecutionRecord.id == execution_id,
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _record_to_execution(record) if record else None

    def get_by_request_id(
        self, project_id: UUID, request_id: UUID
    ) -> ReviewWorkflowExecution | None:
        stmt = select(ReviewWorkflowExecutionRecord).where(
            ReviewWorkflowExecutionRecord.project_id == project_id,
            ReviewWorkflowExecutionRecord.request_id == request_id,
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _record_to_execution(record) if record else None

    def get_active_for_review_run(
        self, project_id: UUID, review_run_id: UUID
    ) -> ReviewWorkflowExecution | None:
        stmt = select(ReviewWorkflowExecutionRecord).where(
            ReviewWorkflowExecutionRecord.project_id == project_id,
            ReviewWorkflowExecutionRecord.review_run_id == review_run_id,
            ReviewWorkflowExecutionRecord.status.in_(
                [
                    WorkflowExecutionStatus.QUEUED.value,
                    WorkflowExecutionStatus.RUNNING.value,
                    WorkflowExecutionStatus.AWAITING_HUMAN.value,
                ]
            ),
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _record_to_execution(record) if record else None

    # -- scheduling selects --

    def select_next_queued_for_update(self) -> ReviewWorkflowExecution | None:
        stmt = (
            select(ReviewWorkflowExecutionRecord)
            .where(
                ReviewWorkflowExecutionRecord.status == WorkflowExecutionStatus.QUEUED.value,
                ReviewWorkflowExecutionRecord.available_at <= func.now(),
            )
            .order_by(
                ReviewWorkflowExecutionRecord.requested_at.asc(),
                ReviewWorkflowExecutionRecord.id.asc(),
            )
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _record_to_execution(record) if record else None

    def select_stale_running_for_update(
        self,
        project_id: UUID,
        execution_id: UUID,
        stale_before: datetime,
    ) -> ReviewWorkflowExecution | None:
        stmt = (
            select(ReviewWorkflowExecutionRecord)
            .where(
                ReviewWorkflowExecutionRecord.project_id == project_id,
                ReviewWorkflowExecutionRecord.id == execution_id,
                ReviewWorkflowExecutionRecord.status == WorkflowExecutionStatus.RUNNING.value,
                ReviewWorkflowExecutionRecord.processing_started_at < stale_before,
            )
            .with_for_update()
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _record_to_execution(record) if record else None

    def list_stale_running(
        self,
        stale_before: datetime,
        limit: int,
    ) -> list[ReviewWorkflowExecution]:
        limit = _validate_limit(limit)
        stmt = (
            select(ReviewWorkflowExecutionRecord)
            .where(
                ReviewWorkflowExecutionRecord.status == WorkflowExecutionStatus.RUNNING.value,
                ReviewWorkflowExecutionRecord.processing_started_at < stale_before,
            )
            .order_by(
                ReviewWorkflowExecutionRecord.processing_started_at.asc(),
                ReviewWorkflowExecutionRecord.id.asc(),
            )
            .limit(limit)
        )
        records = self._session.execute(stmt).scalars().all()
        return [_record_to_execution(r) for r in records]

    # -- human review finalization --

    def select_awaiting_human_for_update(
        self,
        project_id: UUID,
        execution_id: UUID,
    ) -> ReviewWorkflowExecution | None:
        stmt = (
            select(ReviewWorkflowExecutionRecord)
            .where(
                ReviewWorkflowExecutionRecord.project_id == project_id,
                ReviewWorkflowExecutionRecord.id == execution_id,
                ReviewWorkflowExecutionRecord.status
                == WorkflowExecutionStatus.AWAITING_HUMAN.value,
            )
            .with_for_update()
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _record_to_execution(record) if record else None

    def complete_awaiting_human(
        self,
        project_id: UUID,
        execution_id: UUID,
        decision_id: UUID,
        completed_at: datetime,
    ) -> ReviewWorkflowExecution:
        _assert_timezone_aware(completed_at, "completed_at")
        stmt = (
            select(ReviewWorkflowExecutionRecord)
            .where(
                ReviewWorkflowExecutionRecord.project_id == project_id,
                ReviewWorkflowExecutionRecord.id == execution_id,
                ReviewWorkflowExecutionRecord.status
                == WorkflowExecutionStatus.AWAITING_HUMAN.value,
            )
            .with_for_update()
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        if record is None:
            raise ValueError(f"Execution {execution_id} not found or not AWAITING_HUMAN")
        record.status = WorkflowExecutionStatus.COMPLETED.value
        record.completed_at = completed_at
        record.checkpoint_generation = ReviewWorkflowExecutionRecord.checkpoint_generation + 1
        record.checkpoint_synchronized = False
        record.checkpoint_synced_at = None
        record.checkpoint_sync_error_code = None
        record.checkpoint_sync_token = None
        record.checkpoint_sync_started_at = None
        record.checkpoint_sync_worker_id = None
        record.updated_at = completed_at
        self._session.flush()
        return _record_to_execution(record)

    def list_checkpoint_sync_pending(
        self,
        limit: int,
    ) -> list[ReviewWorkflowExecution]:
        limit = _validate_limit(limit)
        stmt = (
            select(ReviewWorkflowExecutionRecord)
            .where(
                ReviewWorkflowExecutionRecord.status.in_(
                    [
                        WorkflowExecutionStatus.AWAITING_HUMAN.value,
                        WorkflowExecutionStatus.COMPLETED.value,
                    ]
                ),
                ReviewWorkflowExecutionRecord.checkpoint_synchronized == False,  # noqa: E712
            )
            .order_by(
                ReviewWorkflowExecutionRecord.updated_at.asc(),
                ReviewWorkflowExecutionRecord.id.asc(),
            )
            .limit(limit)
        )
        records = self._session.execute(stmt).scalars().all()
        return [_record_to_execution(r) for r in records]


# -- ORM to Entity mapping --


def _record_to_execution(
    record: ReviewWorkflowExecutionRecord,
) -> ReviewWorkflowExecution:
    return ReviewWorkflowExecution(
        id=record.id,
        project_id=record.project_id,
        review_run_id=record.review_run_id,
        request_id=record.request_id,
        attempt_number=record.attempt_number,
        status=WorkflowExecutionStatus(record.status),
        processing_token=record.processing_token,
        processing_started_at=record.processing_started_at,
        worker_id=record.worker_id,
        requested_at=record.requested_at,
        available_at=record.available_at,
        started_at=record.started_at,
        awaiting_human_at=record.awaiting_human_at,
        completed_at=record.completed_at,
        last_error_code=record.last_error_code,
        last_error_message=record.last_error_message,
        checkpoint_generation=record.checkpoint_generation,
        checkpoint_synchronized=record.checkpoint_synchronized,
        checkpoint_synced_at=record.checkpoint_synced_at,
        checkpoint_sync_error_code=record.checkpoint_sync_error_code,
        checkpoint_sync_token=record.checkpoint_sync_token,
        checkpoint_sync_started_at=record.checkpoint_sync_started_at,
        checkpoint_sync_worker_id=record.checkpoint_sync_worker_id,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def _execution_to_record(
    execution: ReviewWorkflowExecution,
) -> ReviewWorkflowExecutionRecord:
    return ReviewWorkflowExecutionRecord(
        id=execution.id,
        project_id=execution.project_id,
        review_run_id=execution.review_run_id,
        request_id=execution.request_id,
        attempt_number=execution.attempt_number,
        status=execution.status.value,
        processing_token=execution.processing_token,
        processing_started_at=execution.processing_started_at,
        worker_id=execution.worker_id,
        requested_at=execution.requested_at,
        available_at=execution.available_at,
        started_at=execution.started_at,
        awaiting_human_at=execution.awaiting_human_at,
        completed_at=execution.completed_at,
        last_error_code=execution.last_error_code,
        last_error_message=execution.last_error_message,
        checkpoint_generation=execution.checkpoint_generation,
        checkpoint_synchronized=execution.checkpoint_synchronized,
        checkpoint_synced_at=execution.checkpoint_synced_at,
        checkpoint_sync_error_code=execution.checkpoint_sync_error_code,
        checkpoint_sync_token=execution.checkpoint_sync_token,
        checkpoint_sync_started_at=execution.checkpoint_sync_started_at,
        checkpoint_sync_worker_id=execution.checkpoint_sync_worker_id,
        created_at=execution.created_at,
        updated_at=execution.updated_at,
    )
