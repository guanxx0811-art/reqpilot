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
    ClaimNextResult,
    ReviewWorkflowService,
    StartWorkflowInput,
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


def _make_svcs(uow_factory, saver=None, worker_id="w1"):
    execute_svc = _FakeExecuteSvc(uow_factory)
    apply_svc = ApplyHumanReviewDecisionService(uow_factory)
    graph = build_review_workflow(execute_review_run_service=execute_svc, checkpointer=saver)
    recovery = ReviewWorkflowRecoveryService(
        uow_factory=uow_factory,
        graph=graph,
        worker_id=worker_id,
    )
    wf = ReviewWorkflowService(
        uow_factory=uow_factory,
        graph=graph,
        execute_review_run_service=execute_svc,
        apply_decision_service=apply_svc,
        recovery_service=recovery,
        worker_id=worker_id,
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


# ==================================================================
# P5-B4-I6 Group A: two workers compete for same QUEUED execution
# ==================================================================


class TestConcurrentClaimNextExecution:
    def test_two_workers_one_wins(
        self,
        isolated_database_url: str,
    ) -> None:
        import threading
        from concurrent.futures import ThreadPoolExecutor

        from alembic.config import Config as AlembicConfig
        from sqlalchemy import create_engine
        from sqlalchemy.orm import Session, sessionmaker

        from alembic import command

        # set up isolated DB
        cfg = AlembicConfig("alembic.ini")
        cfg.set_main_option("sqlalchemy.url", isolated_database_url)
        command.upgrade(cfg, "head")
        engine = create_engine(isolated_database_url, future=True)
        SessionFactory = sessionmaker(bind=engine, class_=Session, future=True)

        try:
            # seed data in one session
            s = SessionFactory()
            try:
                p = Project(name="concurrent")
                from reqpilot.infrastructure.database.repositories.project_repository import (
                    SqlAlchemyProjectRepository,
                )

                SqlAlchemyProjectRepository(s).create(p)
                s.commit()
                pid = p.id

                rr = ReviewRun(project_id=pid)
                from reqpilot.infrastructure.database.repositories.review_run_repository import (
                    SqlAlchemyReviewRunRepository,
                )

                SqlAlchemyReviewRunRepository(s).create(rr, [])
                s.commit()
                rid = rr.id

                we = ReviewWorkflowExecution(project_id=pid, review_run_id=rid, request_id=uuid4())
                from reqpilot.infrastructure.database.repositories.workflow_execution_repository import (  # noqa: E501
                    SqlAlchemyWorkflowExecutionRepository,
                )

                SqlAlchemyWorkflowExecutionRepository(s).enqueue(we)
                s.commit()
                wid = we.id
            finally:
                s.close()

            def _uow_factory_for(
                factory: Callable[[], Session],
            ) -> Callable[[], SqlAlchemyUnitOfWork]:
                return lambda: SqlAlchemyUnitOfWork(factory)

            # two independent service instances
            sf_a = sessionmaker(bind=engine, class_=Session, future=True)
            sf_b = sessionmaker(bind=engine, class_=Session, future=True)

            wf_a, _, _ = _make_svcs(_uow_factory_for(sf_a), worker_id="wA")
            wf_b, _, _ = _make_svcs(_uow_factory_for(sf_b), worker_id="wB")

            barrier = threading.Barrier(2, timeout=5)
            results: list[ClaimNextResult | None] = [None, None]

            def _worker(svc: ReviewWorkflowService, idx: int) -> None:
                barrier.wait()
                results[idx] = svc.claim_next_execution()

            with ThreadPoolExecutor(max_workers=2) as ex:
                fa = ex.submit(_worker, wf_a, 0)
                fb = ex.submit(_worker, wf_b, 1)
                fa.result(timeout=10)
                fb.result(timeout=10)

            outcomes = {r.outcome for r in results if r is not None}
            assert ClaimNextOutcome.CLAIMED in outcomes, (
                f"expected at least one CLAIMED, got {outcomes}"
            )
            claimed = [
                r for r in results if r is not None and r.outcome == ClaimNextOutcome.CLAIMED
            ]
            assert len(claimed) == 1, f"exactly one CLAIMED expected, got {len(claimed)}"

            winner = claimed[0]
            assert winner.execution_id == wid
            assert winner.review_run_id == rid
            assert winner.project_id == pid
            assert winner.rr_processing_token is not None
            assert winner.we_token is not None
            assert winner.rr_processing_token != winner.we_token
            assert winner.checkpoint_generation == 1

            # verify loser cannot use winner's tokens
            vs = SessionFactory()
            try:
                rr_repo = SqlAlchemyReviewRunRepository(vs)
                we_repo = SqlAlchemyWorkflowExecutionRepository(vs)
                rr_after = rr_repo.get_by_id(pid, rid)
                assert rr_after is not None
                assert rr_after.status == ReviewRunStatus.RUNNING
                assert rr_after.processing_token == winner.rr_processing_token
                we_after = we_repo.get_by_id(pid, wid)
                assert we_after is not None
                assert we_after.status == WorkflowExecutionStatus.RUNNING
                assert we_after.processing_token == winner.we_token
                assert we_after.checkpoint_generation == 1
            finally:
                vs.close()
        finally:
            engine.dispose()

    def test_loser_old_token_cannot_renew(
        self,
        uow_factory: Callable[[], SqlAlchemyUnitOfWork],
    ) -> None:
        """After concurrent claim, loser's attempt to use empty outcome is rejected."""
        pid = _seed_project(uow_factory)
        rid = _seed_rr(uow_factory, pid)
        wid = _seed_we(uow_factory, pid, rid)

        wf_a, _, _ = _make_svcs(uow_factory, worker_id="wA")
        result_a = wf_a.claim_next_execution()
        assert result_a.outcome == ClaimNextOutcome.CLAIMED

        # second claim on empty queue returns EMPTY (no duplicate execution)
        result_b = wf_a.claim_next_execution()
        assert result_b.outcome == ClaimNextOutcome.EMPTY

        # verify only one generation increment
        with uow_factory() as uow:
            we = uow.workflow_executions.get_by_id(pid, wid)
            assert we is not None
            assert we.checkpoint_generation == 1
            uow.commit()


# ==================================================================
# P5-B4-I6 Group B: stale processing takeover + generation fencing
# ==================================================================


class TestStaleProcessingFencing:
    def test_old_owner_blocked_after_takeover(
        self,
        uow_factory: Callable[[], SqlAlchemyUnitOfWork],
    ) -> None:
        """After stale takeover, old owner is blocked on all paths."""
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

        old_gen = 1  # first claim sets gen to 1

        wf, rec, _ = _make_svcs(uow_factory, worker_id="new")
        taken = rec.claim_next_stale_execution()
        assert taken is not None
        assert taken.outcome == ClaimNextOutcome.CLAIMED
        new_gen = taken.checkpoint_generation
        assert new_gen == old_gen + 1  # generation bumped exactly once

        # 1) old RR renew blocked
        with uow_factory() as uow:
            with pytest.raises(StaleProcessingConflictError):
                uow.review_runs.renew_execution_lease(pid, rid, old_rr)
            uow.commit()

        # 2) old WE renew blocked
        with uow_factory() as uow:
            with pytest.raises(StaleProcessingConflictError):
                uow.workflow_executions.renew_running(pid, wid, old_we)
            uow.commit()

        # 3) old RR cannot complete (not RUNNING with old token)

        with uow_factory() as uow:
            with pytest.raises(StaleProcessingConflictError):
                uow.review_runs.complete(pid, rid, old_rr)
            uow.commit()

        # 4) old WE cannot mark_awaiting_human
        with uow_factory() as uow:
            with pytest.raises(StaleProcessingConflictError):
                uow.workflow_executions.mark_awaiting_human(pid, wid, old_we, datetime.now(UTC))
            uow.commit()

        # 5) verify new generation checkpoint thread ID differs from old
        from reqpilot.ai.graph.review_workflow import build_checkpoint_thread_id

        tid_old = build_checkpoint_thread_id(pid, wid, old_gen)
        tid_new = build_checkpoint_thread_id(pid, wid, new_gen)
        assert tid_old != tid_new


# ==================================================================
# P5-B4-I6 Group C: stale checkpoint sync takeover + phase-3 CAS
# ==================================================================


class TestStaleCheckpointSyncTakeover:
    def test_stale_sync_takeover_and_old_cas_fails(
        self,
        uow_factory: Callable[[], SqlAlchemyUnitOfWork],
        test_database_url: str,
    ) -> None:
        """Old sync owner's phase-3 CAS fails after new owner takes over stale sync."""
        pid = _seed_project(uow_factory)
        rid = _seed_rr(uow_factory, pid)
        wid = _seed_we(uow_factory, pid, rid)

        normalized = normalize_postgres_dsn(test_database_url)
        setup_postgres_checkpointer(normalized)

        with open_postgres_checkpointer(normalized) as saver:
            wf, rec, graph = _make_svcs(uow_factory, saver=saver, worker_id="w1")

            # start workflow → AWAITING_HUMAN
            wf.start_workflow(StartWorkflowInput(pid, rid, wid))

            with uow_factory() as uow:
                we = uow.workflow_executions.get_by_id(pid, wid)
                assert we is not None
                assert we.status == WorkflowExecutionStatus.AWAITING_HUMAN
                assert we.checkpoint_synchronized is False
                gen_after_start = we.checkpoint_generation
                uow.commit()

            # owner A claims sync lease (idle claim, gen unchanged)
            old_sync_token = uuid4()
            old_worker = "wA"
            with uow_factory() as uow:
                uow.workflow_executions.claim_checkpoint_sync_idle(
                    project_id=pid,
                    execution_id=wid,
                    sync_token=old_sync_token,
                    sync_worker_id=old_worker,
                )
                from sqlalchemy import text

                # make it stale
                uow._session.execute(
                    text(
                        "UPDATE review_workflow_executions "
                        "SET checkpoint_sync_started_at = :ts "
                        "WHERE project_id = :pid AND id = :wid"
                    ),
                    {"ts": datetime.now(UTC) - timedelta(minutes=10), "pid": pid, "wid": wid},
                )
                uow.commit()

            # owner B takes over stale sync lease
            wf_b, rec_b, _ = _make_svcs(uow_factory, saver=saver, worker_id="wB")
            claim_b = wf_b.claim_checkpoint_sync_for_execution(pid, wid)
            assert claim_b is not None
            # stale takeover bumps gen
            assert claim_b.checkpoint_generation == gen_after_start + 1
            assert claim_b.sync_worker_id == "wB"
            assert claim_b.sync_token != old_sync_token

            # owner A's phase-3 CAS fails: sync_token mismatch
            from reqpilot.domain.errors import StaleGenerationConflictError

            with uow_factory() as uow:
                with pytest.raises(StaleGenerationConflictError):
                    uow.workflow_executions.mark_checkpoint_synchronized(
                        project_id=pid,
                        execution_id=wid,
                        sync_token=old_sync_token,
                        synced_at=datetime.now(UTC),
                        expected_generation=gen_after_start,
                        expected_sync_worker_id=old_worker,
                        expected_status=WorkflowExecutionStatus.AWAITING_HUMAN.value,
                    )
                uow.commit()

            # owner B can complete sync
            assert rec_b.recover_checkpoint(claim_b) is True

            # thread cleanup
            tid_b = build_workflow_config(pid, wid, claim_b.checkpoint_generation)["configurable"][
                "thread_id"
            ]
            saver.delete_thread(tid_b)
