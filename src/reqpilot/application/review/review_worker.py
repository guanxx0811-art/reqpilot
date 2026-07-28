"""P5-B4-I5 ReviewWorkflowWorker — 独立同步 Worker。"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from threading import Event, Thread
from uuid import UUID

from sqlalchemy import exc as sa_exc

from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.application.review.review_workflow_recovery_service import (
    ReviewWorkflowRecoveryService,
)
from reqpilot.application.review.review_workflow_service import (
    ClaimNextOutcome,
    ClaimNextResult,
    ReviewWorkflowService,
)
from reqpilot.domain.enums import ReviewRunStatus
from reqpilot.domain.errors import (
    IllegalStateTransitionError,
    StaleProcessingConflictError,
)
from reqpilot.domain.reviews.workflow_execution import WorkflowExecutionStatus


class WorkerCycleOutcome(StrEnum):
    CHECKPOINT_SYNCED = "checkpoint_synced"
    EXECUTION_COMPLETED = "execution_completed"
    EXECUTION_RECONCILED = "execution_reconciled"
    NO_WORK = "no_work"
    RETRYABLE_FAILURE = "retryable_failure"
    OWNERSHIP_LOST = "ownership_lost"


@dataclass(frozen=True, slots=True)
class WorkerCycleResult:
    outcome: WorkerCycleOutcome
    execution_id: UUID | None = None
    project_id: UUID | None = None
    error_code: str | None = None


SAFE_ERROR_SYNC_FAILED = "sync_recovery_failed"
SAFE_ERROR_SYNC_NOT_CLAIMED = "sync_not_claimed"


class ReviewWorkflowWorker:
    def __init__(
        self,
        *,
        workflow_service: ReviewWorkflowService,
        recovery_service: ReviewWorkflowRecoveryService,
        uow_factory: Callable[[], UnitOfWork],
        worker_id: str,
        poll_interval: float = 10.0,
        max_idle_backoff: float = 60.0,
        heartbeat_interval: float = 30.0,
        heartbeat_failure_threshold: int = 3,
    ) -> None:
        self._svc = workflow_service
        self._recovery = recovery_service
        self._uow_factory = uow_factory
        self._worker_id = worker_id
        self._poll_interval = poll_interval
        self._max_idle_backoff = max_idle_backoff
        self._heartbeat_interval = heartbeat_interval
        self._hb_failure_threshold = heartbeat_failure_threshold

        self._stop_event = Event()
        self._ownership_lost_event = Event()
        self._stop_hb_event = Event()
        self._healthy = True
        self._hb_failure_count = 0
        self._heartbeat_thread: Thread | None = None
        self._current_claim: ClaimNextResult | None = None
        self._idle_count = 0
        self._hb_error: Exception | None = None

    @property
    def healthy(self) -> bool:
        return self._healthy

    # ── run_forever ──

    def run_forever(self) -> None:
        self._idle_count = 0
        while not self._stop_event.is_set():
            result = self.run_once()
            if result.outcome in (WorkerCycleOutcome.NO_WORK, WorkerCycleOutcome.RETRYABLE_FAILURE):
                self._idle_count += 1
                delay = min(
                    self._poll_interval * (2 ** (self._idle_count - 1)),
                    self._max_idle_backoff,
                )
                self._stop_event.wait(delay)
            else:
                self._idle_count = 0

    def stop(self) -> None:
        self._stop_event.set()

    # ── run_once ──

    def run_once(self) -> WorkerCycleResult:
        if not self._healthy:
            return WorkerCycleResult(outcome=WorkerCycleOutcome.NO_WORK)

        # 1. checkpoint sync first
        sync_claim = self._svc.claim_next_checkpoint_sync()
        if sync_claim is not None:
            synced = self._recovery.recover_checkpoint(sync_claim)
            if synced:
                return WorkerCycleResult(
                    outcome=WorkerCycleOutcome.CHECKPOINT_SYNCED,
                    execution_id=sync_claim.workflow_execution_id,
                    project_id=sync_claim.project_id,
                )
            return WorkerCycleResult(
                outcome=WorkerCycleOutcome.RETRYABLE_FAILURE,
                execution_id=sync_claim.workflow_execution_id,
                project_id=sync_claim.project_id,
                error_code=SAFE_ERROR_SYNC_FAILED,
            )

        # 2. claim next queued
        claim = self._svc.claim_next_execution()
        if claim.outcome is ClaimNextOutcome.EMPTY:
            stale_claim = self._recovery.claim_next_stale_execution()
            if stale_claim is None:
                return WorkerCycleResult(outcome=WorkerCycleOutcome.NO_WORK)
            claim = stale_claim

        pid = claim.project_id
        wid = claim.execution_id
        if pid is None or wid is None:
            return WorkerCycleResult(outcome=WorkerCycleOutcome.NO_WORK)

        # 3. RECONCILED → directed sync only
        if claim.outcome is ClaimNextOutcome.RECONCILED:
            return self._sync_and_report(pid, wid, WorkerCycleOutcome.EXECUTION_RECONCILED)

        # 4. CLAIMED → heartbeat + graph
        if claim.outcome is ClaimNextOutcome.CLAIMED:
            return self._run_claimed_execution(claim)

        return WorkerCycleResult(outcome=WorkerCycleOutcome.NO_WORK)

    # ── sync helper ──

    def _sync_and_report(
        self,
        pid: UUID,
        wid: UUID,
        success_outcome: WorkerCycleOutcome,
    ) -> WorkerCycleResult:
        sync2 = self._svc.claim_checkpoint_sync_for_execution(
            project_id=pid,
            workflow_execution_id=wid,
        )
        if sync2 is None:
            return WorkerCycleResult(outcome=success_outcome, execution_id=wid, project_id=pid)
        if self._recovery.recover_checkpoint(sync2):
            return WorkerCycleResult(outcome=success_outcome, execution_id=wid, project_id=pid)
        return WorkerCycleResult(
            outcome=WorkerCycleOutcome.RETRYABLE_FAILURE,
            execution_id=wid,
            project_id=pid,
            error_code=SAFE_ERROR_SYNC_FAILED,
        )

    # ── heartbeat ──

    def _run_claimed_execution(self, claim: ClaimNextResult) -> WorkerCycleResult:
        pid = claim.project_id
        wid = claim.execution_id
        if pid is None or wid is None:
            return WorkerCycleResult(outcome=WorkerCycleOutcome.NO_WORK)

        self._ownership_lost_event.clear()
        self._stop_hb_event.clear()
        self._hb_failure_count = 0
        self._hb_error = None
        self._current_claim = claim
        self._heartbeat_thread = Thread(target=self._heartbeat_loop, daemon=False, name=f"hb-{wid}")
        self._heartbeat_thread.start()

        try:
            self._svc.execute_claimed_workflow(claim)
        finally:
            self._stop_heartbeat()

        if self._hb_error is not None:
            raise self._hb_error

        if self._ownership_lost_event.is_set():
            return WorkerCycleResult(
                outcome=WorkerCycleOutcome.OWNERSHIP_LOST,
                execution_id=wid,
                project_id=pid,
                error_code="ownership_lost_during_execution",
            )

        return self._sync_and_report(pid, wid, WorkerCycleOutcome.EXECUTION_COMPLETED)

    def _stop_heartbeat(self) -> None:
        self._stop_hb_event.set()
        if self._heartbeat_thread is not None and self._heartbeat_thread.is_alive():
            self._heartbeat_thread.join(timeout=self._heartbeat_interval + 5)
        self._heartbeat_thread = None
        self._current_claim = None

    def _heartbeat_loop(self) -> None:
        while not self._stop_hb_event.is_set():
            self._stop_hb_event.wait(self._heartbeat_interval)
            if self._stop_hb_event.is_set():
                return
            self._heartbeat_once()

    def _heartbeat_once(self) -> None:
        claim = self._current_claim
        if claim is None:
            return
        try:
            self._svc.renew_claimed_workflow(claim)
            self._hb_failure_count = 0
        except StaleProcessingConflictError:
            self._ownership_lost_event.set()
        except IllegalStateTransitionError:
            if self._is_race_to_terminal(claim):
                self._stop_hb_event.set()
            else:
                self._hb_error = RuntimeError(
                    "IllegalStateTransition in heartbeat: "
                    "neither race-to-terminal nor ownership loss"
                )
                self._stop_hb_event.set()
                self._healthy = False
        except (
            OSError,
            ConnectionError,
            sa_exc.OperationalError,
            sa_exc.InterfaceError,
            sa_exc.DisconnectionError,
        ):
            self._hb_failure_count += 1
            if self._hb_failure_count >= self._hb_failure_threshold:
                self._healthy = False
        except Exception:
            self._hb_error = RuntimeError("Unknown heartbeat error — worker unhealthy")
            self._stop_hb_event.set()
            self._healthy = False

    def _is_race_to_terminal(self, claim: ClaimNextResult) -> bool:
        """查询当前权威状态，判断是否为正常完成竞态。"""
        pid = claim.project_id
        wid = claim.execution_id
        rid = claim.review_run_id
        if pid is None or wid is None or rid is None:
            return False
        try:
            uow = self._uow_factory()
            with uow:
                we = uow.workflow_executions.get_by_id(pid, wid)
                rr = uow.review_runs.get_by_id(pid, rid)
                uow.commit()
        except Exception:
            return False

        if we is None or rr is None:
            return False
        if (
            we.status is WorkflowExecutionStatus.AWAITING_HUMAN
            and rr.status is ReviewRunStatus.AWAITING_REVIEW
        ):
            return True
        if (
            we.status is WorkflowExecutionStatus.COMPLETED
            and rr.status is ReviewRunStatus.COMPLETED
        ):
            return True
        return False
