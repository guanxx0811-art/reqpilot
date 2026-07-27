"""WorkflowExecutionRepository Protocol --- basic create/query/select.

State transition primitives (claim_queued, takeover_stale_running, etc.)
are deferred to later batches.
"""

from __future__ import annotations

from datetime import datetime
from typing import Protocol
from uuid import UUID

from reqpilot.domain.reviews.workflow_execution import ReviewWorkflowExecution


class WorkflowExecutionRepository(Protocol):
    # -- create --

    def enqueue(self, execution: ReviewWorkflowExecution) -> ReviewWorkflowExecution: ...

    # -- query by id --

    def get_by_id(self, project_id: UUID, execution_id: UUID) -> ReviewWorkflowExecution | None: ...

    def get_by_request_id(
        self, project_id: UUID, request_id: UUID
    ) -> ReviewWorkflowExecution | None: ...

    def get_active_for_review_run(
        self, project_id: UUID, review_run_id: UUID
    ) -> ReviewWorkflowExecution | None: ...

    # -- scheduling selects --

    def select_next_queued_for_update(self) -> ReviewWorkflowExecution | None: ...

    def select_stale_running_for_update(
        self,
        project_id: UUID,
        execution_id: UUID,
        stale_before: datetime,
    ) -> ReviewWorkflowExecution | None: ...

    def list_stale_running(
        self,
        stale_before: datetime,
        limit: int,
    ) -> list[ReviewWorkflowExecution]: ...

    def list_checkpoint_sync_pending(
        self,
        limit: int,
    ) -> list[ReviewWorkflowExecution]: ...

    # -- human review finalization --

    def select_awaiting_human_for_update(
        self,
        project_id: UUID,
        execution_id: UUID,
    ) -> ReviewWorkflowExecution | None: ...

    def complete_awaiting_human(
        self,
        project_id: UUID,
        execution_id: UUID,
        decision_id: UUID,
        completed_at: datetime,
    ) -> ReviewWorkflowExecution: ...
