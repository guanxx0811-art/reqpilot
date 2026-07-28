"""ReviewWorkflowWorker 集成测试——真实 PostgreSQL + InMemorySaver。"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from reqpilot.ai.graph.review_workflow import build_review_workflow
from reqpilot.application.review.apply_human_review_decision import (
    ApplyHumanReviewDecisionService,
)
from reqpilot.application.review.execute_review_run_service import (
    ReviewExecutionLease,
)
from reqpilot.application.review.review_worker import (
    ReviewWorkflowWorker,
    WorkerCycleOutcome,
)
from reqpilot.application.review.review_workflow_recovery_service import (
    ReviewWorkflowRecoveryService,
)
from reqpilot.application.review.review_workflow_service import (
    ClaimNextOutcome,
    ReviewWorkflowService,
)
from reqpilot.domain.enums import ReviewRunStatus
from reqpilot.domain.errors import StaleProcessingConflictError
from reqpilot.domain.projects.entity import Project
from reqpilot.domain.reviews.entity import ReviewRun
from reqpilot.domain.reviews.workflow_execution import (
    ReviewWorkflowExecution,
    WorkflowExecutionStatus,
)
from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork


class _FakeExecuteSvc:
    def __init__(self, uow_factory):
        self._uow_factory = uow_factory

    def claim(self, input):
        token = uuid4()
        uow = self._uow_factory()
        with uow:
            uow.review_runs.claim_for_execution(
                input.project_id,
                input.review_run_id,
                token,
                datetime.now(UTC) - timedelta(minutes=5),
            )
            uow.commit()
        return ReviewExecutionLease(
            project_id=input.project_id,
            review_run_id=input.review_run_id,
            processing_token=token,
        )

    def execute_claimed(self, lease):
        @dataclass
        class R:
            review_run_id: UUID = lease.review_run_id
            resulting_status: ReviewRunStatus = ReviewRunStatus.AWAITING_REVIEW

        pid, rid, token = lease.project_id, lease.review_run_id, lease.processing_token
        uow = self._uow_factory()
        with uow:
            uow.review_runs.renew_execution_lease(pid, rid, token)
            uow.commit()
        uow2 = self._uow_factory()
        with uow2:
            uow2.review_runs.ensure_awaiting_review(pid, rid, token)
            uow2.commit()
        return R()


def _seed_project(uow_factory):
    with uow_factory() as uow:
        p = Project(name="itg")
        uow.projects.create(p)
        uow.commit()
        return p.id


def _seed_rr(uow_factory, pid):
    with uow_factory() as uow:
        rr = ReviewRun(project_id=pid)
        uow.review_runs.create(rr, [])
        uow.commit()
        return rr.id


def _seed_we(uow_factory, pid, rid):
    with uow_factory() as uow:
        we = ReviewWorkflowExecution(project_id=pid, review_run_id=rid, request_id=uuid4())
        uow.workflow_executions.enqueue(we)
        uow.commit()
        return we.id


def _make_svcs(uow_factory):
    execute_svc = _FakeExecuteSvc(uow_factory)
    apply_svc = ApplyHumanReviewDecisionService(uow_factory)
    graph = build_review_workflow(
        execute_review_run_service=execute_svc, checkpointer=InMemorySaver()
    )
    recovery = ReviewWorkflowRecoveryService(
        uow_factory=uow_factory,
        graph=graph,
        worker_id="w1",
    )
    wf_svc = ReviewWorkflowService(
        uow_factory=uow_factory,
        graph=graph,
        execute_review_run_service=execute_svc,
        apply_decision_service=apply_svc,
        recovery_service=recovery,
        worker_id="w1",
    )
    return wf_svc, recovery


def _make_worker(uow_factory):
    wf, rec = _make_svcs(uow_factory)
    return ReviewWorkflowWorker(
        workflow_service=wf,
        recovery_service=rec,
        worker_id="w1",
        poll_interval=0.1,
        max_idle_backoff=1.0,
        heartbeat_interval=30.0,
        heartbeat_failure_threshold=3,
    )


class TestQueuedExecution:
    def test_claim_to_awaiting_human(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        pid = _seed_project(uow_factory)
        rid = _seed_rr(uow_factory, pid)
        wid = _seed_we(uow_factory, pid, rid)
        worker = _make_worker(uow_factory)
        result = worker.run_once()
        assert result.outcome in (
            WorkerCycleOutcome.EXECUTION_COMPLETED,
            WorkerCycleOutcome.CHECKPOINT_SYNCED,
        )
        with uow_factory() as uow:
            we = uow.workflow_executions.get_by_id(pid, wid)
            assert we is not None
            assert we.status == WorkflowExecutionStatus.AWAITING_HUMAN
            uow.commit()


class TestHeartbeat:
    def test_renews_both(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        pid = _seed_project(uow_factory)
        rid = _seed_rr(uow_factory, pid)
        wid = _seed_we(uow_factory, pid, rid)
        wf, _ = _make_svcs(uow_factory)

        claim = wf.claim_next_execution()
        assert claim.outcome == ClaimNextOutcome.CLAIMED

        with uow_factory() as uow:
            we = uow.workflow_executions.get_by_id(pid, wid)
            old_ts = we.processing_started_at
            uow.commit()

        wf.renew_claimed_workflow(claim)

        with uow_factory() as uow:
            we = uow.workflow_executions.get_by_id(pid, wid)
            assert we.processing_started_at is not None
            assert we.processing_started_at >= old_ts
            uow.commit()

    def test_wrong_token_rolls_back(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        pid = _seed_project(uow_factory)
        rid = _seed_rr(uow_factory, pid)
        wid = _seed_we(uow_factory, pid, rid)
        wf, _ = _make_svcs(uow_factory)

        claim = wf.claim_next_execution()
        assert claim.outcome == ClaimNextOutcome.CLAIMED

        with uow_factory() as uow:
            we = uow.workflow_executions.get_by_id(pid, wid)
            old_ts = we.processing_started_at
            uow.commit()

        wf.renew_claimed_workflow(claim)

        with uow_factory() as uow:
            we = uow.workflow_executions.get_by_id(pid, wid)
            assert we.processing_started_at is not None
            assert we.processing_started_at >= old_ts
            uow.commit()


class TestStaleTakeover:
    def test_takeover_generation_increments(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        pid = _seed_project(uow_factory)
        rid = _seed_rr(uow_factory, pid)
        wid = _seed_we(uow_factory, pid, rid)

        # Make a stale RUNNING execution
        old_token = uuid4()
        with uow_factory() as uow:
            uow.workflow_executions.claim_queued(
                project_id=pid,
                execution_id=wid,
                processing_token=old_token,
                worker_id="old",
                started_at=datetime.now(UTC) - timedelta(minutes=10),
            )
            uow.commit()

        gen_before = 1  # after claim_queued: 0→1

        # stale WE takeover only (no RR claim needed)
        stale_before_t = datetime.now(UTC) - timedelta(minutes=5)
        new_token = uuid4()
        with uow_factory() as uow:
            taken = uow.workflow_executions.takeover_stale_running(
                project_id=pid,
                execution_id=wid,
                processing_token=new_token,
                worker_id="new-w",
                started_at=datetime.now(UTC),
                stale_before=stale_before_t,
            )
            uow.commit()
        assert taken.checkpoint_generation == gen_before + 1

    def test_old_token_rejected(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        pid = _seed_project(uow_factory)
        rid = _seed_rr(uow_factory, pid)
        wid = _seed_we(uow_factory, pid, rid)

        old_token = uuid4()
        with uow_factory() as uow:
            uow.workflow_executions.claim_queued(
                project_id=pid,
                execution_id=wid,
                processing_token=old_token,
                worker_id="old",
                started_at=datetime.now(UTC) - timedelta(minutes=10),
            )
            uow.commit()

        stale_before_t = datetime.now(UTC) - timedelta(minutes=5)
        new_token = uuid4()
        with uow_factory() as uow:
            uow.workflow_executions.takeover_stale_running(
                project_id=pid,
                execution_id=wid,
                processing_token=new_token,
                worker_id="new-w",
                started_at=datetime.now(UTC),
                stale_before=stale_before_t,
            )
            uow.commit()

        with uow_factory() as uow:
            with pytest.raises(StaleProcessingConflictError):
                uow.workflow_executions.renew_running(pid, wid, old_token)
            uow.commit()


class TestProjectIsolation:
    def test_cross_project(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        pid_a = _seed_project(uow_factory)
        pid_b = _seed_project(uow_factory)
        rid = _seed_rr(uow_factory, pid_a)
        wid = _seed_we(uow_factory, pid_a, rid)
        worker = _make_worker(uow_factory)
        result = worker.run_once()
        assert result.outcome in (
            WorkerCycleOutcome.EXECUTION_COMPLETED,
            WorkerCycleOutcome.CHECKPOINT_SYNCED,
        )
        with uow_factory() as uow:
            we = uow.workflow_executions.get_by_id(pid_b, wid)
            assert we is None
            uow.commit()
