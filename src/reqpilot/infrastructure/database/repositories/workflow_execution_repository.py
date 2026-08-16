"""WorkflowExecutionRepository SQLAlchemy implementation — full ownership + sync primitives."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from reqpilot.domain.errors import (
    ConflictError,
    IllegalStateTransitionError,
    NotFoundError,
    StaleGenerationConflictError,
    StaleProcessingConflictError,
    ValidationError,
)
from reqpilot.domain.reviews.entity import _assert_timezone_aware, validate_error_code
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


def _get_for_update(
    session: Session, project_id: UUID, execution_id: UUID
) -> ReviewWorkflowExecutionRecord:
    stmt = (
        select(ReviewWorkflowExecutionRecord)
        .where(
            ReviewWorkflowExecutionRecord.project_id == project_id,
            ReviewWorkflowExecutionRecord.id == execution_id,
        )
        .with_for_update()
    )
    record = session.execute(stmt).scalar_one_or_none()
    if record is None:
        raise NotFoundError(f"WorkflowExecution {execution_id} not found")
    return record


def _assert_token(actual: UUID | None, expected: UUID, label: str) -> None:
    if actual != expected:
        raise StaleProcessingConflictError(f"{label} token mismatch")


# ──────────────────────────────────────────────────────────────
# Repository
# ──────────────────────────────────────────────────────────────


class SqlAlchemyWorkflowExecutionRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    # ── create ──

    def enqueue(self, execution: ReviewWorkflowExecution) -> ReviewWorkflowExecution:
        if execution.status is not WorkflowExecutionStatus.QUEUED:
            raise ValueError(f"enqueue requires QUEUED status, got: {execution.status.value}")
        record = _execution_to_record(execution)
        self._session.add(record)
        self._session.flush()
        return _record_to_execution(record)

    # ── query by id ──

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

    # ── scheduling selects ──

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
        self, project_id: UUID, execution_id: UUID, stale_before: datetime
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
        self, stale_before: datetime, limit: int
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

    def select_next_stale_running_for_update(
        self, stale_before: datetime
    ) -> ReviewWorkflowExecution | None:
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
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _record_to_execution(record) if record else None

    def select_awaiting_human_for_update(
        self, project_id: UUID, execution_id: UUID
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

    # ── execution ownership ──

    def claim_queued(
        self,
        project_id: UUID,
        execution_id: UUID,
        processing_token: UUID,
        worker_id: str,
        started_at: datetime,
    ) -> ReviewWorkflowExecution:
        _assert_timezone_aware(started_at, "started_at")
        if not worker_id or not worker_id.strip():
            raise ValidationError("worker_id must be non-blank")
        record = _get_for_update(self._session, project_id, execution_id)
        if record.status != WorkflowExecutionStatus.QUEUED.value:
            raise IllegalStateTransitionError(
                f"Expected QUEUED, got {record.status} for {execution_id}"
            )
        record.status = WorkflowExecutionStatus.RUNNING.value
        record.checkpoint_generation = ReviewWorkflowExecutionRecord.checkpoint_generation + 1
        record.processing_token = processing_token
        record.processing_started_at = started_at
        record.worker_id = worker_id.strip()
        record.started_at = started_at
        record.updated_at = datetime.now(UTC)
        self._session.flush()
        return _record_to_execution(record)

    def takeover_stale_running(
        self,
        project_id: UUID,
        execution_id: UUID,
        processing_token: UUID,
        worker_id: str,
        started_at: datetime,
        stale_before: datetime,
    ) -> ReviewWorkflowExecution:
        _assert_timezone_aware(started_at, "started_at")
        if not worker_id or not worker_id.strip():
            raise ValidationError("worker_id must be non-blank")
        existing = self.select_stale_running_for_update(project_id, execution_id, stale_before)
        if existing is None:
            record = _get_for_update(self._session, project_id, execution_id)
            if record.status != WorkflowExecutionStatus.RUNNING.value:
                raise IllegalStateTransitionError(
                    f"Expected RUNNING, got {record.status} for {execution_id}"
                )
            raise IllegalStateTransitionError(f"Execution {execution_id} is RUNNING but not stale")
        record = _get_for_update(self._session, project_id, execution_id)
        record.checkpoint_generation = ReviewWorkflowExecutionRecord.checkpoint_generation + 1
        record.processing_token = processing_token
        record.processing_started_at = started_at
        record.worker_id = worker_id.strip()
        record.started_at = started_at
        record.last_error_code = None
        record.last_error_message = None
        record.updated_at = datetime.now(UTC)
        self._session.flush()
        return _record_to_execution(record)

    def renew_running(
        self,
        project_id: UUID,
        execution_id: UUID,
        processing_token: UUID,
    ) -> ReviewWorkflowExecution:
        record = _get_for_update(self._session, project_id, execution_id)
        if record.status != WorkflowExecutionStatus.RUNNING.value:
            raise IllegalStateTransitionError(
                f"Expected RUNNING, got {record.status} for {execution_id}"
            )
        _assert_token(record.processing_token, processing_token, "renew_running")
        record.processing_started_at = datetime.now(UTC)
        record.updated_at = datetime.now(UTC)
        self._session.flush()
        return _record_to_execution(record)

    def mark_awaiting_human(
        self,
        project_id: UUID,
        execution_id: UUID,
        processing_token: UUID,
        awaiting_human_at: datetime,
    ) -> ReviewWorkflowExecution:
        _assert_timezone_aware(awaiting_human_at, "awaiting_human_at")
        record = _get_for_update(self._session, project_id, execution_id)
        if record.status != WorkflowExecutionStatus.RUNNING.value:
            raise IllegalStateTransitionError(
                f"Expected RUNNING, got {record.status} for {execution_id}"
            )
        _assert_token(record.processing_token, processing_token, "mark_awaiting_human")
        record.status = WorkflowExecutionStatus.AWAITING_HUMAN.value
        record.awaiting_human_at = awaiting_human_at
        record.processing_token = None
        record.processing_started_at = None
        record.worker_id = None
        record.updated_at = datetime.now(UTC)
        self._session.flush()
        return _record_to_execution(record)

    def fail_running(
        self,
        project_id: UUID,
        execution_id: UUID,
        processing_token: UUID,
        error_code: str,
        error_message: str,
    ) -> ReviewWorkflowExecution:
        validated = validate_error_code(error_code)
        if validated is None:
            raise ValidationError("error_code must not be blank")
        record = _get_for_update(self._session, project_id, execution_id)
        if record.status != WorkflowExecutionStatus.RUNNING.value:
            raise IllegalStateTransitionError(
                f"Expected RUNNING, got {record.status} for {execution_id}"
            )
        _assert_token(record.processing_token, processing_token, "fail_running")
        record.status = WorkflowExecutionStatus.FAILED.value
        record.last_error_code = validated
        record.last_error_message = error_message.strip()
        record.processing_token = None
        record.processing_started_at = None
        record.worker_id = None
        record.updated_at = datetime.now(UTC)
        self._session.flush()
        return _record_to_execution(record)

    def mark_cancelled(
        self,
        project_id: UUID,
        execution_id: UUID,
    ) -> ReviewWorkflowExecution:
        record = _get_for_update(self._session, project_id, execution_id)
        record.status = WorkflowExecutionStatus.FAILED.value
        record.last_error_code = "cancelled"
        record.last_error_message = "WorkOrder cancelled"
        record.processing_token = None
        record.processing_started_at = None
        record.worker_id = None
        self._session.flush()
        return _record_to_execution(record)

    def complete_running(
        self,
        project_id: UUID,
        execution_id: UUID,
        processing_token: UUID,
        completed_at: datetime,
    ) -> ReviewWorkflowExecution:
        _assert_timezone_aware(completed_at, "completed_at")
        record = _get_for_update(self._session, project_id, execution_id)
        if record.status != WorkflowExecutionStatus.RUNNING.value:
            raise IllegalStateTransitionError(
                f"Expected RUNNING, got {record.status} for {execution_id}"
            )
        _assert_token(record.processing_token, processing_token, "complete_running")
        record.status = WorkflowExecutionStatus.COMPLETED.value
        record.completed_at = completed_at
        record.processing_token = None
        record.processing_started_at = None
        record.worker_id = None
        record.updated_at = datetime.now(UTC)
        self._session.flush()
        return _record_to_execution(record)

    # ── adopt / reconciliation ──

    def adopt_queued_awaiting_human(
        self,
        project_id: UUID,
        execution_id: UUID,
        awaiting_human_at: datetime,
    ) -> ReviewWorkflowExecution:
        _assert_timezone_aware(awaiting_human_at, "awaiting_human_at")
        record = _get_for_update(self._session, project_id, execution_id)
        if record.status != WorkflowExecutionStatus.QUEUED.value:
            raise IllegalStateTransitionError(
                f"Expected QUEUED, got {record.status} for {execution_id}"
            )
        record.status = WorkflowExecutionStatus.AWAITING_HUMAN.value
        record.checkpoint_generation = ReviewWorkflowExecutionRecord.checkpoint_generation + 1
        record.awaiting_human_at = awaiting_human_at
        record.processing_token = None
        record.processing_started_at = None
        record.worker_id = None
        record.updated_at = datetime.now(UTC)
        self._session.flush()
        return _record_to_execution(record)

    def adopt_queued_completed(
        self,
        project_id: UUID,
        execution_id: UUID,
        completed_at: datetime,
    ) -> ReviewWorkflowExecution:
        _assert_timezone_aware(completed_at, "completed_at")
        record = _get_for_update(self._session, project_id, execution_id)
        if record.status != WorkflowExecutionStatus.QUEUED.value:
            raise IllegalStateTransitionError(
                f"Expected QUEUED, got {record.status} for {execution_id}"
            )
        record.status = WorkflowExecutionStatus.COMPLETED.value
        record.checkpoint_generation = ReviewWorkflowExecutionRecord.checkpoint_generation + 1
        record.completed_at = completed_at
        record.processing_token = None
        record.processing_started_at = None
        record.worker_id = None
        record.checkpoint_synchronized = False
        record.checkpoint_synced_at = None
        record.checkpoint_sync_error_code = None
        record.checkpoint_sync_token = None
        record.checkpoint_sync_started_at = None
        record.checkpoint_sync_worker_id = None
        record.updated_at = datetime.now(UTC)
        self._session.flush()
        return _record_to_execution(record)

    def recover_awaiting_human(
        self,
        project_id: UUID,
        execution_id: UUID,
    ) -> ReviewWorkflowExecution:
        record = _get_for_update(self._session, project_id, execution_id)
        if record.status != WorkflowExecutionStatus.AWAITING_HUMAN.value:
            raise IllegalStateTransitionError(
                f"Expected AWAITING_HUMAN, got {record.status} for {execution_id}"
            )
        record.checkpoint_generation = ReviewWorkflowExecutionRecord.checkpoint_generation + 1
        record.updated_at = datetime.now(UTC)
        self._session.flush()
        return _record_to_execution(record)

    def recover_stale_running_completed(
        self,
        project_id: UUID,
        execution_id: UUID,
        stale_before: datetime,
    ) -> ReviewWorkflowExecution:
        existing = self.select_stale_running_for_update(project_id, execution_id, stale_before)
        if existing is None:
            record = _get_for_update(self._session, project_id, execution_id)
            if record.status != WorkflowExecutionStatus.RUNNING.value:
                raise IllegalStateTransitionError(
                    f"Expected RUNNING, got {record.status} for {execution_id}"
                )
            raise IllegalStateTransitionError(f"Execution {execution_id} not stale")
        record = _get_for_update(self._session, project_id, execution_id)
        now = datetime.now(UTC)
        record.status = WorkflowExecutionStatus.COMPLETED.value
        record.checkpoint_generation = ReviewWorkflowExecutionRecord.checkpoint_generation + 1
        record.completed_at = now
        record.processing_token = None
        record.processing_started_at = None
        record.worker_id = None
        record.last_error_code = None
        record.last_error_message = None
        record.checkpoint_synchronized = False
        record.checkpoint_synced_at = None
        record.checkpoint_sync_error_code = None
        record.checkpoint_sync_token = None
        record.checkpoint_sync_started_at = None
        record.checkpoint_sync_worker_id = None
        record.updated_at = now
        self._session.flush()
        return _record_to_execution(record)

    def reconcile_failed_from_stale_running(
        self,
        project_id: UUID,
        execution_id: UUID,
        error_code: str,
        error_message: str,
        stale_before: datetime,
    ) -> ReviewWorkflowExecution:
        validated = validate_error_code(error_code)
        if validated is None:
            raise ValidationError("error_code must not be blank")
        existing = self.select_stale_running_for_update(project_id, execution_id, stale_before)
        if existing is None:
            record = _get_for_update(self._session, project_id, execution_id)
            if record.status != WorkflowExecutionStatus.RUNNING.value:
                raise IllegalStateTransitionError(
                    f"Expected RUNNING, got {record.status} for {execution_id}"
                )
            raise IllegalStateTransitionError(f"Execution {execution_id} not stale")
        record = _get_for_update(self._session, project_id, execution_id)
        record.status = WorkflowExecutionStatus.FAILED.value
        record.checkpoint_generation = ReviewWorkflowExecutionRecord.checkpoint_generation + 1
        record.last_error_code = validated
        record.last_error_message = error_message.strip()
        record.processing_token = None
        record.processing_started_at = None
        record.worker_id = None
        record.updated_at = datetime.now(UTC)
        self._session.flush()
        return _record_to_execution(record)

    def reconcile_awaiting_human_completed(
        self,
        project_id: UUID,
        execution_id: UUID,
        decision_id: UUID,
        completed_at: datetime,
    ) -> ReviewWorkflowExecution:
        _assert_timezone_aware(completed_at, "completed_at")
        record = _get_for_update(self._session, project_id, execution_id)
        if record.status != WorkflowExecutionStatus.AWAITING_HUMAN.value:
            raise IllegalStateTransitionError(
                f"Expected AWAITING_HUMAN, got {record.status} for {execution_id}"
            )
        record.status = WorkflowExecutionStatus.COMPLETED.value
        record.checkpoint_generation = ReviewWorkflowExecutionRecord.checkpoint_generation + 1
        record.completed_at = completed_at
        record.checkpoint_synchronized = False
        record.checkpoint_synced_at = None
        record.checkpoint_sync_error_code = None
        record.checkpoint_sync_token = None
        record.checkpoint_sync_started_at = None
        record.checkpoint_sync_worker_id = None
        record.updated_at = datetime.now(UTC)
        self._session.flush()
        return _record_to_execution(record)

    # ── checkpoint sync ownership ──

    def claim_checkpoint_sync_idle(
        self,
        project_id: UUID,
        execution_id: UUID,
        sync_token: UUID,
        sync_worker_id: str,
    ) -> ReviewWorkflowExecution:
        if not sync_worker_id or not sync_worker_id.strip():
            raise ValidationError("sync_worker_id must be non-blank")
        stmt = (
            select(ReviewWorkflowExecutionRecord)
            .where(
                ReviewWorkflowExecutionRecord.project_id == project_id,
                ReviewWorkflowExecutionRecord.id == execution_id,
                ReviewWorkflowExecutionRecord.status.in_(
                    [
                        WorkflowExecutionStatus.AWAITING_HUMAN.value,
                        WorkflowExecutionStatus.COMPLETED.value,
                    ]
                ),
                ReviewWorkflowExecutionRecord.checkpoint_synchronized == False,  # noqa: E712
                ReviewWorkflowExecutionRecord.checkpoint_sync_token.is_(None),
            )
            .with_for_update()
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        if record is None:
            raise ConflictError(
                f"Cannot claim idle sync for {execution_id}: "
                f"not in syncable state or already claimed"
            )
        record.checkpoint_sync_token = sync_token
        record.checkpoint_sync_started_at = datetime.now(UTC)
        record.checkpoint_sync_worker_id = sync_worker_id.strip()
        record.checkpoint_sync_error_code = None
        record.updated_at = datetime.now(UTC)
        self._session.flush()
        return _record_to_execution(record)

    def takeover_stale_checkpoint_sync(
        self,
        project_id: UUID,
        execution_id: UUID,
        sync_token: UUID,
        sync_worker_id: str,
        stale_before: datetime,
    ) -> ReviewWorkflowExecution:
        if not sync_worker_id or not sync_worker_id.strip():
            raise ValidationError("sync_worker_id must be non-blank")
        stmt = (
            select(ReviewWorkflowExecutionRecord)
            .where(
                ReviewWorkflowExecutionRecord.project_id == project_id,
                ReviewWorkflowExecutionRecord.id == execution_id,
                ReviewWorkflowExecutionRecord.status.in_(
                    [
                        WorkflowExecutionStatus.AWAITING_HUMAN.value,
                        WorkflowExecutionStatus.COMPLETED.value,
                    ]
                ),
                ReviewWorkflowExecutionRecord.checkpoint_synchronized == False,  # noqa: E712
                ReviewWorkflowExecutionRecord.checkpoint_sync_token.isnot(None),
                ReviewWorkflowExecutionRecord.checkpoint_sync_started_at < stale_before,
            )
            .with_for_update()
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        if record is None:
            raise ConflictError(
                f"Cannot takeover stale sync for {execution_id}: not stale or not claimed"
            )
        record.checkpoint_generation = ReviewWorkflowExecutionRecord.checkpoint_generation + 1
        record.checkpoint_sync_token = sync_token
        record.checkpoint_sync_started_at = datetime.now(UTC)
        record.checkpoint_sync_worker_id = sync_worker_id.strip()
        record.checkpoint_sync_error_code = None
        record.updated_at = datetime.now(UTC)
        self._session.flush()
        return _record_to_execution(record)

    def mark_checkpoint_synchronized(
        self,
        project_id: UUID,
        execution_id: UUID,
        sync_token: UUID,
        synced_at: datetime,
        expected_generation: int,
        expected_sync_worker_id: str,
        expected_status: str,
    ) -> ReviewWorkflowExecution:
        _assert_timezone_aware(synced_at, "synced_at")
        stmt = (
            select(ReviewWorkflowExecutionRecord)
            .where(
                ReviewWorkflowExecutionRecord.project_id == project_id,
                ReviewWorkflowExecutionRecord.id == execution_id,
                ReviewWorkflowExecutionRecord.checkpoint_sync_token == sync_token,
            )
            .with_for_update()
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        if record is None:
            raise StaleGenerationConflictError(f"Sync token mismatch for {execution_id}")
        if record.checkpoint_generation != expected_generation:
            raise StaleGenerationConflictError(
                f"generation CAS failed: expected {expected_generation}, "
                f"got {record.checkpoint_generation}"
            )
        if record.checkpoint_sync_worker_id != expected_sync_worker_id:
            raise StaleGenerationConflictError(
                f"sync_worker_id CAS failed: expected {expected_sync_worker_id}, "
                f"got {record.checkpoint_sync_worker_id}"
            )
        if record.status != expected_status:
            raise StaleGenerationConflictError(
                f"status CAS failed: expected {expected_status}, got {record.status}"
            )
        record.checkpoint_synchronized = True
        record.checkpoint_synced_at = synced_at
        record.checkpoint_sync_error_code = None
        record.checkpoint_sync_token = None
        record.checkpoint_sync_started_at = None
        record.checkpoint_sync_worker_id = None
        record.updated_at = datetime.now(UTC)
        self._session.flush()
        return _record_to_execution(record)

    def mark_checkpoint_sync_pending(
        self,
        project_id: UUID,
        execution_id: UUID,
        sync_token: UUID,
        expected_generation: int,
        expected_sync_worker_id: str,
        expected_status: str,
        safe_error_code: str,
    ) -> ReviewWorkflowExecution:
        validated = validate_error_code(safe_error_code)
        if validated is None:
            raise ValidationError("safe_error_code must not be blank")
        stmt = (
            select(ReviewWorkflowExecutionRecord)
            .where(
                ReviewWorkflowExecutionRecord.project_id == project_id,
                ReviewWorkflowExecutionRecord.id == execution_id,
                ReviewWorkflowExecutionRecord.checkpoint_sync_token == sync_token,
            )
            .with_for_update()
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        if record is None:
            raise StaleGenerationConflictError(f"Sync token mismatch for {execution_id}")
        if record.checkpoint_generation != expected_generation:
            raise StaleGenerationConflictError(
                f"generation CAS failed: expected {expected_generation}, "
                f"got {record.checkpoint_generation}"
            )
        if record.checkpoint_sync_worker_id != expected_sync_worker_id:
            raise StaleGenerationConflictError(
                f"sync_worker_id CAS failed: expected {expected_sync_worker_id}, "
                f"got {record.checkpoint_sync_worker_id}"
            )
        if record.status != expected_status:
            raise StaleGenerationConflictError(
                f"status CAS failed: expected {expected_status}, got {record.status}"
            )
        record.checkpoint_synchronized = False
        record.checkpoint_synced_at = None
        record.checkpoint_sync_error_code = validated
        record.checkpoint_sync_token = None
        record.checkpoint_sync_started_at = None
        record.checkpoint_sync_worker_id = None
        record.updated_at = datetime.now(UTC)
        self._session.flush()
        return _record_to_execution(record)

    # ── checkpoint sync pending query ──

    def list_checkpoint_sync_pending(self, limit: int) -> list[ReviewWorkflowExecution]:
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

    def select_next_checkpoint_sync_pending(
        self, stale_before: datetime
    ) -> ReviewWorkflowExecution | None:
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
                (
                    ReviewWorkflowExecutionRecord.checkpoint_sync_token.is_(None)
                    | (
                        ReviewWorkflowExecutionRecord.checkpoint_sync_token.isnot(None)
                        & (ReviewWorkflowExecutionRecord.checkpoint_sync_started_at < stale_before)
                    )
                ),
            )
            .order_by(
                ReviewWorkflowExecutionRecord.updated_at.asc(),
                ReviewWorkflowExecutionRecord.id.asc(),
            )
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _record_to_execution(record) if record else None

    # ── human review finalization ──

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

    # ── attempt management ──

    def get_next_attempt_number(self, project_id: UUID, review_run_id: UUID) -> int:
        max_attempt = self._session.execute(
            select(func.coalesce(func.max(ReviewWorkflowExecutionRecord.attempt_number), 0)).where(
                ReviewWorkflowExecutionRecord.project_id == project_id,
                ReviewWorkflowExecutionRecord.review_run_id == review_run_id,
            )
        ).scalar_one()
        return int(max_attempt) + 1


# ── ORM to Entity mapping ──


def _record_to_execution(record: ReviewWorkflowExecutionRecord) -> ReviewWorkflowExecution:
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


def _execution_to_record(execution: ReviewWorkflowExecution) -> ReviewWorkflowExecutionRecord:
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
