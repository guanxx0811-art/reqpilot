"""ReviewWorkflowExecution domain entity.

Rules:
- Only RUNNING holds processing_token + processing_started_at + worker_id.
- Only FAILED holds last_error_code + last_error_message.
- COMPLETED requires completed_at; non-COMPLETED must have NULL completed_at.
- checkpoint sync lease only on AWAITING_HUMAN/COMPLETED with sync=false.
- checkpoint_generation increments on ownership change.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from reqpilot.domain.reviews.entity import (
    _assert_timezone_aware,
    validate_error_code,
    validate_error_message,
)

_CHECKPOINT_SYNC_ERROR_CODE_MAX_LEN = 100
_WORKER_ID_MAX_LEN = 64


class WorkflowExecutionStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    AWAITING_HUMAN = "awaiting_human"
    COMPLETED = "completed"
    FAILED = "failed"

    @property
    def is_terminal(self) -> bool:
        return self in (WorkflowExecutionStatus.COMPLETED, WorkflowExecutionStatus.FAILED)

    @property
    def is_active(self) -> bool:
        return self in (
            WorkflowExecutionStatus.QUEUED,
            WorkflowExecutionStatus.RUNNING,
            WorkflowExecutionStatus.AWAITING_HUMAN,
        )


def _validate_worker_id(value: str | None) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("worker_id must be str")
    v = value.strip()
    if not v:
        return None
    if len(v) > _WORKER_ID_MAX_LEN:
        raise ValueError(f"worker_id max {_WORKER_ID_MAX_LEN} chars, got {len(v)}")
    return v


def _validate_checkpoint_sync_error_code(value: str | None) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("checkpoint_sync_error_code must be str")
    code = value.strip()
    if not code:
        raise ValueError("checkpoint_sync_error_code cannot be blank")
    if len(code) > _CHECKPOINT_SYNC_ERROR_CODE_MAX_LEN:
        raise ValueError(
            f"checkpoint_sync_error_code max {_CHECKPOINT_SYNC_ERROR_CODE_MAX_LEN} chars, "
            f"got {len(code)}"
        )
    return validate_error_code(code)


@dataclass(slots=True)
class ReviewWorkflowExecution:
    project_id: UUID
    review_run_id: UUID
    request_id: UUID

    id: UUID = field(default_factory=uuid4)
    attempt_number: int = 1
    status: WorkflowExecutionStatus = WorkflowExecutionStatus.QUEUED

    processing_token: UUID | None = field(default=None, repr=False)
    processing_started_at: datetime | None = None
    worker_id: str | None = None

    requested_at: datetime | None = None
    available_at: datetime | None = None
    started_at: datetime | None = None
    awaiting_human_at: datetime | None = None
    completed_at: datetime | None = None

    last_error_code: str | None = None
    last_error_message: str | None = None

    checkpoint_generation: int = 0
    checkpoint_synchronized: bool = False
    checkpoint_synced_at: datetime | None = None
    checkpoint_sync_error_code: str | None = None

    checkpoint_sync_token: UUID | None = field(default=None, repr=False)
    checkpoint_sync_started_at: datetime | None = None
    checkpoint_sync_worker_id: str | None = None

    created_at: datetime | None = None
    updated_at: datetime | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.project_id, UUID):
            raise ValueError("project_id must be UUID")
        if not isinstance(self.review_run_id, UUID):
            raise ValueError("review_run_id must be UUID")
        if not isinstance(self.request_id, UUID):
            raise ValueError("request_id must be UUID")
        if not isinstance(self.id, UUID):
            raise ValueError("id must be UUID")

        if isinstance(self.attempt_number, bool):
            raise ValueError("attempt_number must be int, not bool")
        if not isinstance(self.attempt_number, int):
            raise ValueError("attempt_number must be int")
        if self.attempt_number < 1:
            raise ValueError(f"attempt_number must be >= 1, got {self.attempt_number}")

        if not isinstance(self.status, WorkflowExecutionStatus):
            raise ValueError(
                f"status must be WorkflowExecutionStatus, got {type(self.status).__name__}"
            )

        if isinstance(self.checkpoint_generation, bool):
            raise ValueError("checkpoint_generation must be int, not bool")
        if not isinstance(self.checkpoint_generation, int):
            raise ValueError("checkpoint_generation must be int")
        if self.checkpoint_generation < 0:
            raise ValueError(
                f"checkpoint_generation must be >= 0, got {self.checkpoint_generation}"
            )

        if not isinstance(self.checkpoint_synchronized, bool):
            raise ValueError("checkpoint_synchronized must be bool")
        if self.checkpoint_synchronized:
            if self.checkpoint_synced_at is None:
                raise ValueError("checkpoint_synchronized=true requires checkpoint_synced_at")
            if self.checkpoint_sync_error_code is not None:
                raise ValueError(
                    "checkpoint_synchronized=true requires checkpoint_sync_error_code=None"
                )
        else:
            if self.checkpoint_synced_at is not None:
                raise ValueError("checkpoint_synchronized=false requires checkpoint_synced_at=None")

        object.__setattr__(self, "worker_id", _validate_worker_id(self.worker_id))
        object.__setattr__(
            self,
            "checkpoint_sync_worker_id",
            _validate_worker_id(self.checkpoint_sync_worker_id),
        )

        # --- processing lease (three-field coherence) ---
        is_running = self.status is WorkflowExecutionStatus.RUNNING
        has_proc_token = self.processing_token is not None
        has_proc_started = self.processing_started_at is not None
        has_worker_id = self.worker_id is not None

        if is_running:
            if not has_proc_token or not has_proc_started or not has_worker_id:
                raise ValueError(
                    "RUNNING requires processing_token + processing_started_at + worker_id"
                )
            if not isinstance(self.processing_token, UUID):
                raise ValueError("processing_token must be UUID")
        else:
            if has_proc_token or has_proc_started or has_worker_id:
                raise ValueError(
                    f"{self.status.value} must not hold processing_token, "
                    f"processing_started_at, or worker_id"
                )

        if has_proc_started:
            _assert_timezone_aware(self.processing_started_at, "processing_started_at")

        # --- checkpoint sync lease ---
        has_sync_token = self.checkpoint_sync_token is not None
        has_sync_started = self.checkpoint_sync_started_at is not None
        has_sync_worker = self.checkpoint_sync_worker_id is not None

        if (has_sync_token != has_sync_started) or (has_sync_token != has_sync_worker):
            raise ValueError(
                "checkpoint_sync_token / checkpoint_sync_started_at / "
                "checkpoint_sync_worker_id must be all None or all non-None"
            )

        if has_sync_token:
            if not isinstance(self.checkpoint_sync_token, UUID):
                raise ValueError("checkpoint_sync_token must be UUID")
            if self.status not in (
                WorkflowExecutionStatus.AWAITING_HUMAN,
                WorkflowExecutionStatus.COMPLETED,
            ):
                raise ValueError(
                    "checkpoint sync lease only allowed on AWAITING_HUMAN or COMPLETED, "
                    f"got {self.status.value}"
                )
            if self.checkpoint_synchronized:
                raise ValueError("checkpoint_synchronized=true cannot hold checkpoint sync lease")

        if has_sync_started:
            _assert_timezone_aware(self.checkpoint_sync_started_at, "checkpoint_sync_started_at")

        # --- error fields ---
        is_failed = self.status is WorkflowExecutionStatus.FAILED
        if is_failed:
            if self.last_error_code is None:
                raise ValueError("FAILED requires last_error_code")
            if self.last_error_message is None:
                raise ValueError("FAILED requires last_error_message")
            object.__setattr__(self, "last_error_code", validate_error_code(self.last_error_code))
            object.__setattr__(
                self,
                "last_error_message",
                validate_error_message(self.last_error_message),
            )
        else:
            if self.last_error_code is not None:
                raise ValueError(f"Only FAILED can have last_error_code, got {self.status.value}")
            if self.last_error_message is not None:
                raise ValueError(
                    f"Only FAILED can have last_error_message, got {self.status.value}"
                )

        if self.checkpoint_sync_error_code is not None:
            object.__setattr__(
                self,
                "checkpoint_sync_error_code",
                _validate_checkpoint_sync_error_code(self.checkpoint_sync_error_code),
            )

        # --- completed_at ---
        is_completed = self.status is WorkflowExecutionStatus.COMPLETED
        if is_completed:
            if self.completed_at is None:
                raise ValueError("COMPLETED requires completed_at")
            _assert_timezone_aware(self.completed_at, "completed_at")
        else:
            if self.completed_at is not None:
                raise ValueError(f"Only COMPLETED can have completed_at, got {self.status.value}")

        _assert_timezone_aware(self.checkpoint_synced_at, "checkpoint_synced_at")

        # --- timezone checks ---
        _assert_timezone_aware(self.requested_at, "requested_at")
        _assert_timezone_aware(self.available_at, "available_at")
        _assert_timezone_aware(self.started_at, "started_at")
        _assert_timezone_aware(self.awaiting_human_at, "awaiting_human_at")
        _assert_timezone_aware(self.created_at, "created_at")
        _assert_timezone_aware(self.updated_at, "updated_at")
