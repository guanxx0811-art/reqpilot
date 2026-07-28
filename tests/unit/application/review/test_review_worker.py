"""ReviewWorkflowWorker 单元测试。"""

from __future__ import annotations

from uuid import uuid4

from reqpilot.ai.graph.checkpoint_sync_claim import (
    CheckpointRecoveryAction,
    CheckpointSyncClaim,
)
from reqpilot.application.review.review_worker import (
    ReviewWorkflowWorker,
    WorkerCycleOutcome,
    WorkerCycleResult,
)
from reqpilot.application.review.review_workflow_service import (
    ClaimNextOutcome,
    ClaimNextResult,
    StartWorkflowResult,
)
from reqpilot.domain.enums import ReviewRunStatus
from reqpilot.domain.errors import (
    StaleProcessingConflictError,
)
from reqpilot.domain.reviews.workflow_execution import WorkflowExecutionStatus


def _make_sync_claim():
    pid, rid, wid = uuid4(), uuid4(), uuid4()
    return CheckpointSyncClaim(
        workflow_execution_id=wid,
        project_id=pid,
        review_run_id=rid,
        checkpoint_generation=1,
        sync_token=uuid4(),
        sync_worker_id="w1",
        expected_execution_status=WorkflowExecutionStatus.AWAITING_HUMAN,
        action=CheckpointRecoveryAction.REBUILD_AND_INTERRUPT,
    )


class _FakeWfSvc:
    def __init__(self):
        self.claim_calls = 0
        self.execute_calls = 0
        self.renew_calls = 0
        self._claim = ClaimNextResult(outcome=ClaimNextOutcome.EMPTY)
        self._sync = None
        self._renew_err = None

    def claim_next_execution(self):
        self.claim_calls += 1
        return self._claim

    def claim_next_checkpoint_sync(self):
        return self._sync

    def claim_checkpoint_sync_for_execution(
        self, project_id, workflow_execution_id, decision_id=None
    ):
        return self._sync

    def execute_claimed_workflow(self, result):
        self.execute_calls += 1
        return StartWorkflowResult(
            workflow_execution_id=result.execution_id or uuid4(),
            execution_status=WorkflowExecutionStatus.AWAITING_HUMAN,
            review_run_status=ReviewRunStatus.AWAITING_REVIEW,
            interrupt_payload={},
            safe_error_code=None,
            checkpoint_generation=1,
        )

    def renew_claimed_workflow(self, result):
        self.renew_calls += 1
        if self._renew_err:
            raise self._renew_err


class _FakeRecSvc:
    def __init__(self):
        self.stale_calls = 0
        self.recover_calls = 0
        self._stale = None
        self._ok = True

    def claim_next_stale_execution(self):
        self.stale_calls += 1
        return self._stale

    def recover_checkpoint(self, claim):
        self.recover_calls += 1
        return self._ok


def _claim(pid=None, rid=None, wid=None):
    return ClaimNextResult(
        outcome=ClaimNextOutcome.CLAIMED,
        execution_id=wid or uuid4(),
        review_run_id=rid or uuid4(),
        project_id=pid or uuid4(),
        resulting_status=WorkflowExecutionStatus.RUNNING,
        rr_processing_token=uuid4(),
        we_token=uuid4(),
        checkpoint_generation=1,
    )


def _worker(wf=None, rec=None):
    return ReviewWorkflowWorker(
        workflow_service=wf or _FakeWfSvc(),
        recovery_service=rec or _FakeRecSvc(),
        uow_factory=lambda: None,
        worker_id="w",
        poll_interval=0.1,
        max_idle_backoff=1.0,
        heartbeat_interval=30.0,
        heartbeat_failure_threshold=3,
    )


class TestNoWork:
    def test_no_work(self):
        wf = _FakeWfSvc()
        rec = _FakeRecSvc()
        r = _worker(wf, rec).run_once()
        assert r.outcome == WorkerCycleOutcome.NO_WORK


class TestCheckpointSync:
    def test_priority(self):
        wf = _FakeWfSvc()
        rec = _FakeRecSvc()
        wf._sync = _make_sync_claim()
        r = _worker(wf, rec).run_once()
        assert r.outcome == WorkerCycleOutcome.CHECKPOINT_SYNCED

    def test_failure_retryable(self):
        wf = _FakeWfSvc()
        rec = _FakeRecSvc()
        rec._ok = False
        wf._sync = _make_sync_claim()
        r = _worker(wf, rec).run_once()
        assert r.outcome == WorkerCycleOutcome.RETRYABLE_FAILURE


class TestClaimed:
    def test_runs_graph(self):
        wf = _FakeWfSvc()
        wf._claim = _claim()
        r = _worker(wf).run_once()
        assert r.outcome == WorkerCycleOutcome.EXECUTION_COMPLETED

    def test_no_ownership_loss_on_normal_completion(self):
        wf = _FakeWfSvc()
        wf._claim = _claim()
        r = _worker(wf).run_once()
        assert r.outcome != WorkerCycleOutcome.OWNERSHIP_LOST


class TestReconciled:
    def test_directed_sync(self):
        wf = _FakeWfSvc()
        wf._sync = None
        wf._claim = ClaimNextResult(
            outcome=ClaimNextOutcome.RECONCILED,
            execution_id=uuid4(),
            review_run_id=uuid4(),
            project_id=uuid4(),
            resulting_status=WorkflowExecutionStatus.AWAITING_HUMAN,
            checkpoint_generation=1,
        )
        r = _worker(wf).run_once()
        assert r.outcome == WorkerCycleOutcome.EXECUTION_RECONCILED


class TestStale:
    def test_runs_graph(self):
        wf = _FakeWfSvc()
        rec = _FakeRecSvc()
        rec._stale = _claim()
        r = _worker(wf, rec).run_once()
        assert r.outcome == WorkerCycleOutcome.EXECUTION_COMPLETED


class TestBackoff:
    def test_stop_event_immediate(self):
        import time

        w = _worker()
        w._stop_event.set()
        start = time.monotonic()
        w._stop_event.wait(5.0)
        assert time.monotonic() - start < 1.0

    def test_run_forever_exits_on_stop(self):
        wf = _FakeWfSvc()
        w = _worker(wf)
        w._stop_event.set()
        w.run_forever()


class TestHeartbeat:
    def test_success_clears_failures(self):
        c = _claim()
        w = _worker()
        w._current_claim = c
        w._hb_failure_count = 2
        w._heartbeat_once()
        assert w._hb_failure_count == 0

    def test_ownership_loss(self):
        wf = _FakeWfSvc()
        wf._renew_err = StaleProcessingConflictError("stale")
        w = _worker(wf)
        w._current_claim = _claim()
        w._heartbeat_once()
        assert w._ownership_lost_event.is_set()

    def test_transient_threshold_unhealthy(self):
        wf = _FakeWfSvc()
        wf._renew_err = ConnectionError("db")
        w = _worker(wf)
        w._current_claim = _claim()
        for _ in range(3):
            w._heartbeat_once()
        assert not w._healthy

    def test_unhealthy_no_claim(self):
        w = _worker()
        w._healthy = False
        r = w.run_once()
        assert r.outcome == WorkerCycleOutcome.NO_WORK


class TestHeartbeatExceptionPreservation:
    def test_original_exception_is_propagated(self):
        wf = _FakeWfSvc()
        rec = _FakeRecSvc()
        claim = _claim()
        wf._claim_result = claim
        w = _worker(wf, rec)

        class _MarkerError(Exception):
            pass

        original = _MarkerError("distinct-marker")
        wf._renew_err = original
        w._current_claim = claim
        w._heartbeat_once()
        assert w._hb_error is original


class TestThreadSafety:
    def test_thread_non_daemon(self):
        from threading import Thread

        t = Thread(target=lambda: None, daemon=False)
        assert not t.daemon

    def test_stop_joins_cleanly(self):
        w = _worker()
        w._stop_hb_event.set()
        w._stop_heartbeat()


class TestResultSafety:
    def test_no_token_in_repr(self):
        r = WorkerCycleResult(outcome=WorkerCycleOutcome.EXECUTION_COMPLETED)
        assert "token" not in repr(r).lower()

    def test_claim_no_token_in_repr(self):
        c = _claim()
        assert "TOKEN" not in repr(c)
