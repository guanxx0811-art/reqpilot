"""ApplyHumanReviewDecision integration tests —— 端到端原子人工审核终结。

包含：串行验收、真实并发（独立连接+Barrier）、原子回滚。
"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError

from reqpilot.application.review.apply_human_review_decision import (
    ApplyHumanReviewDecisionInput,
    ApplyHumanReviewDecisionService,
)
from reqpilot.domain.enums import ReviewRunStatus
from reqpilot.domain.errors import ConflictError, NotFoundError
from reqpilot.domain.projects.entity import Project
from reqpilot.domain.reviews.entity import ReviewRun
from reqpilot.domain.reviews.review_decision import HumanReviewDecision
from reqpilot.domain.reviews.workflow_execution import (
    ReviewWorkflowExecution,
    WorkflowExecutionStatus,
)
from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork

# ── helpers ────────────────────────────────────────────────────────────────


def _seed_project(uow: SqlAlchemyUnitOfWork) -> Project:
    p = Project(name="test-project")
    uow.projects.create(p)
    uow.commit()
    return p


def _seed_review_run(uow: SqlAlchemyUnitOfWork, pid) -> ReviewRun:
    run = ReviewRun(project_id=pid)
    uow.review_runs.create(run, [])
    uow.commit()
    return run


def _seed_awaiting_execution(uow: SqlAlchemyUnitOfWork, pid, rid) -> ReviewWorkflowExecution:
    """在活跃 UoW 内准备 AWAITING_HUMAN execution。"""
    uow._session.execute(
        text(
            "UPDATE review_runs SET status='awaiting_review', "
            "processing_token=NULL, processing_started_at=NULL "
            "WHERE project_id=:pid AND id=:rid"
        ),
        {"pid": pid, "rid": rid},
    )
    uow.commit()

    exec_model = ReviewWorkflowExecution(
        project_id=pid,
        review_run_id=rid,
        request_id=uuid4(),
    )
    created = uow.workflow_executions.enqueue(exec_model)
    uow.commit()

    uow._session.execute(
        text(
            "UPDATE review_workflow_executions "
            "SET status='awaiting_human', awaiting_human_at=now() "
            "WHERE project_id=:pid AND id=:eid"
        ),
        {"pid": pid, "eid": created.id},
    )
    uow.commit()

    return uow.workflow_executions.get_by_id(pid, created.id)


# ── serial tests ───────────────────────────────────────────────────────────


class TestApprove:
    def test_approve_atomic_transaction(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = _seed_review_run(uow, p.id)
            exec_ent = _seed_awaiting_execution(uow, p.id, run.id)

            inp = ApplyHumanReviewDecisionInput(
                project_id=p.id,
                review_run_id=run.id,
                workflow_execution_id=exec_ent.id,
                submission_id=uuid4(),
                decision=HumanReviewDecision.APPROVE,
                comment="通过",
                actor_id="reviewer-1",
            )
            svc = ApplyHumanReviewDecisionService(uow_factory)
            result = svc(inp)

            assert result.idempotent is False
            assert result.decision is HumanReviewDecision.APPROVE

            d = uow.review_decisions.get_by_id(p.id, result.decision_id)
            assert d is not None
            assert d.decision is HumanReviewDecision.APPROVE
            assert d.comment == "通过"
            assert d.actor_id == "reviewer-1"

            rr = uow.review_runs.get_by_id(p.id, run.id)
            assert rr is not None
            assert rr.status is ReviewRunStatus.COMPLETED
            assert rr.completed_at is not None

            ex = uow.workflow_executions.get_by_id(p.id, exec_ent.id)
            assert ex is not None
            assert ex.status is WorkflowExecutionStatus.COMPLETED
            assert ex.completed_at is not None
            assert ex.checkpoint_generation == 1
            assert ex.checkpoint_synchronized is False
            assert ex.checkpoint_synced_at is None
            assert ex.checkpoint_sync_error_code is None
            assert ex.checkpoint_sync_token is None
            assert ex.checkpoint_sync_started_at is None
            assert ex.checkpoint_sync_worker_id is None

    def test_reject_atomic_transaction(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = _seed_review_run(uow, p.id)
            exec_ent = _seed_awaiting_execution(uow, p.id, run.id)

            inp = ApplyHumanReviewDecisionInput(
                project_id=p.id,
                review_run_id=run.id,
                workflow_execution_id=exec_ent.id,
                submission_id=uuid4(),
                decision=HumanReviewDecision.REJECT,
            )
            svc = ApplyHumanReviewDecisionService(uow_factory)
            result = svc(inp)

            assert result.idempotent is False
            assert result.decision is HumanReviewDecision.REJECT

            rr = uow.review_runs.get_by_id(p.id, run.id)
            assert rr is not None
            assert rr.status is ReviewRunStatus.COMPLETED


class TestIdempotent:
    def test_same_submission_same_payload_idempotent(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = _seed_review_run(uow, p.id)
            exec_ent = _seed_awaiting_execution(uow, p.id, run.id)

            sid = uuid4()
            inp = ApplyHumanReviewDecisionInput(
                project_id=p.id,
                review_run_id=run.id,
                workflow_execution_id=exec_ent.id,
                submission_id=sid,
                decision=HumanReviewDecision.APPROVE,
                comment="ok",
            )
            svc = ApplyHumanReviewDecisionService(uow_factory)
            r1 = svc(inp)
            assert r1.idempotent is False

            r2 = svc(inp)
            assert r2.idempotent is True
            assert r2.decision_id == r1.decision_id

            ex = uow.workflow_executions.get_by_id(p.id, exec_ent.id)
            assert ex is not None
            assert ex.checkpoint_generation == 1

    def test_same_submission_different_payload_conflict(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = _seed_review_run(uow, p.id)
            exec_ent = _seed_awaiting_execution(uow, p.id, run.id)

            sid = uuid4()
            svc = ApplyHumanReviewDecisionService(uow_factory)
            svc(
                ApplyHumanReviewDecisionInput(
                    project_id=p.id,
                    review_run_id=run.id,
                    workflow_execution_id=exec_ent.id,
                    submission_id=sid,
                    decision=HumanReviewDecision.APPROVE,
                    comment="ok",
                )
            )

            with pytest.raises(ConflictError):
                svc(
                    ApplyHumanReviewDecisionInput(
                        project_id=p.id,
                        review_run_id=run.id,
                        workflow_execution_id=exec_ent.id,
                        submission_id=sid,
                        decision=HumanReviewDecision.REJECT,
                    )
                )


class TestBeforeDecision:
    def test_different_submission_after_decision_conflict(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = _seed_review_run(uow, p.id)
            exec_ent = _seed_awaiting_execution(uow, p.id, run.id)

            svc = ApplyHumanReviewDecisionService(uow_factory)
            svc(
                ApplyHumanReviewDecisionInput(
                    project_id=p.id,
                    review_run_id=run.id,
                    workflow_execution_id=exec_ent.id,
                    submission_id=uuid4(),
                    decision=HumanReviewDecision.APPROVE,
                )
            )

            with pytest.raises(ConflictError, match="已有 Decision"):
                svc(
                    ApplyHumanReviewDecisionInput(
                        project_id=p.id,
                        review_run_id=run.id,
                        workflow_execution_id=exec_ent.id,
                        submission_id=uuid4(),
                        decision=HumanReviewDecision.APPROVE,
                    )
                )


class TestErrorRollback:
    def test_nonexistent_execution_not_found(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)

        inp = ApplyHumanReviewDecisionInput(
            project_id=p.id,
            review_run_id=uuid4(),
            workflow_execution_id=uuid4(),
            submission_id=uuid4(),
            decision=HumanReviewDecision.APPROVE,
        )
        svc = ApplyHumanReviewDecisionService(uow_factory)
        with pytest.raises(NotFoundError):
            svc(inp)

    def test_execution_not_awaiting_human(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = _seed_review_run(uow, p.id)
            exec_model = ReviewWorkflowExecution(
                project_id=p.id,
                review_run_id=run.id,
                request_id=uuid4(),
            )
            uow.workflow_executions.enqueue(exec_model)
            uow.commit()

            inp = ApplyHumanReviewDecisionInput(
                project_id=p.id,
                review_run_id=run.id,
                workflow_execution_id=exec_model.id,
                submission_id=uuid4(),
                decision=HumanReviewDecision.APPROVE,
            )
            svc = ApplyHumanReviewDecisionService(uow_factory)
            with pytest.raises(NotFoundError):
                svc(inp)


# ── real concurrent tests ──────────────────────────────────────────────────


def _concurrent_setup(test_engine: Engine):
    """Seed data that both threads can see (independent connection + commit)."""
    conn = test_engine.connect()
    try:
        from sqlalchemy.orm import Session
        from sqlalchemy.orm import sessionmaker as sm

        factory = sm(bind=conn, class_=Session, future=True)
        uow = SqlAlchemyUnitOfWork(factory)
        uow.__enter__()
        try:
            p = _seed_project(uow)
            run = _seed_review_run(uow, p.id)
            exec_ent = _seed_awaiting_execution(uow, p.id, run.id)
            uow.commit()
            return p, run, exec_ent
        finally:
            uow.__exit__(None, None, None)
    finally:
        conn.close()


def _concurrent_cleanup(test_engine: Engine, project_id: UUID) -> None:
    """Delete all data for a specific project via independent connection.

    Must run in finally to guarantee cleanup regardless of test outcome.
    FK-safe deletion order:
    review_decisions → review_workflow_executions → review_runs → projects.
    """
    conn = test_engine.connect()
    try:
        conn.execute(
            text("DELETE FROM review_decisions WHERE project_id = :pid"),
            {"pid": project_id},
        )
        conn.execute(
            text("DELETE FROM review_workflow_executions WHERE project_id = :pid"),
            {"pid": project_id},
        )
        conn.execute(
            text("DELETE FROM review_runs WHERE project_id = :pid"),
            {"pid": project_id},
        )
        conn.execute(
            text("DELETE FROM projects WHERE id = :pid"),
            {"pid": project_id},
        )
        conn.commit()
    finally:
        conn.close()


class TestRealConcurrent:
    """真实并发：两个独立连接 + ThreadPoolExecutor + Barrier。"""

    def test_same_submission_same_payload(self, test_engine: Engine) -> None:
        """A. 相同 submission_id + 相同 payload 并发 —— 幂等收敛。"""
        p, run, exec_ent = _concurrent_setup(test_engine)
        pid = p.id
        sid = uuid4()
        initial_gen = exec_ent.checkpoint_generation

        try:
            barrier = Barrier(2, timeout=10)
            errors: list[Exception] = []

            def _worker(sub_id, decision, comment):
                conn = test_engine.connect()
                try:
                    from sqlalchemy.orm import Session
                    from sqlalchemy.orm import sessionmaker as sm

                    s_factory = sm(bind=conn, class_=Session, future=True)

                    def _mk_uow() -> SqlAlchemyUnitOfWork:
                        return SqlAlchemyUnitOfWork(s_factory)

                    svc = ApplyHumanReviewDecisionService(_mk_uow)
                    inp = ApplyHumanReviewDecisionInput(
                        project_id=pid,
                        review_run_id=run.id,
                        workflow_execution_id=exec_ent.id,
                        submission_id=sub_id,
                        decision=decision,
                        comment=comment,
                    )
                    barrier.wait(timeout=10)
                    return svc(inp)
                except Exception as e:
                    errors.append(e)
                    raise
                finally:
                    conn.close()

            with ThreadPoolExecutor(max_workers=2) as executor:
                f_a = executor.submit(_worker, sid, HumanReviewDecision.APPROVE, "ok")
                f_b = executor.submit(_worker, sid, HumanReviewDecision.APPROVE, "ok")

                results = []
                for future in as_completed([f_a, f_b], timeout=15):
                    results.append(future.result(timeout=10))

            assert not errors, f"Worker errors: {errors}"
            assert len(results) == 2

            idempotent_results = [r for r in results if r.idempotent]
            non_idempotent_results = [r for r in results if not r.idempotent]
            assert len(non_idempotent_results) == 1, "应有一个非幂等 winner"
            assert len(idempotent_results) == 1, "应有一个幂等 loser"
            assert non_idempotent_results[0].decision_id == idempotent_results[0].decision_id
            assert non_idempotent_results[0].submission_id == sid
            assert idempotent_results[0].submission_id == sid

            # 独立连接验证数据库最终状态
            conn = test_engine.connect()
            try:
                from sqlalchemy.orm import Session
                from sqlalchemy.orm import sessionmaker as sm

                s_factory = sm(bind=conn, class_=Session, future=True)
                uow = SqlAlchemyUnitOfWork(s_factory)
                uow.__enter__()
                try:
                    d = uow.review_decisions.get_for_review_run(pid, run.id)
                    assert d is not None
                    assert d.decision is HumanReviewDecision.APPROVE
                    assert d.submission_id == sid

                    rr = uow.review_runs.get_by_id(pid, run.id)
                    assert rr is not None
                    assert rr.status is ReviewRunStatus.COMPLETED
                    assert rr.processing_token is None
                    assert rr.processing_started_at is None

                    ex = uow.workflow_executions.get_by_id(pid, exec_ent.id)
                    assert ex is not None
                    assert ex.status is WorkflowExecutionStatus.COMPLETED
                    assert ex.completed_at is not None
                    assert ex.checkpoint_generation == initial_gen + 1
                    assert ex.checkpoint_synchronized is False
                    assert ex.checkpoint_sync_token is None
                    assert ex.checkpoint_sync_started_at is None
                    assert ex.checkpoint_sync_worker_id is None
                finally:
                    uow.__exit__(None, None, None)
            finally:
                conn.close()
        finally:
            _concurrent_cleanup(test_engine, pid)

    def test_different_submission(self, test_engine: Engine) -> None:
        """B. 不同 submission_id 并发 —— 一个 winner，一个 ConflictError loser。"""
        p, run, exec_ent = _concurrent_setup(test_engine)
        pid = p.id
        sid_a = uuid4()
        sid_b = uuid4()
        initial_gen = exec_ent.checkpoint_generation

        try:
            barrier = Barrier(2, timeout=10)

            def _worker(sub_id, decision):
                conn = test_engine.connect()
                try:
                    from sqlalchemy.orm import Session
                    from sqlalchemy.orm import sessionmaker as sm

                    s_factory = sm(bind=conn, class_=Session, future=True)

                    def _mk_uow() -> SqlAlchemyUnitOfWork:
                        return SqlAlchemyUnitOfWork(s_factory)

                    svc = ApplyHumanReviewDecisionService(_mk_uow)
                    inp = ApplyHumanReviewDecisionInput(
                        project_id=pid,
                        review_run_id=run.id,
                        workflow_execution_id=exec_ent.id,
                        submission_id=sub_id,
                        decision=decision,
                    )
                    barrier.wait(timeout=10)
                    return svc(inp)
                finally:
                    conn.close()

            with ThreadPoolExecutor(max_workers=2) as executor:
                f_a = executor.submit(_worker, sid_a, HumanReviewDecision.APPROVE)
                f_b = executor.submit(_worker, sid_b, HumanReviewDecision.REJECT)

                winner = None
                loser_err: Exception | None = None
                for future in as_completed([f_a, f_b], timeout=15):
                    try:
                        winner = future.result(timeout=10)
                    except ConflictError as e:
                        loser_err = e
                    except NotFoundError as e:
                        loser_err = e
                    except IntegrityError as e:
                        loser_err = e

            assert winner is not None, "必须有 winner"
            assert winner.idempotent is False

            assert loser_err is not None, "必须有 loser 异常"
            assert isinstance(loser_err, ConflictError), (
                f"loser 应为 ConflictError，实际: {type(loser_err).__name__}: {loser_err}"
            )
            assert not isinstance(loser_err, NotFoundError), "loser 不得为 NotFoundError"
            assert not isinstance(loser_err, IntegrityError), "loser 不得为裸 IntegrityError"

            # 独立连接验证数据库
            conn = test_engine.connect()
            try:
                from sqlalchemy.orm import Session
                from sqlalchemy.orm import sessionmaker as sm

                s_factory = sm(bind=conn, class_=Session, future=True)
                uow = SqlAlchemyUnitOfWork(s_factory)
                uow.__enter__()
                try:
                    d = uow.review_decisions.get_for_review_run(pid, run.id)
                    assert d is not None, "必须有 Decision"
                    assert d.submission_id in (sid_a, sid_b)
                    assert d.decision in (
                        HumanReviewDecision.APPROVE,
                        HumanReviewDecision.REJECT,
                    )

                    rr = uow.review_runs.get_by_id(pid, run.id)
                    assert rr is not None
                    assert rr.status is ReviewRunStatus.COMPLETED

                    ex = uow.workflow_executions.get_by_id(pid, exec_ent.id)
                    assert ex is not None
                    assert ex.status is WorkflowExecutionStatus.COMPLETED
                    assert ex.checkpoint_generation == initial_gen + 1
                finally:
                    uow.__exit__(None, None, None)
            finally:
                conn.close()
        finally:
            _concurrent_cleanup(test_engine, pid)


# ── atomic rollback test ───────────────────────────────────────────────────


class TestAtomicRollback:
    def test_rollback_after_decision_flush(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        """D. Decision flush + ReviewRun transition 后注入异常 → 整事务回滚。"""
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = _seed_review_run(uow, p.id)
            exec_ent = _seed_awaiting_execution(uow, p.id, run.id)
            pid = p.id
            rid = run.id
            eid = exec_ent.id
            initial_gen = exec_ent.checkpoint_generation
            initial_sync = exec_ent.checkpoint_synchronized
            initial_synced_at = exec_ent.checkpoint_synced_at
            initial_sync_error = exec_ent.checkpoint_sync_error_code
            initial_sync_token = exec_ent.checkpoint_sync_token
            initial_sync_started = exec_ent.checkpoint_sync_started_at
            initial_sync_worker = exec_ent.checkpoint_sync_worker_id
            sid = uuid4()

        # Build a subclass that overrides __enter__ to patch
        # complete_awaiting_human. Python special-method lookup
        # happens on the type, so subclass is required.
        import types as _types

        base_factory = uow_factory
        call_record: dict[str, bool] = {}

        class _FailingUow(SqlAlchemyUnitOfWork):
            def __enter__(self) -> _FailingUow:
                super().__enter__()
                repo = self.workflow_executions

                def _failing(self_repo: object, *args: object, **kwargs: object) -> object:
                    call_record["injected"] = True
                    raise RuntimeError("injected completion failure")

                repo.complete_awaiting_human = _types.MethodType(  # type: ignore[method-assign]
                    _failing, repo
                )
                return self

        def _failing_factory() -> _FailingUow:
            return _FailingUow(base_factory()._session_factory)

        svc = ApplyHumanReviewDecisionService(_failing_factory)

        inp = ApplyHumanReviewDecisionInput(
            project_id=pid,
            review_run_id=rid,
            workflow_execution_id=eid,
            submission_id=sid,
            decision=HumanReviewDecision.APPROVE,
            comment="test",
        )

        with pytest.raises(RuntimeError, match="injected completion failure"):
            svc(inp)

        assert call_record.get("injected") is True, "complete_awaiting_human 应已被调用"

        # ── fresh UoW 验证全事务回滚 ──
        with uow_factory() as uow:
            d_by_sub = uow.review_decisions.get_by_submission(pid, rid, sid)
            assert d_by_sub is None, "回滚后不得有 Decision"

            d_by_run = uow.review_decisions.get_for_review_run(pid, rid)
            assert d_by_run is None, "回滚后不得有 Decision"

            rr = uow.review_runs.get_by_id(pid, rid)
            assert rr is not None
            assert rr.status is ReviewRunStatus.AWAITING_REVIEW, (
                f"ReviewRun 应为 AWAITING_REVIEW，实际: {rr.status}"
            )
            assert rr.processing_token is None
            assert rr.processing_started_at is None

            ex = uow.workflow_executions.get_by_id(pid, eid)
            assert ex is not None
            assert ex.status is WorkflowExecutionStatus.AWAITING_HUMAN, (
                f"Execution 应为 AWAITING_HUMAN，实际: {ex.status}"
            )
            assert ex.completed_at is None
            assert ex.checkpoint_generation == initial_gen
            assert ex.checkpoint_synchronized == initial_sync
            assert ex.checkpoint_synced_at == initial_synced_at
            assert ex.checkpoint_sync_error_code == initial_sync_error
            assert ex.checkpoint_sync_token == initial_sync_token
            assert ex.checkpoint_sync_started_at == initial_sync_started
            assert ex.checkpoint_sync_worker_id == initial_sync_worker
