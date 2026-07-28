"""P5-B4-I5 ReviewWorkflowWorker — 独立同步 Worker。"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from threading import Event, Thread
from uuid import UUID

from reqpilot.application.review.review_workflow_recovery_service import (
    ReviewWorkflowRecoveryService,
)
from reqpilot.application.review.review_workflow_service import (
    ClaimNextOutcome,
    ClaimNextResult,
    ReviewWorkflowService,
)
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


class ReviewWorkflowWorker:
    def __init__(
        self,
        *,
        workflow_service: ReviewWorkflowService,
        recovery_service: ReviewWorkflowRecoveryService,
        worker_id: str,
        poll_interval: float = 10.0,
        max_idle_backoff: float = 60.0,
        heartbeat_interval: float = 30.0,
        heartbeat_failure_threshold: int = 3,
    ) -> None:
        self._svc = workflow_service
        self._recovery = recovery_service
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

    @property
    def healthy(self) -> bool:
        return self._healthy

    # ── run_forever ──

    def run_forever(self) -> None:
        backoff = 0.0
        while not self._stop_event.is_set():
            result = self.run_once()

            if result.outcome is WorkerCycleOutcome.NO_WORK:
                backoff = min(backoff + self._poll_interval, self._max_idle_backoff)
                self._stop_event.wait(backoff)
            elif result.outcome is WorkerCycleOutcome.RETRYABLE_FAILURE:
                backoff = min(backoff + self._poll_interval, self._max_idle_backoff)
                self._stop_event.wait(backoff)
            else:
                backoff = 0.0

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
                error_code="sync_recovery_failed",
            )

        # 2. claim next queued
        claim = self._svc.claim_next_execution()
        if claim.outcome is ClaimNextOutcome.EMPTY:
            # 3. stale takeover
            stale_claim = self._recovery.claim_next_stale_execution()
            if stale_claim is None:
                return WorkerCycleResult(outcome=WorkerCycleOutcome.NO_WORK)
            claim = stale_claim

        # 4. RECONCILED → directed sync only
        if claim.outcome is ClaimNextOutcome.RECONCILED:
            sync_claim2 = self._svc.claim_checkpoint_sync_for_execution(
                project_id=claim.project_id,  # type: ignore[arg-type]
                workflow_execution_id=claim.execution_id,  # type: ignore[arg-type]
            )
            if sync_claim2 is not None:
                self._recovery.recover_checkpoint(sync_claim2)
            return WorkerCycleResult(
                outcome=WorkerCycleOutcome.EXECUTION_RECONCILED,
                execution_id=claim.execution_id,
                project_id=claim.project_id,
            )

        # 5. CLAIMED → heartbeat + graph
        if claim.outcome is ClaimNextOutcome.CLAIMED:
            return self._run_claimed_execution(claim)

        return WorkerCycleResult(outcome=WorkerCycleOutcome.NO_WORK)

    # ── heartbeat ──

    def _run_claimed_execution(self, claim: ClaimNextResult) -> WorkerCycleResult:
        self._ownership_lost_event.clear()
        self._hb_failure_count = 0
        self._current_claim = claim
        self._heartbeat_thread = Thread(
            target=self._heartbeat_loop, daemon=False, name=f"hb-{claim.execution_id}"
        )
        self._heartbeat_thread.start()

        try:
            self._svc.execute_claimed_workflow(claim)
        finally:
            self._stop_heartbeat()

        if self._ownership_lost_event.is_set():
            return WorkerCycleResult(
                outcome=WorkerCycleOutcome.OWNERSHIP_LOST,
                execution_id=claim.execution_id,
                project_id=claim.project_id,
                error_code="ownership_lost_during_execution",
            )

        # directed checkpoint sync after graph success
        sync_claim = self._svc.claim_checkpoint_sync_for_execution(
            project_id=claim.project_id,  # type: ignore[arg-type]
            workflow_execution_id=claim.execution_id,  # type: ignore[arg-type]
        )
        if sync_claim is not None:
            self._recovery.recover_checkpoint(sync_claim)

        return WorkerCycleResult(
            outcome=WorkerCycleOutcome.EXECUTION_COMPLETED,
            execution_id=claim.execution_id,
            project_id=claim.project_id,
        )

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
            if claim.resulting_status == WorkflowExecutionStatus.RUNNING:
                raise
            self._ownership_lost_event.set()
        except Exception:
            self._hb_failure_count += 1
            if self._hb_failure_count >= self._hb_failure_threshold:
                self._healthy = False
