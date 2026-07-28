"""ReviewWorkflowWorker 集成测试——真实 PostgreSQL + PostgresSaver。"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from langgraph.checkpoint.postgres import PostgresSaver

from reqpilot.ai.graph.checkpointer_adapter import (
    normalize_postgres_dsn,
    open_postgres_checkpointer,
    setup_postgres_checkpointer,
)
from reqpilot.ai.graph.review_workflow import (
    build_review_workflow,
    build_workflow_config,
)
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


def _make_svcs(uow_factory, saver=None):
    execute_svc = _FakeExecuteSvc(uow_factory)
    apply_svc = ApplyHumanReviewDecisionService(uow_factory)
    graph = build_review_workflow(execute_review_run_service=execute_svc, checkpointer=saver)
    recovery = ReviewWorkflowRecoveryService(
        uow_factory=uow_factory,
        graph=graph,
        worker_id="w1",
    )
    wf = ReviewWorkflowService(
        uow_factory=uow_factory,
        graph=graph,
        execute_review_run_service=execute_svc,
        apply_decision_service=apply_svc,
        recovery_service=recovery,
        worker_id="w1",
    )
    return wf, recovery, graph


def _delete_thread(normalized_dsn, thread_id):
    try:
        cm = PostgresSaver.from_conn_string(normalized_dsn)
        with cm as s:
            s.delete_thread(thread_id)
    except Exception:
        pass


class TestRealPostgresSaver:
    def test_worker_saver_closed_loop(self, test_database_url, uow_factory):
        normalized = normalize_postgres_dsn(test_database_url)
        setup_postgres_checkpointer(normalized)
        pid = _seed_project(uow_factory)
        rid = _seed_rr(uow_factory, pid)
        wid = _seed_we(uow_factory, pid, rid)
        thread_id = None
        try:
            with open_postgres_checkpointer(normalized) as saver:
                wf, rec, _ = _make_svcs(uow_factory, saver)
                worker = ReviewWorkflowWorker(
                    workflow_service=wf,
                    recovery_service=rec,
                    uow_factory=uow_factory,
                    worker_id="w1",
                    heartbeat_interval=30.0,
                    heartbeat_failure_threshold=3,
                )
                result = worker.run_once()
                assert result.outcome in (
                    WorkerCycleOutcome.EXECUTION_COMPLETED,
                    WorkerCycleOutcome.CHECKPOINT_SYNCED,
                )
                with uow_factory() as uow:
                    we = uow.workflow_executions.get_by_id(pid, wid)
                    assert we is not None
                    assert we.status == WorkflowExecutionStatus.AWAITING_HUMAN
                    assert we.checkpoint_synchronized is True
                    assert we.checkpoint_sync_token is None
                    gen = we.checkpoint_generation
                    uow.commit()
                thread_id = build_workflow_config(pid, wid, gen)["configurable"]["thread_id"]
            with open_postgres_checkpointer(normalized) as saver2:
                graph2 = build_review_workflow(
                    execute_review_run_service=_FakeExecuteSvc(uow_factory), checkpointer=saver2
                )
                cfg = build_workflow_config(pid, wid, gen)
                snap = graph2.get_state(cfg)
                assert snap is not None
                assert snap.next == ("human_review",)
        finally:
            if thread_id:
                _delete_thread(normalized, thread_id)


class TestHeartbeatAtomicRollback:
    def test_renew_failure_rolls_back_both(
        self,
        uow_factory: Callable[[], SqlAlchemyUnitOfWork],
    ) -> None:
        pid = _seed_project(uow_factory)
        rid = _seed_rr(uow_factory, pid)
        wid = _seed_we(uow_factory, pid, rid)

        # claim both WE and RR
        we_token = uuid4()
        rr_token = uuid4()
        started = datetime.now(UTC)
        stale = datetime.now(UTC) - timedelta(minutes=5)
        with uow_factory() as uow:
            uow.review_runs.claim_for_execution(pid, rid, rr_token, stale)
            uow.workflow_executions.claim_queued(
                project_id=pid,
                execution_id=wid,
                processing_token=we_token,
                worker_id="w1",
                started_at=started,
            )
            uow.commit()

        # record current processing_started_at
        with uow_factory() as uow:
            we_before = uow.workflow_executions.get_by_id(pid, wid)
            rr_before = uow.review_runs.get_by_id(pid, rid)
            old_we_ts = we_before.processing_started_at
            old_rr_ts = rr_before.processing_started_at
            uow.commit()

        # now try renew in same UoW, but let WE succeed and RR fail
        try:
            uow = uow_factory()
            with uow:
                uow.workflow_executions.renew_running(pid, wid, we_token)
                # inject RR failure via wrong token
                uow.review_runs.renew_execution_lease(pid, rid, uuid4())
                uow.commit()
        except Exception:
            pass

        # both should be unchanged
        with uow_factory() as uow:
            we_after = uow.workflow_executions.get_by_id(pid, wid)
            rr_after = uow.review_runs.get_by_id(pid, rid)
            assert we_after.processing_started_at == old_we_ts
            assert rr_after.processing_started_at == old_rr_ts
            uow.commit()


class TestStaleDualTakeover:
    def test_atomic_dual_takeover_both_stale(self, uow_factory):
        pid = _seed_project(uow_factory)
        rid = _seed_rr(uow_factory, pid)
        wid = _seed_we(uow_factory, pid, rid)
        old_rr = uuid4()
        old_we = uuid4()
        stale_t = datetime.now(UTC) - timedelta(minutes=5)
        started_old = datetime.now(UTC) - timedelta(minutes=10)
        with uow_factory() as uow:
            uow.review_runs.claim_for_execution(pid, rid, old_rr, stale_t)
            uow.workflow_executions.claim_queued(
                project_id=pid,
                execution_id=wid,
                processing_token=old_we,
                worker_id="old",
                started_at=started_old,
            )
            from sqlalchemy import text

            uow._session.execute(
                text("UPDATE review_runs SET processing_started_at = :ts WHERE id = :id"),
                {"ts": started_old, "id": rid},
            )
            uow.commit()
        wf, rec, _ = _make_svcs(uow_factory)
        result = rec.claim_next_stale_execution()
        assert result is not None
        assert result.outcome == ClaimNextOutcome.CLAIMED
        assert result.execution_id == wid
        new_rr = result.rr_processing_token
        new_we = result.we_token
        assert new_rr is not None
        assert new_we is not None
        assert new_rr != old_rr
        assert new_we != old_we
        assert new_rr != new_we
        assert result.checkpoint_generation == 2
        with uow_factory() as uow:
            with pytest.raises(StaleProcessingConflictError):
                uow.review_runs.renew_execution_lease(pid, rid, old_rr)
            uow.commit()
        with uow_factory() as uow:
            with pytest.raises(StaleProcessingConflictError):
                uow.workflow_executions.renew_running(pid, wid, old_we)
            uow.commit()

    def test_atomic_rollback_second_step_fails(self, uow_factory):
        pid = _seed_project(uow_factory)
        rid = _seed_rr(uow_factory, pid)
        wid = _seed_we(uow_factory, pid, rid)
        old_rr = uuid4()
        old_we = uuid4()
        stale_t = datetime.now(UTC) - timedelta(minutes=5)
        started_old = datetime.now(UTC) - timedelta(minutes=10)
        with uow_factory() as uow:
            uow.review_runs.claim_for_execution(pid, rid, old_rr, stale_t)
            uow.workflow_executions.claim_queued(
                project_id=pid,
                execution_id=wid,
                processing_token=old_we,
                worker_id="old",
                started_at=started_old,
            )
            from sqlalchemy import text

            uow._session.execute(
                text("UPDATE review_runs SET processing_started_at = :ts WHERE id = :id"),
                {"ts": started_old, "id": rid},
            )
            uow.commit()
        rr_token = uuid4()
        try:
            uow = uow_factory()
            with uow:
                uow.review_runs.takeover_stale_running(pid, rid, rr_token, stale_t)
                raise RuntimeError("simulated WE takeover failure")
        except RuntimeError:
            pass
        with uow_factory() as uow:
            rr = uow.review_runs.get_by_id(pid, rid)
            we = uow.workflow_executions.get_by_id(pid, wid)
            assert rr is not None and we is not None
            assert rr.processing_token == old_rr
            assert we.processing_token == old_we
            uow.commit()


class TestThreadLifecycle:
    def test_hb_thread_non_daemon_joined(self, uow_factory):
        from threading import Thread

        pid = _seed_project(uow_factory)
        rid = _seed_rr(uow_factory, pid)
        wid = _seed_we(uow_factory, pid, rid)
        wf, _, _ = _make_svcs(uow_factory)
        claim = wf.claim_next_execution()
        assert claim.outcome == ClaimNextOutcome.CLAIMED

        worker = ReviewWorkflowWorker(
            workflow_service=wf,
            recovery_service=None,  # type: ignore[arg-type]
            uow_factory=uow_factory,
            worker_id="w1",
            heartbeat_interval=30.0,
            heartbeat_failure_threshold=3,
        )
        worker._stop_hb_event.clear()
        worker._current_claim = claim
        t = Thread(target=worker._heartbeat_loop, daemon=False, name=f"hb-int-{wid}")
        worker._heartbeat_thread = t
        t.start()
        assert t.is_alive()
        assert not t.daemon
        worker._stop_heartbeat()
        assert not t.is_alive()
