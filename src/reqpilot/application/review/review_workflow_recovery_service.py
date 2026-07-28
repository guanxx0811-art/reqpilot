"""ReviewWorkflowRecoveryService — 恢复、协调与 checkpoint recovery。"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command

from reqpilot.ai.graph.checkpoint_sync_claim import (
    CheckpointRecoveryAction,
    CheckpointSyncClaim,
)
from reqpilot.ai.graph.interrupt_validation import validate_interrupt_state
from reqpilot.ai.graph.review_state import ReviewWorkflowState
from reqpilot.ai.graph.review_workflow import build_workflow_config
from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.application.review.review_workflow_service import (
    ClaimNextOutcome,
    ClaimNextResult,
)
from reqpilot.domain.enums import ReviewRunStatus
from reqpilot.domain.errors import (
    StaleGenerationConflictError,
    ValidationError,
)
from reqpilot.domain.reviews.workflow_execution import (
    ReviewWorkflowExecution,
    WorkflowExecutionStatus,
)

SAFE_ERROR_RECOVERY_FAILED = "recovery_checkpoint_failed"


class ReviewWorkflowRecoveryService:
    def __init__(
        self,
        *,
        uow_factory: Callable[[], UnitOfWork],
        graph: CompiledStateGraph,  # type: ignore[type-arg]
        worker_id: str,
        stale_timeout: timedelta = timedelta(minutes=5),
    ) -> None:
        if not worker_id or not worker_id.strip():
            raise ValueError("worker_id must not be blank")
        if stale_timeout <= timedelta(0):
            raise ValueError("stale_timeout must be > 0")
        self._uow_factory = uow_factory
        self._graph = graph
        self._worker_id = worker_id.strip()
        self._stale_timeout = stale_timeout

    def recover_awaiting_human(
        self, project_id: UUID, execution_id: UUID
    ) -> ReviewWorkflowExecution:
        uow = self._uow_factory()
        with uow:
            execution = uow.workflow_executions.recover_awaiting_human(
                project_id=project_id,
                execution_id=execution_id,
            )
            uow.commit()
            return execution

    def reconcile_failed(
        self,
        project_id: UUID,
        execution_id: UUID,
        error_code: str = "recovery_stale_failed",
        error_message: str = "Recovery: stale execution marked as failed",
    ) -> ReviewWorkflowExecution:
        stale_before = datetime.now(UTC) - self._stale_timeout
        uow = self._uow_factory()
        with uow:
            execution = uow.workflow_executions.reconcile_failed_from_stale_running(
                project_id=project_id,
                execution_id=execution_id,
                error_code=error_code,
                error_message=error_message,
                stale_before=stale_before,
            )
            uow.commit()
            return execution

    def reconcile_completed(self, project_id: UUID, execution_id: UUID) -> ReviewWorkflowExecution:
        stale_before = datetime.now(UTC) - self._stale_timeout
        uow = self._uow_factory()
        with uow:
            execution = uow.workflow_executions.recover_stale_running_completed(
                project_id=project_id,
                execution_id=execution_id,
                stale_before=stale_before,
            )
            uow.commit()
            return execution

    def takeover_stale_execution(
        self, project_id: UUID, execution_id: UUID
    ) -> ReviewWorkflowExecution:
        stale_before = datetime.now(UTC) - self._stale_timeout
        uow = self._uow_factory()
        with uow:
            execution = uow.workflow_executions.takeover_stale_running(
                project_id=project_id,
                execution_id=execution_id,
                processing_token=uuid4(),
                worker_id=self._worker_id,
                started_at=datetime.now(UTC),
                stale_before=stale_before,
            )
            uow.commit()
            return execution

    # ── claim_next_stale_execution ──

    def claim_next_stale_execution(
        self,
    ) -> ClaimNextResult | None:
        """选择一个 stale RUNNING，在同一 UoW 内原子 takeover + claim ReviewRun。"""
        stale_before = datetime.now(UTC) - self._stale_timeout
        rr_token = uuid4()
        we_token = uuid4()
        started_at = datetime.now(UTC)
        uow = self._uow_factory()
        with uow:
            execution = uow.workflow_executions.select_next_stale_running_for_update(stale_before)
            if execution is None:
                uow.commit()
                return None

            pid = execution.project_id
            wid = execution.id
            rid = execution.review_run_id

            review_run = uow.review_runs.get_by_id(pid, rid)
            if review_run is None:
                uow.commit()
                return None

            if review_run.status is not ReviewRunStatus.RUNNING:
                uow.commit()
                return None

            uow.review_runs.takeover_stale_running(pid, rid, rr_token, stale_before)
            taken = uow.workflow_executions.takeover_stale_running(
                project_id=pid,
                execution_id=wid,
                processing_token=we_token,
                worker_id=self._worker_id,
                started_at=started_at,
                stale_before=stale_before,
            )
            gen = taken.checkpoint_generation
            uow.commit()

        return ClaimNextResult(
            outcome=ClaimNextOutcome.CLAIMED,
            execution_id=wid,
            review_run_id=rid,
            project_id=pid,
            resulting_status=WorkflowExecutionStatus.RUNNING,
            rr_processing_token=rr_token,
            we_token=we_token,
            checkpoint_generation=gen,
        )

    # ── recover_checkpoint ──

    def recover_checkpoint(self, claim: CheckpointSyncClaim) -> bool:
        try:
            if claim.action is CheckpointRecoveryAction.REBUILD_AND_INTERRUPT:
                self._phase2_rebuild_and_interrupt(claim)
            elif claim.action is CheckpointRecoveryAction.ENSURE_TERMINAL:
                self._phase2_ensure_terminal(claim)
            elif claim.action is CheckpointRecoveryAction.REBUILD_TERMINAL:
                self._phase2_rebuild_terminal(claim)
        except Exception:
            self._phase3_mark_pending(claim)
            return False
        return self._phase3_mark_synchronized(claim)

    # ── Phase 2 ──

    def _phase2_rebuild_and_interrupt(self, claim: CheckpointSyncClaim) -> None:
        config = build_workflow_config(
            claim.project_id,
            claim.workflow_execution_id,
            claim.checkpoint_generation,
        )
        snap = self._graph.get_state(config)

        # correct interrupt → idempotent
        if snap is not None:
            try:
                validate_interrupt_state(
                    snap,
                    project_id=claim.project_id,
                    review_run_id=claim.review_run_id,
                    workflow_execution_id=claim.workflow_execution_id,
                )
                return
            except RuntimeError:
                pass

        state = ReviewWorkflowState(
            workflow_execution_id=claim.workflow_execution_id,
            project_id=claim.project_id,
            review_run_id=claim.review_run_id,
            review_run_status=ReviewRunStatus.AWAITING_REVIEW.value,
            workflow_status=WorkflowExecutionStatus.AWAITING_HUMAN.value,
        )
        self._graph.update_state(config, state, as_node="execute_review_run")
        self._graph.invoke(None, config=config)

        snap = self._graph.get_state(config)
        validate_interrupt_state(
            snap,
            project_id=claim.project_id,
            review_run_id=claim.review_run_id,
            workflow_execution_id=claim.workflow_execution_id,
        )

    def _phase2_ensure_terminal(self, claim: CheckpointSyncClaim) -> None:
        if claim.decision_id is None:
            raise ValidationError("ENSURE_TERMINAL requires decision_id")
        config = build_workflow_config(
            claim.project_id,
            claim.workflow_execution_id,
            claim.checkpoint_generation,
        )
        snap = self._graph.get_state(config)

        # correct terminal → idempotent
        if snap is not None and snap.next == () and snap.values:
            values = snap.values
            if isinstance(values, dict) and values:
                if self._is_terminal_match(values, claim):
                    return
                if values.get("review_run_status") is not None:
                    # wrong terminal → rebuild
                    pass

        # correct interrupt → resume
        has_valid_interrupt = False
        if snap is not None:
            try:
                validate_interrupt_state(
                    snap,
                    project_id=claim.project_id,
                    review_run_id=claim.review_run_id,
                    workflow_execution_id=claim.workflow_execution_id,
                )
                has_valid_interrupt = True
            except RuntimeError:
                pass

        if has_valid_interrupt:
            self._graph.invoke(
                Command(
                    resume={
                        "decision_id": str(claim.decision_id),
                        "resulting_status": ReviewRunStatus.COMPLETED.value,
                    }
                ),
                config=config,
            )
        else:
            # rebuild interrupt then resume
            rebuild_state = ReviewWorkflowState(
                workflow_execution_id=claim.workflow_execution_id,
                project_id=claim.project_id,
                review_run_id=claim.review_run_id,
                review_run_status=ReviewRunStatus.AWAITING_REVIEW.value,
                workflow_status=WorkflowExecutionStatus.AWAITING_HUMAN.value,
            )
            self._graph.update_state(config, rebuild_state, as_node="execute_review_run")
            self._graph.invoke(None, config=config)
            self._graph.invoke(
                Command(
                    resume={
                        "decision_id": str(claim.decision_id),
                        "resulting_status": ReviewRunStatus.COMPLETED.value,
                    }
                ),
                config=config,
            )

        snap = self._graph.get_state(config)
        if snap is None or snap.next != ():
            raise RuntimeError("ENSURE_TERMINAL: not at END")
        if not self._is_terminal_match(snap.values, claim):
            raise RuntimeError("ENSURE_TERMINAL: final state mismatch")

    def _phase2_rebuild_terminal(self, claim: CheckpointSyncClaim) -> None:
        config = build_workflow_config(
            claim.project_id,
            claim.workflow_execution_id,
            claim.checkpoint_generation,
        )
        snap = self._graph.get_state(config)

        if snap is not None and snap.next == () and snap.values:
            values = snap.values
            if isinstance(values, dict) and values:
                if self._is_rebuild_terminal_match(values, claim):
                    return
                if values.get("review_run_status") is not None:
                    pass

        state = ReviewWorkflowState(
            workflow_execution_id=claim.workflow_execution_id,
            project_id=claim.project_id,
            review_run_id=claim.review_run_id,
            review_run_status=ReviewRunStatus.COMPLETED.value,
            workflow_status=WorkflowExecutionStatus.COMPLETED.value,
            decision_id=None,
            safe_error_code=None,
        )
        self._graph.update_state(config, state, as_node="finalize")
        snap = self._graph.get_state(config)
        if snap is None or snap.next != ():
            raise RuntimeError("REBUILD_TERMINAL: not at END")
        if not self._is_rebuild_terminal_match(snap.values, claim):
            raise RuntimeError("REBUILD_TERMINAL: final state mismatch")

    # ── Phase 3 ──

    def _phase3_mark_synchronized(self, claim: CheckpointSyncClaim) -> bool:
        """only ownership/CAS conflict → False; unknown errors propagate."""
        uow = self._uow_factory()
        with uow:
            try:
                uow.workflow_executions.mark_checkpoint_synchronized(
                    project_id=claim.project_id,
                    execution_id=claim.workflow_execution_id,
                    sync_token=claim.sync_token,
                    synced_at=datetime.now(UTC),
                    expected_generation=claim.checkpoint_generation,
                    expected_sync_worker_id=claim.sync_worker_id,
                    expected_status=claim.expected_execution_status.value,
                )
                uow.commit()
                return True
            except StaleGenerationConflictError:
                return False

    def _phase3_mark_pending(self, claim: CheckpointSyncClaim) -> None:
        uow = self._uow_factory()
        with uow:
            uow.workflow_executions.mark_checkpoint_sync_pending(
                project_id=claim.project_id,
                execution_id=claim.workflow_execution_id,
                sync_token=claim.sync_token,
                expected_generation=claim.checkpoint_generation,
                expected_sync_worker_id=claim.sync_worker_id,
                expected_status=claim.expected_execution_status.value,
                safe_error_code=SAFE_ERROR_RECOVERY_FAILED,
            )
            uow.commit()

    # ── validation ──

    @staticmethod
    def _is_terminal_match(values: object, claim: CheckpointSyncClaim) -> bool:
        if not isinstance(values, dict):
            return False
        return (
            values.get("workflow_execution_id") == claim.workflow_execution_id
            and values.get("project_id") == claim.project_id
            and values.get("review_run_id") == claim.review_run_id
            and values.get("decision_id") == claim.decision_id
            and values.get("review_run_status") == ReviewRunStatus.COMPLETED.value
            and values.get("workflow_status") == WorkflowExecutionStatus.COMPLETED.value
        )

    @staticmethod
    def _is_rebuild_terminal_match(values: object, claim: CheckpointSyncClaim) -> bool:
        if not isinstance(values, dict):
            return False
        return (
            values.get("workflow_execution_id") == claim.workflow_execution_id
            and values.get("project_id") == claim.project_id
            and values.get("review_run_id") == claim.review_run_id
            and values.get("decision_id") is None
            and values.get("review_run_status") == ReviewRunStatus.COMPLETED.value
            and values.get("workflow_status") == WorkflowExecutionStatus.COMPLETED.value
        )
