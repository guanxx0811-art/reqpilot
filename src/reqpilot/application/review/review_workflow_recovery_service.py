"""ReviewWorkflowRecoveryService — 恢复、协调与 checkpoint recovery。

三阶段 checkpoint recovery：
  Phase 1：短业务事务 — claim sync lease → 读实体 → 构建 CheckpointSyncClaim → commit
  Phase 2：PostgresSaver I/O — 根据 action 执行 rebuild/interrupt/resume
  Phase 3：新短业务事务 — CAS mark_checkpoint_synchronized / mark_checkpoint_sync_pending
"""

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
from reqpilot.ai.graph.review_context import WorkflowRuntimeContext
from reqpilot.ai.graph.review_state import ReviewWorkflowState
from reqpilot.ai.graph.review_workflow import build_workflow_config
from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.domain.enums import ReviewRunStatus
from reqpilot.domain.errors import (
    ValidationError,
)
from reqpilot.domain.reviews.workflow_execution import (
    ReviewWorkflowExecution,
    WorkflowExecutionStatus,
)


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

    # ── recover_awaiting_human ──

    def recover_awaiting_human(
        self, project_id: UUID, execution_id: UUID
    ) -> ReviewWorkflowExecution:
        uow = self._uow_factory()
        with uow:
            execution = uow.workflow_executions.recover_awaiting_human(
                project_id=project_id,
                execution_id=execution_id,
                worker_id=self._worker_id,
            )
            uow.commit()
            return execution

    # ── reconcile_failed ──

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

    # ── reconcile_completed ──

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

    # ── takeover_stale_execution ──

    def takeover_stale_execution(
        self, project_id: UUID, execution_id: UUID
    ) -> ReviewWorkflowExecution:
        stale_before = datetime.now(UTC) - self._stale_timeout
        token = uuid4()
        started_at = datetime.now(UTC)
        uow = self._uow_factory()
        with uow:
            execution = uow.workflow_executions.takeover_stale_running(
                project_id=project_id,
                execution_id=execution_id,
                processing_token=token,
                worker_id=self._worker_id,
                started_at=started_at,
                stale_before=stale_before,
            )
            uow.commit()
            return execution

    # ── recover_checkpoint（三阶段）──

    def recover_checkpoint(self, claim: CheckpointSyncClaim) -> bool:
        # Phase 2: PostgresSaver I/O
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

        # Phase 3: CAS mark synchronized
        return self._phase3_mark_synchronized(claim)

    # ── Phase 2 variants ──

    def _phase2_rebuild_and_interrupt(self, claim: CheckpointSyncClaim) -> None:
        config = build_workflow_config(
            claim.project_id,
            claim.workflow_execution_id,
            claim.checkpoint_generation,
        )
        state_snapshot = self._graph.get_state(config)
        if state_snapshot is not None and state_snapshot.next == ("human_review",):
            return  # already at interrupt — idempotent

        context = WorkflowRuntimeContext(
            processing_token=UUID(int=0),
            project_id=claim.project_id,
            review_run_id=claim.review_run_id,
        )
        state = ReviewWorkflowState(
            workflow_execution_id=claim.workflow_execution_id,
            project_id=claim.project_id,
            review_run_id=claim.review_run_id,
            review_run_status=ReviewRunStatus.AWAITING_REVIEW.value,
            workflow_status=WorkflowExecutionStatus.AWAITING_HUMAN.value,
        )
        self._graph.update_state(config, state, as_node="execute_review_run")
        self._graph.invoke(None, config=config, context=context)  # type: ignore[call-overload]

        final_snap = self._graph.get_state(config)
        if final_snap is None or final_snap.next != ("human_review",):
            raise RuntimeError("REBUILD_AND_INTERRUPT: graph did not reach human_review")

    def _phase2_ensure_terminal(self, claim: CheckpointSyncClaim) -> None:
        if claim.decision_id is None:
            raise ValidationError("ENSURE_TERMINAL requires decision_id")

        config = build_workflow_config(
            claim.project_id,
            claim.workflow_execution_id,
            claim.checkpoint_generation,
        )

        # 已有 terminal checkpoint — 幂等
        state_snapshot = self._graph.get_state(config)
        if state_snapshot is not None and state_snapshot.next == ():
            values = state_snapshot.values
            if isinstance(values, dict):
                if (
                    values.get("review_run_status") == ReviewRunStatus.COMPLETED.value
                    and values.get("decision_id") == claim.decision_id
                ):
                    return

        # 有正确 interrupt — resume
        if state_snapshot is not None and state_snapshot.next == ("human_review",):
            context = WorkflowRuntimeContext(
                processing_token=UUID(int=0),
                project_id=claim.project_id,
                review_run_id=claim.review_run_id,
            )
            self._graph.invoke(
                Command(
                    resume={
                        "decision_id": str(claim.decision_id),
                        "resulting_status": ReviewRunStatus.COMPLETED.value,
                    }
                ),
                config=config,
                context=context,
            )  # type: ignore[call-overload]
        else:
            # 重建 interrupt 再 resume
            context = WorkflowRuntimeContext(
                processing_token=UUID(int=0),
                project_id=claim.project_id,
                review_run_id=claim.review_run_id,
            )
            rebuild_state = ReviewWorkflowState(
                workflow_execution_id=claim.workflow_execution_id,
                project_id=claim.project_id,
                review_run_id=claim.review_run_id,
                review_run_status=ReviewRunStatus.AWAITING_REVIEW.value,
                workflow_status=WorkflowExecutionStatus.AWAITING_HUMAN.value,
            )
            self._graph.update_state(config, rebuild_state, as_node="execute_review_run")
            self._graph.invoke(None, config=config, context=context)  # type: ignore[call-overload]
            self._graph.invoke(
                Command(
                    resume={
                        "decision_id": str(claim.decision_id),
                        "resulting_status": ReviewRunStatus.COMPLETED.value,
                    }
                ),
                config=config,
                context=context,
            )  # type: ignore[call-overload]

        # 确认 terminal
        final_snap = self._graph.get_state(config)
        if final_snap is None or final_snap.next != ():
            raise RuntimeError("ENSURE_TERMINAL: graph did not reach END")
        values = final_snap.values
        if isinstance(values, dict):
            if values.get("decision_id") != claim.decision_id:
                raise RuntimeError("ENSURE_TERMINAL: decision_id mismatch in final state")
            if values.get("review_run_status") != ReviewRunStatus.COMPLETED.value:
                raise RuntimeError("ENSURE_TERMINAL: review_run_status not COMPLETED")

    def _phase2_rebuild_terminal(self, claim: CheckpointSyncClaim) -> None:
        config = build_workflow_config(
            claim.project_id,
            claim.workflow_execution_id,
            claim.checkpoint_generation,
        )

        state_snapshot = self._graph.get_state(config)
        if state_snapshot is not None and state_snapshot.next == ():
            return  # already terminal — idempotent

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

        final_snap = self._graph.get_state(config)
        if final_snap is None or final_snap.next != ():
            raise RuntimeError("REBUILD_TERMINAL: graph did not reach END")

    # ── Phase 3 ──

    def _phase3_mark_synchronized(self, claim: CheckpointSyncClaim) -> bool:
        synced_at = datetime.now(UTC)
        uow = self._uow_factory()
        with uow:
            try:
                uow.workflow_executions.mark_checkpoint_synchronized(
                    project_id=claim.project_id,
                    execution_id=claim.workflow_execution_id,
                    sync_token=claim.sync_token,
                    synced_at=synced_at,
                    expected_status=claim.expected_execution_status.value,
                    expected_generation=claim.checkpoint_generation,
                )
                uow.commit()
                return True
            except Exception:
                return False

    def _phase3_mark_pending(self, claim: CheckpointSyncClaim) -> None:
        try:
            uow = self._uow_factory()
            with uow:
                uow.workflow_executions.mark_checkpoint_sync_pending(
                    project_id=claim.project_id,
                    execution_id=claim.workflow_execution_id,
                    sync_token=claim.sync_token,
                    expected_status=claim.expected_execution_status.value,
                    expected_generation=claim.checkpoint_generation,
                )
                uow.commit()
        except Exception:
            pass
