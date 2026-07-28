"""CheckpointSyncClaim — frozen sync claim DTO + CheckpointRecoveryAction enum。

checkpoint_thread_id 通过 property 从 build_checkpoint_thread_id 派生，不持久化。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from uuid import UUID

from reqpilot.ai.graph.review_workflow import build_checkpoint_thread_id
from reqpilot.domain.enums import ReviewRunStatus
from reqpilot.domain.reviews.workflow_execution import WorkflowExecutionStatus


class CheckpointRecoveryAction(StrEnum):
    REBUILD_AND_INTERRUPT = "rebuild_and_interrupt"
    ENSURE_TERMINAL = "ensure_terminal"
    REBUILD_TERMINAL = "rebuild_terminal"


@dataclass(frozen=True, slots=True)
class CheckpointSyncClaim:
    workflow_execution_id: UUID
    project_id: UUID
    review_run_id: UUID
    checkpoint_generation: int
    sync_token: UUID = field(repr=False)
    sync_worker_id: str
    expected_execution_status: WorkflowExecutionStatus
    action: CheckpointRecoveryAction
    decision_id: UUID | None = None
    review_run_status: ReviewRunStatus | None = None
    workflow_status: str | None = None

    @property
    def checkpoint_thread_id(self) -> str:
        return build_checkpoint_thread_id(
            self.project_id,
            self.workflow_execution_id,
            self.checkpoint_generation,
        )

    def __post_init__(self) -> None:
        if not isinstance(self.workflow_execution_id, UUID):
            raise ValueError("workflow_execution_id must be UUID")
        if not isinstance(self.project_id, UUID):
            raise ValueError("project_id must be UUID")
        if not isinstance(self.review_run_id, UUID):
            raise ValueError("review_run_id must be UUID")
        if not isinstance(self.checkpoint_generation, int) or self.checkpoint_generation < 0:
            raise ValueError("checkpoint_generation must be non-negative int")
        if not isinstance(self.sync_token, UUID):
            raise ValueError("sync_token must be UUID")
        if not isinstance(self.sync_worker_id, str) or not self.sync_worker_id.strip():
            raise ValueError("sync_worker_id must be non-blank str")
        if not isinstance(self.expected_execution_status, WorkflowExecutionStatus):
            raise ValueError("expected_execution_status must be WorkflowExecutionStatus")
        if not isinstance(self.action, CheckpointRecoveryAction):
            raise ValueError("action must be CheckpointRecoveryAction")
        if self.decision_id is not None and not isinstance(self.decision_id, UUID):
            raise ValueError("decision_id must be UUID or None")
        if self.review_run_status is not None and not isinstance(
            self.review_run_status, ReviewRunStatus
        ):
            raise ValueError("review_run_status must be ReviewRunStatus or None")
        object.__setattr__(self, "sync_worker_id", self.sync_worker_id.strip())
