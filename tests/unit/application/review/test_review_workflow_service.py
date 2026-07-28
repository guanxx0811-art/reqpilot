"""ReviewWorkflowService 单元测试——fake repos + fake graph。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from reqpilot.application.review.review_workflow_service import (
    ReviewWorkflowService,
    StartWorkflowInput,
)
from reqpilot.domain.enums import ReviewRunStatus
from reqpilot.domain.errors import (
    IllegalStateTransitionError,
    NotFoundError,
)
from reqpilot.domain.reviews.workflow_execution import (
    ReviewWorkflowExecution,
    WorkflowExecutionStatus,
)


class _FakeWERepo:
    def __init__(self, events: list[str]):
        self.events = events
        self._store: dict[UUID, ReviewWorkflowExecution] = {}
        self._claim_err: Exception | None = None
        self._mark_err: Exception | None = None
        self._fail_err: Exception | None = None

    def add(self, e: ReviewWorkflowExecution) -> None:
        self._store[e.id] = e

    def get_by_id(self, pid: UUID, eid: UUID) -> ReviewWorkflowExecution | None:
        w = self._store.get(eid)
        if w is None or w.project_id != pid:
            return None
        return w

    def claim_queued(self, project_id, execution_id, processing_token, worker_id, started_at):
        self.events.append("claim_queued")
        if self._claim_err:
            raise self._claim_err
        w = self._store[execution_id]
        if w.status is not WorkflowExecutionStatus.QUEUED:
            raise IllegalStateTransitionError("not QUEUED")
        updated = ReviewWorkflowExecution(
            id=w.id,
            project_id=w.project_id,
            review_run_id=w.review_run_id,
            request_id=w.request_id,
            attempt_number=w.attempt_number,
            status=WorkflowExecutionStatus.RUNNING,
            processing_token=processing_token,
            processing_started_at=started_at,
            worker_id=worker_id,
            started_at=started_at,
            checkpoint_generation=w.checkpoint_generation + 1,
            requested_at=w.requested_at,
            available_at=w.available_at,
            awaiting_human_at=None,
            completed_at=None,
            last_error_code=None,
            last_error_message=None,
            checkpoint_synchronized=False,
            checkpoint_synced_at=None,
            checkpoint_sync_error_code=None,
            checkpoint_sync_token=None,
            checkpoint_sync_started_at=None,
            checkpoint_sync_worker_id=None,
            created_at=w.created_at,
            updated_at=datetime.now(UTC),
        )
        self._store[execution_id] = updated
        return updated

    def mark_awaiting_human(self, project_id, execution_id, processing_token, awaiting_human_at):
        self.events.append("mark_awaiting_human")
        if self._mark_err:
            raise self._mark_err
        return self._store[execution_id]

    def fail_running(self, project_id, execution_id, processing_token, error_code, error_message):
        self.events.append("fail_running")
        if self._fail_err:
            raise self._fail_err
        return self._store.get(execution_id)


class _FakeRRRepo:
    def __init__(self, events: list[str]):
        self.events = events
        self._runs: dict[UUID, object] = {}
        self._claim_err: Exception | None = None

    def add(self, run: object) -> None:
        self._runs[run.id] = run

    def get_by_id(self, pid: UUID, rid: UUID) -> object | None:
        r = self._runs.get(rid)
        if r is not None and r.project_id != pid:
            return None
        return r

    def claim_for_execution(self, pid, rid, token, stale_before):
        self.events.append("rr_claim")
        if self._claim_err:
            raise self._claim_err


class _FakeUoW:
    def __init__(self, we: _FakeWERepo, rr: _FakeRRRepo, events: list[str]):
        self.workflow_executions = we
        self.review_runs = rr
        self._events = events

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def commit(self):
        self._events.append("uow_commit")


class _FakeUoWFactory:
    def __init__(self):
        self.events: list[str] = []
        self.we = _FakeWERepo(self.events)
        self.rr = _FakeRRRepo(self.events)

    def __call__(self):
        return _FakeUoW(self.we, self.rr, self.events)


@dataclass
class _FakeInterrupt:
    value: dict


@dataclass
class _FakeStateSnapshot:
    values: dict
    next: tuple
    interrupts: tuple = ()

    @classmethod
    def make_interrupt(cls, pid, rid, wid):
        return cls(
            values={
                "workflow_execution_id": wid,
                "project_id": pid,
                "review_run_id": rid,
                "review_run_status": ReviewRunStatus.AWAITING_REVIEW.value,
                "workflow_status": WorkflowExecutionStatus.AWAITING_HUMAN.value,
            },
            next=("human_review",),
            interrupts=(
                _FakeInterrupt(
                    value={
                        "workflow_execution_id": str(wid),
                        "project_id": str(pid),
                        "review_run_id": str(rid),
                        "status": ReviewRunStatus.AWAITING_REVIEW.value,
                    }
                ),
            ),
        )


class _FakeGraph:
    def __init__(self, pid=None, rid=None, wid=None):
        self.invoke_calls: list[dict] = []
        self._err: Exception | None = None
        self._pid = pid or uuid4()
        self._rid = rid or uuid4()
        self._wid = wid or uuid4()

    def invoke(self, state_or_cmd, *, config=None, context=None):
        self.invoke_calls.append({"config": config})
        if self._err:
            raise self._err
        return {"review_run_status": "awaiting_review"}

    def get_state(self, config):
        return _FakeStateSnapshot.make_interrupt(self._pid, self._rid, self._wid)


class _FakeExecuteSvc:
    pass


class _FakeApplyDecisionSvc:
    def __init__(self):
        self.calls: list[dict] = []

    def __call__(self, inp):
        from reqpilot.application.review.apply_human_review_decision import (
            ApplyHumanReviewDecisionResult,
        )

        self.calls.append({"submission_id": inp.submission_id})
        return ApplyHumanReviewDecisionResult(
            decision_id=uuid4(),
            project_id=inp.project_id,
            review_run_id=inp.review_run_id,
            workflow_execution_id=inp.workflow_execution_id,
            submission_id=inp.submission_id,
            decision=inp.decision,
            idempotent=False,
        )


class _FakeRecoverySvc:
    def __init__(self):
        self.recover_calls: list[object] = []
        self._recover_ok = True

    def recover_checkpoint(self, claim):
        self.recover_calls.append(claim)
        return self._recover_ok


def _make_queued_we(pid, rid, wid=None):
    return ReviewWorkflowExecution(
        id=wid or uuid4(),
        project_id=pid,
        review_run_id=rid,
        request_id=uuid4(),
        attempt_number=1,
        status=WorkflowExecutionStatus.QUEUED,
        processing_token=None,
        processing_started_at=None,
        worker_id=None,
        requested_at=datetime.now(UTC),
        available_at=datetime.now(UTC),
        started_at=None,
        awaiting_human_at=None,
        completed_at=None,
        last_error_code=None,
        last_error_message=None,
        checkpoint_generation=0,
        checkpoint_synchronized=False,
        checkpoint_synced_at=None,
        checkpoint_sync_error_code=None,
        checkpoint_sync_token=None,
        checkpoint_sync_started_at=None,
        checkpoint_sync_worker_id=None,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )


@dataclass
class _DummyRR:
    project_id: UUID
    id: UUID
    status: ReviewRunStatus = ReviewRunStatus.PENDING


class TestAtomicDualClaim:
    def test_both_claimed_same_uow(self) -> None:
        pid, rid, wid = uuid4(), uuid4(), uuid4()
        uowf = _FakeUoWFactory()
        uowf.we.add(_make_queued_we(pid, rid, wid))
        uowf.rr.add(_DummyRR(pid, rid, ReviewRunStatus.PENDING))
        graph = _FakeGraph(pid, rid, wid)
        svc = ReviewWorkflowService(
            uow_factory=uowf,
            graph=graph,
            execute_review_run_service=_FakeExecuteSvc(),
            apply_decision_service=_FakeApplyDecisionSvc(),
            recovery_service=_FakeRecoverySvc(),
            worker_id="w1",
        )
        result = svc.start_workflow(StartWorkflowInput(pid, rid, wid))
        assert result.execution_status == WorkflowExecutionStatus.AWAITING_HUMAN
        assert result.checkpoint_generation == 1
        assert "claim_queued" in uowf.events
        assert "rr_claim" in uowf.events

    def test_rr_claim_failure_rolls_back_we(self) -> None:
        pid, rid, wid = uuid4(), uuid4(), uuid4()
        uowf = _FakeUoWFactory()
        uowf.we.add(_make_queued_we(pid, rid, wid))
        uowf.rr.add(_DummyRR(pid, rid, ReviewRunStatus.AWAITING_REVIEW))
        uowf.rr._claim_err = IllegalStateTransitionError("not claimable")
        svc = ReviewWorkflowService(
            uow_factory=uowf,
            graph=_FakeGraph(),
            execute_review_run_service=_FakeExecuteSvc(),
            apply_decision_service=_FakeApplyDecisionSvc(),
            recovery_service=_FakeRecoverySvc(),
            worker_id="w1",
        )
        with pytest.raises(IllegalStateTransitionError):
            svc.start_workflow(StartWorkflowInput(pid, rid, wid))
        we = uowf.we._store[wid]
        assert we.status == WorkflowExecutionStatus.QUEUED

    def test_we_not_queued_raises(self) -> None:
        pid, rid, wid = uuid4(), uuid4(), uuid4()
        running = ReviewWorkflowExecution(
            id=wid,
            project_id=pid,
            review_run_id=rid,
            request_id=uuid4(),
            attempt_number=1,
            status=WorkflowExecutionStatus.RUNNING,
            processing_token=uuid4(),
            processing_started_at=datetime.now(UTC),
            worker_id="w",
            started_at=datetime.now(UTC),
            requested_at=datetime.now(UTC),
            available_at=datetime.now(UTC),
            awaiting_human_at=None,
            completed_at=None,
            last_error_code=None,
            last_error_message=None,
            checkpoint_generation=1,
            checkpoint_synchronized=False,
            checkpoint_synced_at=None,
            checkpoint_sync_error_code=None,
            checkpoint_sync_token=None,
            checkpoint_sync_started_at=None,
            checkpoint_sync_worker_id=None,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        uowf = _FakeUoWFactory()
        uowf.we.add(running)
        uowf.rr.add(_DummyRR(pid, rid, ReviewRunStatus.PENDING))
        svc = ReviewWorkflowService(
            uow_factory=uowf,
            graph=_FakeGraph(),
            execute_review_run_service=_FakeExecuteSvc(),
            apply_decision_service=_FakeApplyDecisionSvc(),
            recovery_service=_FakeRecoverySvc(),
            worker_id="w1",
        )
        with pytest.raises(IllegalStateTransitionError):
            svc.start_workflow(StartWorkflowInput(pid, rid, wid))

    def test_generation_0_to_1(self) -> None:
        pid, rid, wid = uuid4(), uuid4(), uuid4()
        uowf = _FakeUoWFactory()
        we = _make_queued_we(pid, rid, wid)
        assert we.checkpoint_generation == 0
        uowf.we.add(we)
        uowf.rr.add(_DummyRR(pid, rid, ReviewRunStatus.PENDING))
        graph = _FakeGraph(pid, rid, wid)
        svc = ReviewWorkflowService(
            uow_factory=uowf,
            graph=graph,
            execute_review_run_service=_FakeExecuteSvc(),
            apply_decision_service=_FakeApplyDecisionSvc(),
            recovery_service=_FakeRecoverySvc(),
            worker_id="w1",
        )
        result = svc.start_workflow(StartWorkflowInput(pid, rid, wid))
        assert result.checkpoint_generation == 1

    def test_graph_failure_triggers_fail_running(self) -> None:
        pid, rid, wid = uuid4(), uuid4(), uuid4()
        uowf = _FakeUoWFactory()
        uowf.we.add(_make_queued_we(pid, rid, wid))
        uowf.rr.add(_DummyRR(pid, rid, ReviewRunStatus.PENDING))
        graph = _FakeGraph()
        graph._err = RuntimeError("boom")
        svc = ReviewWorkflowService(
            uow_factory=uowf,
            graph=graph,
            execute_review_run_service=_FakeExecuteSvc(),
            apply_decision_service=_FakeApplyDecisionSvc(),
            recovery_service=_FakeRecoverySvc(),
            worker_id="w1",
        )
        with pytest.raises(RuntimeError, match="boom"):
            svc.start_workflow(StartWorkflowInput(pid, rid, wid))

    def test_bad_graph_state_rejected(self) -> None:
        """graph interrupt state 不匹配 → start_workflow 拒绝标记 AWAITING_HUMAN。"""
        pid, rid, wid = uuid4(), uuid4(), uuid4()
        uowf = _FakeUoWFactory()
        uowf.we.add(_make_queued_we(pid, rid, wid))
        uowf.rr.add(_DummyRR(pid, rid, ReviewRunStatus.PENDING))
        graph = _FakeGraph()  # pid/rid/wid don't match the test values
        svc = ReviewWorkflowService(
            uow_factory=uowf,
            graph=graph,
            execute_review_run_service=_FakeExecuteSvc(),
            apply_decision_service=_FakeApplyDecisionSvc(),
            recovery_service=_FakeRecoverySvc(),
            worker_id="w1",
        )
        with pytest.raises(RuntimeError, match="mismatch"):
            svc.start_workflow(StartWorkflowInput(pid, rid, wid))
        # WE 被 fail
        assert "fail_running" in uowf.events
        assert "mark_awaiting_human" not in uowf.events


class TestProjectIsolation:
    def test_cross_project_we_not_found(self) -> None:
        pid_a, pid_b = uuid4(), uuid4()
        rid, wid = uuid4(), uuid4()
        uowf = _FakeUoWFactory()
        uowf.we.add(_make_queued_we(pid_a, rid, wid))
        uowf.rr.add(_DummyRR(pid_a, rid, ReviewRunStatus.PENDING))
        svc = ReviewWorkflowService(
            uow_factory=uowf,
            graph=_FakeGraph(),
            execute_review_run_service=_FakeExecuteSvc(),
            apply_decision_service=_FakeApplyDecisionSvc(),
            recovery_service=_FakeRecoverySvc(),
            worker_id="w1",
        )
        with pytest.raises(NotFoundError):
            svc.start_workflow(StartWorkflowInput(pid_b, rid, wid))
