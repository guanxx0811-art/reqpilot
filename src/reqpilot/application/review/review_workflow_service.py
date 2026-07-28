"""ReviewWorkflowService — 正向 workflow 操作。"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from langgraph.graph.state import CompiledStateGraph
from langgraph.types import StateSnapshot

from reqpilot.ai.graph.checkpoint_sync_claim import (
    CheckpointRecoveryAction,
    CheckpointSyncClaim,
)
from reqpilot.ai.graph.interrupt_validation import validate_interrupt_state
from reqpilot.ai.graph.review_context import WorkflowRuntimeContext
from reqpilot.ai.graph.review_state import ReviewWorkflowState
from reqpilot.ai.graph.review_workflow import build_workflow_config
from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.application.review.apply_human_review_decision import (
    ApplyHumanReviewDecisionInput,
    ApplyHumanReviewDecisionResult,
    ApplyHumanReviewDecisionService,
)
from reqpilot.application.review.execute_review_run_service import (
    ExecuteReviewRunService,
    ReviewExecutionLease,
)
from reqpilot.domain.enums import ReviewRunStatus
from reqpilot.domain.errors import (
    ConflictError,
    IllegalStateTransitionError,
    NotFoundError,
    ValidationError,
)
from reqpilot.domain.reviews.review_decision import HumanReviewDecision
from reqpilot.domain.reviews.workflow_execution import (
    ReviewWorkflowExecution,
    WorkflowExecutionStatus,
)

if TYPE_CHECKING:
    from reqpilot.application.review.review_workflow_recovery_service import (
        ReviewWorkflowRecoveryService,
    )

ERROR_CODE_GRAPH_FAILED = "workflow_graph_failed"
ERROR_CODE_STATE_UPDATE_FAILED = "workflow_state_update_failed"
_SAFE_MSG_GRAPH_FAILED = "Graph invoke failed"
_SAFE_MSG_STATE_MISMATCH = "Graph interrupt state mismatch"


class ClaimNextOutcome(StrEnum):
    CLAIMED = "claimed"
    RECONCILED = "reconciled"
    EMPTY = "empty"


@dataclass(frozen=True, slots=True)
class ClaimNextResult:
    outcome: ClaimNextOutcome
    execution_id: UUID | None = None
    review_run_id: UUID | None = None
    project_id: UUID | None = None
    resulting_status: WorkflowExecutionStatus | None = None
    processing_token: UUID | None = field(default=None, repr=False)
    rr_processing_token: UUID | None = field(default=None, repr=False)
    we_token: UUID | None = field(default=None, repr=False)
    checkpoint_generation: int = 0


@dataclass(frozen=True, slots=True)
class StartWorkflowInput:
    project_id: UUID
    review_run_id: UUID
    workflow_execution_id: UUID


@dataclass(frozen=True, slots=True)
class StartWorkflowResult:
    workflow_execution_id: UUID
    execution_status: WorkflowExecutionStatus
    review_run_status: ReviewRunStatus
    interrupt_payload: dict[str, str] | None
    safe_error_code: str | None
    checkpoint_generation: int


@dataclass(frozen=True, slots=True)
class ApplyDecisionAndSyncResult:
    decision: ApplyHumanReviewDecisionResult
    checkpoint_synchronized: bool


@dataclass(frozen=True, slots=True)
class WorkflowStatus:
    workflow_execution_id: UUID
    execution_status: WorkflowExecutionStatus
    review_run_status: ReviewRunStatus | None
    checkpoint_generation: int
    checkpoint_synchronized: bool


# ── Service ──


class ReviewWorkflowService:
    def __init__(
        self,
        *,
        uow_factory: Callable[[], UnitOfWork],
        graph: CompiledStateGraph,  # type: ignore[type-arg]
        execute_review_run_service: ExecuteReviewRunService,
        apply_decision_service: ApplyHumanReviewDecisionService,
        recovery_service: ReviewWorkflowRecoveryService,
        worker_id: str,
        stale_timeout: timedelta = timedelta(minutes=5),
    ) -> None:
        if not worker_id or not worker_id.strip():
            raise ValueError("worker_id must not be blank")
        if stale_timeout <= timedelta(0):
            raise ValueError("stale_timeout must be > 0")
        self._uow_factory = uow_factory
        self._graph = graph
        self._execute_review_run_service = execute_review_run_service
        self._apply_decision_service = apply_decision_service
        self._recovery = recovery_service
        self._worker_id = worker_id.strip()
        self._stale_timeout = stale_timeout

    # ── start_workflow ──

    def start_workflow(self, input: StartWorkflowInput) -> StartWorkflowResult:
        pid, rid, wid = input.project_id, input.review_run_id, input.workflow_execution_id
        claim = self._atomic_dual_claim(pid, rid, wid)
        return self._invoke_and_mark(pid, rid, wid, claim)

    def execute_claimed_workflow(self, result: ClaimNextResult) -> StartWorkflowResult:
        """Worker 入口：使用已 claim 的 outcome 执行 graph。

        不再次 claim。校验 token 和 generation 均存在。
        """
        if result.outcome is not ClaimNextOutcome.CLAIMED:
            raise ValidationError(f"Expected CLAIMED outcome, got {result.outcome.value}")
        pid = result.project_id
        rid = result.review_run_id
        wid = result.execution_id
        if pid is None or rid is None or wid is None:
            raise ValidationError("CLAIMED outcome missing project_id/review_run_id/execution_id")
        if result.rr_processing_token is None or result.we_token is None:
            raise ValidationError("CLAIMED outcome missing processing tokens")
        rr_lease = ReviewExecutionLease(
            project_id=pid,
            review_run_id=rid,
            processing_token=result.rr_processing_token,
        )
        claim = self._ClaimData(
            rr_lease=rr_lease,
            we_token=result.we_token,
            generation=result.checkpoint_generation,
        )
        return self._invoke_and_mark(pid, rid, wid, claim)

    def renew_claimed_workflow(self, result: ClaimNextResult) -> None:
        """在一个短 UoW 内 renew WorkflowExecution + ReviewRun 租约。

        两个 token 都必须匹配，任一失败整体回滚。
        """
        pid = result.project_id
        wid = result.execution_id
        rid = result.review_run_id
        we_token = result.we_token
        rr_token = result.rr_processing_token
        if pid is None or wid is None or rid is None or we_token is None or rr_token is None:
            raise ValidationError("renew_claimed_workflow requires full claim data")
        uow = self._uow_factory()
        with uow:
            uow.workflow_executions.renew_running(
                project_id=pid,
                execution_id=wid,
                processing_token=we_token,
            )
            uow.review_runs.renew_execution_lease(pid, rid, rr_token)
            uow.commit()

    # ── claim_next_execution ──

    def claim_next_execution(self) -> ClaimNextResult:
        uow = self._uow_factory()
        with uow:
            execution = uow.workflow_executions.select_next_queued_for_update()
            if execution is None:
                uow.commit()
                return ClaimNextResult(outcome=ClaimNextOutcome.EMPTY)
            pid, wid, rid = execution.project_id, execution.id, execution.review_run_id
            review_run = uow.review_runs.get_by_id(pid, rid)
            if review_run is None:
                uow.commit()
                return ClaimNextResult(outcome=ClaimNextOutcome.EMPTY)
            rr_status = review_run.status

            if rr_status in (ReviewRunStatus.PENDING, ReviewRunStatus.FAILED):
                rr_token = uuid4()
                we_token = uuid4()
                started_at = datetime.now(UTC)
                stale_before = datetime.now(UTC) - self._stale_timeout
                claim_data = self._claim_pending_in_uow(
                    uow,
                    pid,
                    rid,
                    wid,
                    rr_token,
                    we_token,
                    started_at,
                    stale_before,
                )
                uow.commit()
                return ClaimNextResult(
                    outcome=ClaimNextOutcome.CLAIMED,
                    execution_id=wid,
                    review_run_id=rid,
                    project_id=pid,
                    resulting_status=WorkflowExecutionStatus.RUNNING,
                    rr_processing_token=rr_token,
                    we_token=we_token,
                    checkpoint_generation=claim_data.generation,
                )
            if rr_status is ReviewRunStatus.AWAITING_REVIEW:
                adopted = uow.workflow_executions.adopt_queued_awaiting_human(
                    project_id=pid,
                    execution_id=wid,
                    awaiting_human_at=datetime.now(UTC),
                )
                uow.commit()
                return ClaimNextResult(
                    outcome=ClaimNextOutcome.RECONCILED,
                    execution_id=wid,
                    review_run_id=rid,
                    project_id=pid,
                    resulting_status=WorkflowExecutionStatus.AWAITING_HUMAN,
                    checkpoint_generation=adopted.checkpoint_generation,
                )
            if rr_status is ReviewRunStatus.COMPLETED:
                adopted = uow.workflow_executions.adopt_queued_completed(
                    project_id=pid,
                    execution_id=wid,
                    completed_at=datetime.now(UTC),
                )
                uow.commit()
                return ClaimNextResult(
                    outcome=ClaimNextOutcome.RECONCILED,
                    execution_id=wid,
                    review_run_id=rid,
                    project_id=pid,
                    resulting_status=WorkflowExecutionStatus.COMPLETED,
                    checkpoint_generation=adopted.checkpoint_generation,
                )
            uow.commit()
            return ClaimNextResult(outcome=ClaimNextOutcome.EMPTY)

    # ── apply_human_decision ──

    def apply_human_decision(
        self,
        project_id: UUID,
        review_run_id: UUID,
        workflow_execution_id: UUID,
        submission_id: UUID,
        decision: HumanReviewDecision,
        comment: str | None = None,
        actor_id: str | None = None,
    ) -> ApplyDecisionAndSyncResult:
        result = self._apply_decision_service(
            ApplyHumanReviewDecisionInput(
                project_id=project_id,
                review_run_id=review_run_id,
                workflow_execution_id=workflow_execution_id,
                submission_id=submission_id,
                decision=decision,
                comment=comment,
                actor_id=actor_id,
            )
        )
        claim = self.claim_checkpoint_sync_for_execution(
            project_id=project_id,
            workflow_execution_id=workflow_execution_id,
            decision_id=result.decision_id,
        )
        synced = False
        if claim is not None:
            synced = self._recovery.recover_checkpoint(claim)
        return ApplyDecisionAndSyncResult(decision=result, checkpoint_synchronized=synced)

    # ── get_status ──

    def get_status(self, project_id: UUID, workflow_execution_id: UUID) -> WorkflowStatus | None:
        uow = self._uow_factory()
        with uow:
            execution = uow.workflow_executions.get_by_id(project_id, workflow_execution_id)
            if execution is None:
                uow.commit()
                return None
            review_run = uow.review_runs.get_by_id(project_id, execution.review_run_id)
            uow.commit()
        return WorkflowStatus(
            workflow_execution_id=execution.id,
            execution_status=execution.status,
            review_run_status=review_run.status if review_run else None,
            checkpoint_generation=execution.checkpoint_generation,
            checkpoint_synchronized=execution.checkpoint_synchronized,
        )

    # ── claim_checkpoint_sync_for_execution ──

    def claim_checkpoint_sync_for_execution(
        self,
        project_id: UUID,
        workflow_execution_id: UUID,
        decision_id: UUID | None = None,
    ) -> CheckpointSyncClaim | None:
        sync_token = uuid4()
        stale_before = datetime.now(UTC) - self._stale_timeout
        uow = self._uow_factory()
        with uow:
            try:
                execution = uow.workflow_executions.claim_checkpoint_sync_idle(
                    project_id=project_id,
                    execution_id=workflow_execution_id,
                    sync_token=sync_token,
                    sync_worker_id=self._worker_id,
                )
            except ConflictError:
                try:
                    execution = uow.workflow_executions.takeover_stale_checkpoint_sync(
                        project_id=project_id,
                        execution_id=workflow_execution_id,
                        sync_token=sync_token,
                        sync_worker_id=self._worker_id,
                        stale_before=stale_before,
                    )
                except ConflictError:
                    uow.commit()
                    return None
            return self._build_claim(uow, execution, sync_token, decision_id)

    # ── claim_next_checkpoint_sync ──

    def claim_next_checkpoint_sync(self) -> CheckpointSyncClaim | None:
        sync_token = uuid4()
        stale_before = datetime.now(UTC) - self._stale_timeout
        uow = self._uow_factory()
        with uow:
            execution = uow.workflow_executions.select_next_checkpoint_sync_pending(stale_before)
            if execution is None:
                uow.commit()
                return None
            if execution.checkpoint_sync_token is None:
                try:
                    execution = uow.workflow_executions.claim_checkpoint_sync_idle(
                        project_id=execution.project_id,
                        execution_id=execution.id,
                        sync_token=sync_token,
                        sync_worker_id=self._worker_id,
                    )
                except ConflictError:
                    uow.commit()
                    return None
            else:
                try:
                    execution = uow.workflow_executions.takeover_stale_checkpoint_sync(
                        project_id=execution.project_id,
                        execution_id=execution.id,
                        sync_token=sync_token,
                        sync_worker_id=self._worker_id,
                        stale_before=stale_before,
                    )
                except ConflictError:
                    uow.commit()
                    return None
            return self._build_claim(uow, execution, sync_token)

    # ── internals ──

    @dataclass(frozen=True, slots=True)
    class _ClaimData:
        rr_lease: ReviewExecutionLease
        we_token: UUID
        generation: int

    def _claim_pending_in_uow(
        self,
        uow: UnitOfWork,
        pid: UUID,
        rid: UUID,
        wid: UUID,
        rr_token: UUID,
        we_token: UUID,
        started_at: datetime,
        stale_before: datetime,
    ) -> _ClaimData:
        """同一 UoW 内原子 claim ReviewRun(PENDING/FAILED) + WorkflowExecution(QUEUED)。

        不自行创建 UoW，不自行 commit。
        """
        execution = uow.workflow_executions.get_by_id(pid, wid)
        if execution is None:
            raise NotFoundError(f"WorkflowExecution {wid} not found")
        review_run = uow.review_runs.get_by_id(pid, rid)
        if review_run is None:
            raise NotFoundError(f"ReviewRun {rid} not found")
        if execution.review_run_id != rid:
            raise ValidationError(
                f"execution.review_run_id ({execution.review_run_id}) != input ({rid})"
            )
        if execution.status is not WorkflowExecutionStatus.QUEUED:
            raise IllegalStateTransitionError(
                f"Execution {wid} not QUEUED: {execution.status.value}"
            )
        if review_run.status not in (ReviewRunStatus.PENDING, ReviewRunStatus.FAILED):
            raise IllegalStateTransitionError(
                f"ReviewRun {rid} not claimable: {review_run.status.value}"
            )
        uow.review_runs.claim_for_execution(pid, rid, rr_token, stale_before)
        claimed_we = uow.workflow_executions.claim_queued(
            project_id=pid,
            execution_id=wid,
            processing_token=we_token,
            worker_id=self._worker_id,
            started_at=started_at,
        )
        return self._ClaimData(
            rr_lease=ReviewExecutionLease(
                project_id=pid,
                review_run_id=rid,
                processing_token=rr_token,
            ),
            we_token=we_token,
            generation=claimed_we.checkpoint_generation,
        )

    def _atomic_dual_claim(self, pid: UUID, rid: UUID, wid: UUID) -> _ClaimData:
        rr_token = uuid4()
        we_token = uuid4()
        started_at = datetime.now(UTC)
        stale_before = datetime.now(UTC) - self._stale_timeout
        uow = self._uow_factory()
        with uow:
            result = self._claim_pending_in_uow(
                uow,
                pid,
                rid,
                wid,
                rr_token,
                we_token,
                started_at,
                stale_before,
            )
            uow.commit()
            return result

    def _invoke_and_mark(
        self,
        pid: UUID,
        rid: UUID,
        wid: UUID,
        claim: _ClaimData,
    ) -> StartWorkflowResult:
        config = build_workflow_config(pid, wid, claim.generation)
        context = WorkflowRuntimeContext(
            processing_token=claim.rr_lease.processing_token,
            project_id=pid,
            review_run_id=rid,
        )
        initial_state = ReviewWorkflowState(
            workflow_execution_id=wid,
            project_id=pid,
            review_run_id=rid,
            review_run_status=ReviewRunStatus.RUNNING.value,
            workflow_status=WorkflowExecutionStatus.RUNNING.value,
        )
        try:
            self._graph.invoke(initial_state, config=config, context=context)  # type: ignore[call-overload]
        except Exception as primary:
            self._fail_running_best_effort(pid, wid, claim.we_token, primary)
            raise

        # 检查 graph 结束后的业务状态
        state_snap = self._graph.get_state(config)
        if state_snap is None:
            self._fail_running_best_effort(
                pid, wid, claim.we_token, RuntimeError("graph.get_state returned None after invoke")
            )
            raise RuntimeError("graph.get_state returned None after invoke")
        state_values = state_snap.values if state_snap else {}
        resulting_review_status = (
            state_values.get("review_run_status") if isinstance(state_values, dict) else None
        )

        if resulting_review_status == ReviewRunStatus.COMPLETED.value:
            # Auto-complete：低/中风险路径，graph 已直接运行到 terminal
            return self._mark_completed(pid, wid, claim)
        else:
            # Human review：高风险路径，graph 在 human_review 处 interrupt
            return self._mark_awaiting_human(pid, rid, wid, claim, state_snap)

    def _mark_completed(
        self,
        pid: UUID,
        wid: UUID,
        claim: _ClaimData,
    ) -> StartWorkflowResult:
        """标记 WorkflowExecution RUNNING → COMPLETED（auto-complete 路径）。"""
        try:
            uow = self._uow_factory()
            with uow:
                uow.workflow_executions.complete_running(
                    project_id=pid,
                    execution_id=wid,
                    processing_token=claim.we_token,
                    completed_at=datetime.now(UTC),
                )
                uow.commit()
        except Exception as primary:
            self._fail_running_best_effort(pid, wid, claim.we_token, primary)
            raise

        return StartWorkflowResult(
            workflow_execution_id=wid,
            execution_status=WorkflowExecutionStatus.COMPLETED,
            review_run_status=ReviewRunStatus.COMPLETED,
            interrupt_payload=None,
            safe_error_code=None,
            checkpoint_generation=claim.generation,
        )

    def _mark_awaiting_human(
        self,
        pid: UUID,
        rid: UUID,
        wid: UUID,
        claim: _ClaimData,
        state_snap: StateSnapshot,
    ) -> StartWorkflowResult:
        """标记 WorkflowExecution RUNNING → AWAITING_HUMAN（human review 路径）。"""
        try:
            validate_interrupt_state(
                state_snap,
                project_id=pid,
                review_run_id=rid,
                workflow_execution_id=wid,
            )
        except Exception as comp_error:
            self._fail_running_best_effort(pid, wid, claim.we_token, comp_error)
            raise

        try:
            uow = self._uow_factory()
            with uow:
                uow.workflow_executions.mark_awaiting_human(
                    project_id=pid,
                    execution_id=wid,
                    processing_token=claim.we_token,
                    awaiting_human_at=datetime.now(UTC),
                )
                uow.commit()
        except Exception as primary:
            self._fail_running_best_effort(pid, wid, claim.we_token, primary)
            raise

        return StartWorkflowResult(
            workflow_execution_id=wid,
            execution_status=WorkflowExecutionStatus.AWAITING_HUMAN,
            review_run_status=ReviewRunStatus.AWAITING_REVIEW,
            interrupt_payload={
                "workflow_execution_id": str(wid),
                "project_id": str(pid),
                "review_run_id": str(rid),
                "status": ReviewRunStatus.AWAITING_REVIEW.value,
            },
            safe_error_code=None,
            checkpoint_generation=claim.generation,
        )

    def _fail_running_best_effort(
        self,
        pid: UUID,
        wid: UUID,
        we_token: UUID,
        primary: Exception,
    ) -> None:
        """Best-effort fail_running。成功 → 重抛 primary；失败 → 链式抛出。"""
        try:
            uow = self._uow_factory()
            with uow:
                uow.workflow_executions.fail_running(
                    project_id=pid,
                    execution_id=wid,
                    processing_token=we_token,
                    error_code=ERROR_CODE_GRAPH_FAILED,
                    error_message=_SAFE_MSG_GRAPH_FAILED,
                )
                uow.commit()
            raise primary
        except Exception as comp_error:
            if comp_error is primary:
                raise
            raise comp_error from primary

    def _build_claim(
        self,
        uow: UnitOfWork,
        execution: ReviewWorkflowExecution,
        sync_token: UUID,
        decision_id: UUID | None = None,
    ) -> CheckpointSyncClaim:
        review_run = uow.review_runs.get_by_id(execution.project_id, execution.review_run_id)
        review_run_status = review_run.status if review_run else None
        decision = None
        if decision_id is not None:
            decision = uow.review_decisions.get_by_id(execution.project_id, decision_id)
        elif execution.review_run_id is not None:
            decision = uow.review_decisions.get_for_review_run(
                execution.project_id, execution.review_run_id
            )
        if decision is not None:
            action = CheckpointRecoveryAction.ENSURE_TERMINAL
        elif execution.status is WorkflowExecutionStatus.COMPLETED:
            action = CheckpointRecoveryAction.REBUILD_TERMINAL
        else:
            action = CheckpointRecoveryAction.REBUILD_AND_INTERRUPT
        claim = CheckpointSyncClaim(
            workflow_execution_id=execution.id,
            project_id=execution.project_id,
            review_run_id=execution.review_run_id,
            checkpoint_generation=execution.checkpoint_generation,
            sync_token=sync_token,
            sync_worker_id=self._worker_id,
            expected_execution_status=execution.status,
            action=action,
            decision_id=decision.id if decision else None,
            review_run_status=review_run_status,
            workflow_status=execution.status.value,
        )
        uow.commit()
        return claim
