"""WorkflowExecutionRepository integration tests.

Covers enqueue, get_by_*, active query, scheduling selects,
stale queries, checkpoint sync pending, and SKIP LOCKED.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from reqpilot.domain.errors import (
    IllegalStateTransitionError,
    StaleGenerationConflictError,
    StaleProcessingConflictError,
    ValidationError,
)
from reqpilot.domain.projects.entity import Project
from reqpilot.domain.reviews.entity import ReviewRun
from reqpilot.domain.reviews.workflow_execution import (
    ReviewWorkflowExecution,
    WorkflowExecutionStatus,
)
from reqpilot.infrastructure.database.models.workflow_execution import (
    ReviewWorkflowExecutionRecord,
)
from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork

_STALE = timedelta(minutes=5)


def _stale_before() -> datetime:
    return datetime.now(UTC) - _STALE


def _seed_project(uow: SqlAlchemyUnitOfWork) -> Project:
    p = Project(name="test-project")
    uow.projects.create(p)
    uow.commit()
    return p


def _seed_review_run(uow: SqlAlchemyUnitOfWork, project_id) -> ReviewRun:
    run = ReviewRun(project_id=project_id)
    uow.review_runs.create(run, [])
    uow.commit()
    return run


def _make_running_record(pid, rid, req_id=None, worker="w1", age_minutes=10):
    """Build a RUNNING ReviewWorkflowExecutionRecord (not flushed)."""
    return ReviewWorkflowExecutionRecord(
        id=uuid4(),
        project_id=pid,
        review_run_id=rid,
        request_id=req_id or uuid4(),
        attempt_number=1,
        status=WorkflowExecutionStatus.RUNNING.value,
        processing_token=uuid4(),
        processing_started_at=datetime.now(UTC) - timedelta(minutes=age_minutes),
        worker_id=worker,
        checkpoint_generation=0,
    )


def _make_awaiting_human_record(pid, rid, req_id=None, sync=False):
    """Build an AWAITING_HUMAN ReviewWorkflowExecutionRecord (not flushed)."""
    synced_at = datetime.now(UTC) if sync else None
    return ReviewWorkflowExecutionRecord(
        id=uuid4(),
        project_id=pid,
        review_run_id=rid,
        request_id=req_id or uuid4(),
        attempt_number=1,
        status=WorkflowExecutionStatus.AWAITING_HUMAN.value,
        checkpoint_synchronized=sync,
        checkpoint_synced_at=synced_at,
    )


def _make_completed_record(pid, rid, req_id=None, sync=False):
    """Build a COMPLETED ReviewWorkflowExecutionRecord (not flushed)."""
    synced_at = datetime.now(UTC) if sync else None
    return ReviewWorkflowExecutionRecord(
        id=uuid4(),
        project_id=pid,
        review_run_id=rid,
        request_id=req_id or uuid4(),
        attempt_number=1,
        status=WorkflowExecutionStatus.COMPLETED.value,
        completed_at=datetime.now(UTC),
        checkpoint_synchronized=sync,
        checkpoint_synced_at=synced_at,
    )


def _make_queued_record(pid, rid, req_id=None):
    """Build a QUEUED ReviewWorkflowExecutionRecord (not flushed)."""
    return ReviewWorkflowExecutionRecord(
        id=uuid4(),
        project_id=pid,
        review_run_id=rid,
        request_id=req_id or uuid4(),
        attempt_number=1,
        status=WorkflowExecutionStatus.QUEUED.value,
        checkpoint_generation=0,
    )


def _make_failed_record(pid, rid, req_id=None):
    """Build a FAILED ReviewWorkflowExecutionRecord (not flushed)."""
    return ReviewWorkflowExecutionRecord(
        id=uuid4(),
        project_id=pid,
        review_run_id=rid,
        request_id=req_id or uuid4(),
        attempt_number=1,
        status=WorkflowExecutionStatus.FAILED.value,
        last_error_code="test_error",
        last_error_message="test message",
    )


# -- enqueue & basic queries --


class TestEnqueueAndGetById:
    def test_enqueue_and_retrieve(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            rid = _seed_review_run(uow, p.id).id
            e = ReviewWorkflowExecution(project_id=p.id, review_run_id=rid, request_id=uuid4())
            created = uow.workflow_executions.enqueue(e)
            uow.commit()
            eid = created.id

        with uow_factory() as uow:
            retrieved = uow.workflow_executions.get_by_id(p.id, eid)
            assert retrieved is not None
            assert retrieved.id == eid
            assert retrieved.status is WorkflowExecutionStatus.QUEUED
            assert retrieved.project_id == p.id

    def test_enqueue_non_queued_raises(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            rid = _seed_review_run(uow, p.id).id
            e = ReviewWorkflowExecution(
                project_id=p.id,
                review_run_id=rid,
                request_id=uuid4(),
                status=WorkflowExecutionStatus.COMPLETED,
                completed_at=datetime.now(UTC),
            )
            with pytest.raises(ValueError, match="QUEUED"):
                uow.workflow_executions.enqueue(e)


class TestGetByRequestId:
    def test_get_by_request_id(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        req = uuid4()
        with uow_factory() as uow:
            p = _seed_project(uow)
            rid = _seed_review_run(uow, p.id).id
            e = ReviewWorkflowExecution(project_id=p.id, review_run_id=rid, request_id=req)
            uow.workflow_executions.enqueue(e)
            uow.commit()

        with uow_factory() as uow:
            retrieved = uow.workflow_executions.get_by_request_id(p.id, req)
            assert retrieved is not None
            assert retrieved.request_id == req

    def test_get_by_request_id_not_found(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            result = uow.workflow_executions.get_by_request_id(uuid4(), uuid4())
            assert result is None


class TestCrossProjectIsolation:
    def test_same_id_different_project(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        pid1 = uuid4()
        pid2 = uuid4()
        eid = uuid4()

        with uow_factory() as uow:
            p1 = Project(id=pid1, name="p1")
            uow.projects.create(p1)
            r1 = ReviewRun(project_id=pid1, id=uuid4())
            uow.review_runs.create(r1, [])
            p2 = Project(id=pid2, name="p2")
            uow.projects.create(p2)
            r2 = ReviewRun(project_id=pid2, id=uuid4())
            uow.review_runs.create(r2, [])
            uow.commit()

        with uow_factory() as uow:
            e = ReviewWorkflowExecution(
                id=eid, project_id=pid1, review_run_id=r1.id, request_id=uuid4()
            )
            uow.workflow_executions.enqueue(e)
            uow.commit()

        with uow_factory() as uow:
            result = uow.workflow_executions.get_by_id(pid2, eid)
            assert result is None

        with uow_factory() as uow:
            result = uow.workflow_executions.get_by_id(pid1, eid)
            assert result is not None


class TestGetActiveForReviewRun:
    def test_returns_active_queued(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            rid = _seed_review_run(uow, p.id).id
            e = ReviewWorkflowExecution(project_id=p.id, review_run_id=rid, request_id=uuid4())
            uow.workflow_executions.enqueue(e)
            uow.commit()

        with uow_factory() as uow:
            active = uow.workflow_executions.get_active_for_review_run(p.id, rid)
            assert active is not None
            assert active.status is WorkflowExecutionStatus.QUEUED

    def test_returns_none_for_no_execution(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            active = uow.workflow_executions.get_active_for_review_run(uuid4(), uuid4())
            assert active is None


class TestSelectNextQueuedForUpdate:
    def test_selects_queued(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            rid = _seed_review_run(uow, p.id).id
            e = ReviewWorkflowExecution(project_id=p.id, review_run_id=rid, request_id=uuid4())
            uow.workflow_executions.enqueue(e)
            uow.commit()

        with uow_factory() as uow:
            result = uow.workflow_executions.select_next_queued_for_update()
            assert result is not None
            assert result.status is WorkflowExecutionStatus.QUEUED

    def test_ignores_future_available(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            rid = _seed_review_run(uow, p.id).id
            e = ReviewWorkflowExecution(
                project_id=p.id,
                review_run_id=rid,
                request_id=uuid4(),
                available_at=datetime.now(UTC) + timedelta(hours=1),
            )
            uow.workflow_executions.enqueue(e)
            uow.commit()

        with uow_factory() as uow:
            result = uow.workflow_executions.select_next_queued_for_update()
            assert result is None

    def test_two_separate_runs(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            rid1 = _seed_review_run(uow, p.id).id
            rid2 = _seed_review_run(uow, p.id).id
            uow.workflow_executions.enqueue(
                ReviewWorkflowExecution(project_id=p.id, review_run_id=rid1, request_id=uuid4())
            )
            uow.workflow_executions.enqueue(
                ReviewWorkflowExecution(project_id=p.id, review_run_id=rid2, request_id=uuid4())
            )
            uow.commit()

        with uow_factory() as uow:
            result = uow.workflow_executions.select_next_queued_for_update()
            assert result is not None
            assert result.status is WorkflowExecutionStatus.QUEUED


# -- A. select_stale_running_for_update --


class TestSelectStaleRunningForUpdate:
    def test_returns_stale(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        pid, rid1, rid2 = _seed_project_and_two_runs(uow_factory)
        rec = _make_running_record(pid, rid1, age_minutes=10)
        eid = rec.id
        with uow_factory() as uow:
            uow._session.add(rec)
            uow.commit()

        with uow_factory() as uow:
            result = uow.workflow_executions.select_stale_running_for_update(
                pid, eid, _stale_before()
            )
            assert result is not None
            assert result.status is WorkflowExecutionStatus.RUNNING
            assert result.processing_token is not None
            assert result.worker_id is not None
            assert result.checkpoint_generation >= 0

    def test_exact_stale_boundary_not_returned(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        pid, rid1, rid2 = _seed_project_and_two_runs(uow_factory)
        exact_stale = datetime.now(UTC) - _STALE
        rec = _make_running_record(pid, rid1, age_minutes=10)
        rec.processing_started_at = exact_stale
        eid = rec.id
        with uow_factory() as uow:
            uow._session.add(rec)
            uow.commit()

        with uow_factory() as uow:
            result = uow.workflow_executions.select_stale_running_for_update(pid, eid, exact_stale)
            assert result is None

    def test_non_stale_not_returned(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        pid, rid1, rid2 = _seed_project_and_two_runs(uow_factory)
        rec = _make_running_record(pid, rid1, age_minutes=1)
        eid = rec.id
        with uow_factory() as uow:
            uow._session.add(rec)
            uow.commit()

        with uow_factory() as uow:
            result = uow.workflow_executions.select_stale_running_for_update(
                pid, eid, _stale_before()
            )
            assert result is None

    def test_wrong_project_not_returned(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        pid, rid1, rid2 = _seed_project_and_two_runs(uow_factory)
        rec = _make_running_record(pid, rid1, age_minutes=10)
        eid = rec.id
        with uow_factory() as uow:
            uow._session.add(rec)
            uow.commit()

        with uow_factory() as uow:
            result = uow.workflow_executions.select_stale_running_for_update(
                uuid4(), eid, _stale_before()
            )
            assert result is None

    def test_non_running_not_returned(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        pid, rid1, rid2 = _seed_project_and_two_runs(uow_factory)
        rec = _make_queued_record(pid, rid1)
        eid = rec.id
        with uow_factory() as uow:
            uow._session.add(rec)
            uow.commit()

        with uow_factory() as uow:
            result = uow.workflow_executions.select_stale_running_for_update(
                pid, eid, _stale_before()
            )
            assert result is None


# -- B. list_stale_running --


class TestListStaleRunning:
    def test_returns_only_running_and_stale(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        pid, rid1, rid2 = _seed_project_and_two_runs(uow_factory)
        rid3 = uuid4()
        rid4 = uuid4()
        rid5 = uuid4()
        rid6 = uuid4()
        rid7 = uuid4()
        with uow_factory() as uow:
            for r in (rid3, rid4, rid5, rid6, rid7):
                rr = ReviewRun(project_id=pid, id=r)
                uow.review_runs.create(rr, [])
            uow.commit()

        with uow_factory() as uow:
            uow._session.add(_make_running_record(pid, rid1, age_minutes=10))
            uow._session.add(_make_running_record(pid, rid2, age_minutes=1))
            uow._session.add(_make_running_record(pid, rid3, age_minutes=20))
            uow._session.add(_make_queued_record(pid, rid4, req_id=uuid4()))
            uow._session.add(_make_awaiting_human_record(pid, rid5, req_id=uuid4()))
            uow._session.add(_make_completed_record(pid, rid6, req_id=uuid4()))
            uow._session.add(_make_failed_record(pid, rid7, req_id=uuid4()))
            uow.commit()

        with uow_factory() as uow:
            result = uow.workflow_executions.list_stale_running(_stale_before(), 10)
            statuses = {e.status for e in result}
            assert statuses == {WorkflowExecutionStatus.RUNNING}
            for e in result:
                assert e.processing_started_at is not None
                assert e.processing_started_at < _stale_before()

    def test_ordered_by_started_at_asc(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        pid, rid1, rid2 = _seed_project_and_two_runs(uow_factory)
        with uow_factory() as uow:
            uow._session.add(_make_running_record(pid, rid1, age_minutes=20))
            uow._session.add(_make_running_record(pid, rid2, age_minutes=10))
            uow.commit()

        with uow_factory() as uow:
            result = uow.workflow_executions.list_stale_running(_stale_before(), 10)
            assert len(result) == 2
            assert result[0].processing_started_at <= result[1].processing_started_at

    def test_limit_truncation(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        pid, rid1, rid2 = _seed_project_and_two_runs(uow_factory)
        with uow_factory() as uow:
            uow._session.add(_make_running_record(pid, rid1, age_minutes=10))
            uow._session.add(_make_running_record(pid, rid2, age_minutes=10))
            uow.commit()

        with uow_factory() as uow:
            result = uow.workflow_executions.list_stale_running(_stale_before(), 1)
            assert len(result) == 1

    def test_limit_zero_rejected(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        with uow_factory() as uow:
            with pytest.raises(ValidationError):
                uow.workflow_executions.list_stale_running(_stale_before(), 0)

    def test_limit_negative_rejected(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        with uow_factory() as uow:
            with pytest.raises(ValidationError):
                uow.workflow_executions.list_stale_running(_stale_before(), -1)

    def test_limit_over_100_rejected(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        with uow_factory() as uow:
            with pytest.raises(ValidationError):
                uow.workflow_executions.list_stale_running(_stale_before(), 101)

    def test_limit_bool_rejected(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        with uow_factory() as uow:
            with pytest.raises(ValidationError):
                uow.workflow_executions.list_stale_running(_stale_before(), True)  # type: ignore[arg-type]


# -- C. list_checkpoint_sync_pending --


class TestListCheckpointSyncPending:
    def test_returns_awaiting_human_sync_false(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        pid, rid1, rid2 = _seed_project_and_two_runs(uow_factory)
        rec = _make_awaiting_human_record(pid, rid1, sync=False)
        eid = rec.id
        with uow_factory() as uow:
            uow._session.add(rec)
            uow.commit()

        with uow_factory() as uow:
            result = uow.workflow_executions.list_checkpoint_sync_pending(10)
            pending_ids = {e.id for e in result}
            assert eid in pending_ids
            for e in result:
                assert e.status in (
                    WorkflowExecutionStatus.AWAITING_HUMAN,
                    WorkflowExecutionStatus.COMPLETED,
                )
                assert e.checkpoint_synchronized is False

    def test_returns_completed_sync_false(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        pid, rid1, rid2 = _seed_project_and_two_runs(uow_factory)
        rec = _make_completed_record(pid, rid1, sync=False)
        eid = rec.id
        with uow_factory() as uow:
            uow._session.add(rec)
            uow.commit()

        with uow_factory() as uow:
            result = uow.workflow_executions.list_checkpoint_sync_pending(10)
            pending_ids = {e.id for e in result}
            assert eid in pending_ids

    def test_excludes_queued_running_failed(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        pid, rid1, rid2 = _seed_project_and_two_runs(uow_factory)
        rid3 = uuid4()
        rid4 = uuid4()
        with uow_factory() as uow:
            for r in (rid3, rid4):
                rr = ReviewRun(project_id=pid, id=r)
                uow.review_runs.create(rr, [])
            uow.commit()

        with uow_factory() as uow:
            uow._session.add(_make_queued_record(pid, rid3, req_id=uuid4()))
            uow._session.add(_make_running_record(pid, rid4, req_id=uuid4()))
            uow._session.add(_make_failed_record(pid, rid1, req_id=uuid4()))
            uow.commit()

        with uow_factory() as uow:
            result = uow.workflow_executions.list_checkpoint_sync_pending(10)
            assert len(result) == 0

    def test_excludes_sync_true(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        pid, rid1, rid2 = _seed_project_and_two_runs(uow_factory)
        with uow_factory() as uow:
            uow._session.add(_make_awaiting_human_record(pid, rid1, sync=True))
            uow._session.add(_make_completed_record(pid, rid2, req_id=uuid4(), sync=True))
            uow.commit()

        with uow_factory() as uow:
            result = uow.workflow_executions.list_checkpoint_sync_pending(10)
            assert len(result) == 0

    def test_preserves_project_and_generation(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        pid, rid1, rid2 = _seed_project_and_two_runs(uow_factory)
        gen = 5
        rec = _make_awaiting_human_record(pid, rid1, sync=False)
        rec.checkpoint_generation = gen
        eid = rec.id
        with uow_factory() as uow:
            uow._session.add(rec)
            uow.commit()

        with uow_factory() as uow:
            result = uow.workflow_executions.list_checkpoint_sync_pending(10)
            assert len(result) >= 1
            match = [e for e in result if e.id == eid]
            assert len(match) == 1
            assert match[0].project_id == pid
            assert match[0].review_run_id == rid1
            assert match[0].checkpoint_generation == gen

    def test_read_only_does_not_modify_sync_lease(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        pid, rid1, rid2 = _seed_project_and_two_runs(uow_factory)
        rec = _make_awaiting_human_record(pid, rid1, sync=False)
        eid = rec.id
        with uow_factory() as uow:
            uow._session.add(rec)
            uow.commit()

        with uow_factory() as uow:
            before = uow.workflow_executions.get_by_id(pid, eid)
            assert before is not None
            _ = uow.workflow_executions.list_checkpoint_sync_pending(10)
            after = uow.workflow_executions.get_by_id(pid, eid)
            assert after is not None
            assert after.checkpoint_sync_token == before.checkpoint_sync_token
            assert after.checkpoint_sync_started_at == before.checkpoint_sync_started_at
            assert after.checkpoint_sync_worker_id == before.checkpoint_sync_worker_id

    def test_limit_rejected(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        with uow_factory() as uow:
            with pytest.raises(ValidationError):
                uow.workflow_executions.list_checkpoint_sync_pending(0)
            with pytest.raises(ValidationError):
                uow.workflow_executions.list_checkpoint_sync_pending(-1)
            with pytest.raises(ValidationError):
                uow.workflow_executions.list_checkpoint_sync_pending(101)
            with pytest.raises(ValidationError):
                uow.workflow_executions.list_checkpoint_sync_pending(True)  # type: ignore[arg-type]


# -- D. FOR UPDATE SKIP LOCKED --


def _cleanup_skip_locked_data(test_engine, project_id) -> None:
    """删除 test_two_sessions_skip_locked 通过真实 commit 写入的测试数据。

    必须在 finally 中执行，保证无论 assertion 成败都清理。
    FK-safe 顺序：review_workflow_executions → review_runs → projects。
    """
    from sqlalchemy import text as sa_text

    conn = test_engine.connect()
    try:
        conn.execute(
            sa_text("DELETE FROM review_workflow_executions WHERE project_id = :pid"),
            {"pid": project_id},
        )
        conn.execute(
            sa_text("DELETE FROM review_runs WHERE project_id = :pid"),
            {"pid": project_id},
        )
        conn.execute(
            sa_text("DELETE FROM projects WHERE id = :pid"),
            {"pid": project_id},
        )
        conn.commit()
    finally:
        conn.close()


class TestSkipLocked:
    def test_two_sessions_skip_locked(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork], test_engine
    ) -> None:
        """Session A locks first QUEUED execution; Session B gets the second."""
        from sqlalchemy import text as sa_text
        from sqlalchemy.orm import Session

        pid = uuid4()
        rid1 = uuid4()
        rid2 = uuid4()

        # Use test_engine connections directly for data setup and test,
        # bypassing the savepoint-based db_connection fixture.
        conn_setup = test_engine.connect()
        try:
            tx_setup = conn_setup.begin()
            try:
                s_setup = Session(bind=conn_setup, future=True)
                try:
                    s_setup.execute(
                        sa_text("INSERT INTO projects (id, name) VALUES (:id, :name)"),
                        {"id": pid, "name": "sl-test"},
                    )
                    for r in (rid1, rid2):
                        s_setup.execute(
                            sa_text(
                                "INSERT INTO review_runs (id, project_id, status) "
                                "VALUES (:id, :pid, 'pending')"
                            ),
                            {"id": r, "pid": pid},
                        )
                    s_setup.flush()

                    s_setup.execute(
                        sa_text(
                            "INSERT INTO review_workflow_executions "
                            "(id, project_id, review_run_id, request_id, attempt_number) "
                            "VALUES (:id, :pid, :rid, :req, 1)"
                        ),
                        {"id": uuid4(), "pid": pid, "rid": rid1, "req": uuid4()},
                    )
                    s_setup.execute(
                        sa_text(
                            "INSERT INTO review_workflow_executions "
                            "(id, project_id, review_run_id, request_id, attempt_number) "
                            "VALUES (:id, :pid, :rid, :req, 1)"
                        ),
                        {"id": uuid4(), "pid": pid, "rid": rid2, "req": uuid4()},
                    )
                    s_setup.flush()
                finally:
                    s_setup.close()
                tx_setup.commit()
            except BaseException:
                tx_setup.rollback()
                raise
        finally:
            conn_setup.close()

        # Now test with independent connections
        from reqpilot.infrastructure.database.repositories.workflow_execution_repository import (
            SqlAlchemyWorkflowExecutionRepository,
        )

        try:
            conn_a = test_engine.connect()
            conn_b = test_engine.connect()
            try:
                ta = conn_a.begin()
                tb = conn_b.begin()
                try:
                    sa = Session(bind=conn_a, future=True)
                    sb = Session(bind=conn_b, future=True)
                    try:
                        repo_a = SqlAlchemyWorkflowExecutionRepository(sa)
                        repo_b = SqlAlchemyWorkflowExecutionRepository(sb)

                        result_a = repo_a.select_next_queued_for_update()
                        assert result_a is not None

                        result_b = repo_b.select_next_queued_for_update()
                        assert result_b is not None
                        # SKIP LOCKED: Session B must get a different record than Session A
                        assert result_b.id != result_a.id
                    finally:
                        sb.close()
                        sa.close()
                finally:
                    tb.rollback()
                    ta.rollback()
            finally:
                conn_b.close()
                conn_a.close()
        finally:
            _cleanup_skip_locked_data(test_engine, pid)


# -- E. claim_queued (generation +1) --


class TestClaimQueued:
    def test_normal_claim(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        pid, rid1, rid2 = _seed_project_and_two_runs(uow_factory)
        rec = _make_queued_record(pid, rid1)
        eid, orig_gen = rec.id, rec.checkpoint_generation
        with uow_factory() as uow:
            uow._session.add(rec)
            uow.commit()
        token = uuid4()
        started = datetime.now(UTC)
        with uow_factory() as uow:
            result = uow.workflow_executions.claim_queued(
                pid,
                eid,
                token,
                "worker-1",
                started,
            )
            uow.commit()
        assert result.status == WorkflowExecutionStatus.RUNNING
        assert result.checkpoint_generation == orig_gen + 1

    def test_not_queued_raises(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        pid, rid1, rid2 = _seed_project_and_two_runs(uow_factory)
        rec = _make_running_record(pid, rid1, age_minutes=10)
        eid = rec.id
        with uow_factory() as uow:
            uow._session.add(rec)
            uow.commit()
        with uow_factory() as uow:
            with pytest.raises(IllegalStateTransitionError):
                uow.workflow_executions.claim_queued(pid, eid, uuid4(), "w", datetime.now(UTC))

    def test_double_claim_rejected(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        pid, rid1, rid2 = _seed_project_and_two_runs(uow_factory)
        rec = _make_queued_record(pid, rid1)
        eid = rec.id
        with uow_factory() as uow:
            uow._session.add(rec)
            uow.commit()
        with uow_factory() as uow:
            uow.workflow_executions.claim_queued(pid, eid, uuid4(), "w1", datetime.now(UTC))
            uow.commit()
        with uow_factory() as uow:
            with pytest.raises(IllegalStateTransitionError):
                uow.workflow_executions.claim_queued(pid, eid, uuid4(), "w2", datetime.now(UTC))


# -- F. takeover_stale_running + renew_running --


class TestTakeoverStaleRunning:
    def test_takeover_stale(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        pid, rid1, rid2 = _seed_project_and_two_runs(uow_factory)
        rec = _make_running_record(pid, rid1, age_minutes=10)
        eid, orig_gen = rec.id, rec.checkpoint_generation
        with uow_factory() as uow:
            uow._session.add(rec)
            uow.commit()
        token = uuid4()
        started = datetime.now(UTC)
        with uow_factory() as uow:
            result = uow.workflow_executions.takeover_stale_running(
                pid,
                eid,
                token,
                "new-w",
                started,
                _stale_before(),
            )
            uow.commit()
        assert result.status == WorkflowExecutionStatus.RUNNING
        assert result.processing_token == token
        assert result.checkpoint_generation == orig_gen + 1

    def test_not_stale_raises(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        pid, rid1, rid2 = _seed_project_and_two_runs(uow_factory)
        rec = _make_running_record(pid, rid1, age_minutes=1)
        eid = rec.id
        with uow_factory() as uow:
            uow._session.add(rec)
            uow.commit()
        with uow_factory() as uow:
            with pytest.raises(IllegalStateTransitionError):
                uow.workflow_executions.takeover_stale_running(
                    pid,
                    eid,
                    uuid4(),
                    "w",
                    datetime.now(UTC),
                    _stale_before(),
                )


class TestRenewRunning:
    def test_renew_refreshes(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        pid, rid1, rid2 = _seed_project_and_two_runs(uow_factory)
        rec = _make_running_record(pid, rid1, age_minutes=3)
        eid, token = rec.id, rec.processing_token
        with uow_factory() as uow:
            uow._session.add(rec)
            uow.commit()
        with uow_factory() as uow:
            result = uow.workflow_executions.renew_running(pid, eid, token)
            uow.commit()
        assert result.processing_token == token
        assert result.processing_started_at is not None

    def test_token_mismatch(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        pid, rid1, rid2 = _seed_project_and_two_runs(uow_factory)
        rec = _make_running_record(pid, rid1, age_minutes=3)
        eid = rec.id
        with uow_factory() as uow:
            uow._session.add(rec)
            uow.commit()
        with uow_factory() as uow:
            with pytest.raises(StaleProcessingConflictError):
                uow.workflow_executions.renew_running(pid, eid, uuid4())


# -- G. mark_awaiting_human + fail_running --


class TestMarkAwaitingHuman:
    def test_normal(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        pid, rid1, rid2 = _seed_project_and_two_runs(uow_factory)
        rec = _make_running_record(pid, rid1, age_minutes=3)
        eid, token, orig_gen = rec.id, rec.processing_token, rec.checkpoint_generation
        with uow_factory() as uow:
            uow._session.add(rec)
            uow.commit()
        with uow_factory() as uow:
            result = uow.workflow_executions.mark_awaiting_human(
                pid,
                eid,
                token,
                datetime.now(UTC),
            )
            uow.commit()
        assert result.status == WorkflowExecutionStatus.AWAITING_HUMAN
        assert result.checkpoint_generation == orig_gen

    def test_token_mismatch(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        pid, rid1, rid2 = _seed_project_and_two_runs(uow_factory)
        rec = _make_running_record(pid, rid1, age_minutes=3)
        eid = rec.id
        with uow_factory() as uow:
            uow._session.add(rec)
            uow.commit()
        with uow_factory() as uow:
            with pytest.raises(StaleProcessingConflictError):
                uow.workflow_executions.mark_awaiting_human(pid, eid, uuid4(), datetime.now(UTC))


class TestFailRunning:
    def test_normal(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        pid, rid1, rid2 = _seed_project_and_two_runs(uow_factory)
        rec = _make_running_record(pid, rid1, age_minutes=3)
        eid, token = rec.id, rec.processing_token
        with uow_factory() as uow:
            uow._session.add(rec)
            uow.commit()
        with uow_factory() as uow:
            result = uow.workflow_executions.fail_running(pid, eid, token, "err", "msg")
            uow.commit()
        assert result.status == WorkflowExecutionStatus.FAILED
        assert result.processing_token is None


class TestMarkCancelled:
    def test_queued_to_failed(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        pid, rid1, rid2 = _seed_project_and_two_runs(uow_factory)
        rec = _make_queued_record(pid, rid1)
        eid = rec.id
        with uow_factory() as uow:
            uow._session.add(rec)
            uow.commit()

        with uow_factory() as uow:
            result = uow.workflow_executions.mark_cancelled(pid, eid)
            uow.commit()

        assert result.status is WorkflowExecutionStatus.FAILED
        assert result.last_error_code == "cancelled"
        assert result.last_error_message == "WorkOrder cancelled"
        assert result.processing_token is None
        assert result.processing_started_at is None
        assert result.worker_id is None

        with uow_factory() as uow:
            retrieved = uow.workflow_executions.get_by_id(pid, eid)
            assert retrieved is not None
            assert retrieved.status is WorkflowExecutionStatus.FAILED
            assert retrieved.last_error_code == "cancelled"
            assert retrieved.last_error_message == "WorkOrder cancelled"
            assert retrieved.processing_token is None
            assert retrieved.processing_started_at is None
            assert retrieved.worker_id is None

    def test_running_to_failed(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        pid, rid1, rid2 = _seed_project_and_two_runs(uow_factory)
        rec = _make_running_record(pid, rid1, age_minutes=3)
        eid = rec.id
        with uow_factory() as uow:
            uow._session.add(rec)
            uow.commit()

        with uow_factory() as uow:
            result = uow.workflow_executions.mark_cancelled(pid, eid)
            uow.commit()

        assert result.status is WorkflowExecutionStatus.FAILED
        assert result.last_error_code == "cancelled"
        assert result.last_error_message == "WorkOrder cancelled"
        assert result.processing_token is None
        assert result.processing_started_at is None
        assert result.worker_id is None

        with uow_factory() as uow:
            retrieved = uow.workflow_executions.get_by_id(pid, eid)
            assert retrieved is not None
            assert retrieved.status is WorkflowExecutionStatus.FAILED
            assert retrieved.last_error_code == "cancelled"
            assert retrieved.last_error_message == "WorkOrder cancelled"
            assert retrieved.processing_token is None
            assert retrieved.processing_started_at is None
            assert retrieved.worker_id is None


# -- H. adopt / reconciliation --


class TestAdoption:
    def test_adopt_queued_awaiting_human(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        pid, rid1, rid2 = _seed_project_and_two_runs(uow_factory)
        rec = _make_queued_record(pid, rid1)
        eid = rec.id
        with uow_factory() as uow:
            uow._session.add(rec)
            uow.commit()
        with uow_factory() as uow:
            result = uow.workflow_executions.adopt_queued_awaiting_human(
                pid,
                eid,
                datetime.now(UTC),
            )
            uow.commit()
        assert result.status == WorkflowExecutionStatus.AWAITING_HUMAN

    def test_adopt_queued_completed(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        pid, rid1, rid2 = _seed_project_and_two_runs(uow_factory)
        rec = _make_queued_record(pid, rid1)
        eid = rec.id
        with uow_factory() as uow:
            uow._session.add(rec)
            uow.commit()
        with uow_factory() as uow:
            result = uow.workflow_executions.adopt_queued_completed(
                pid,
                eid,
                datetime.now(UTC),
            )
            uow.commit()
        assert result.status == WorkflowExecutionStatus.COMPLETED

    def test_recover_awaiting_human(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        pid, rid1, rid2 = _seed_project_and_two_runs(uow_factory)
        rec = _make_awaiting_human_record(pid, rid1, sync=False)
        eid = rec.id
        with uow_factory() as uow:
            uow._session.add(rec)
            uow.commit()
        with uow_factory() as uow:
            result = uow.workflow_executions.recover_awaiting_human(pid, eid)
            uow.commit()
        assert result.status == WorkflowExecutionStatus.AWAITING_HUMAN


class TestReconcile:
    def test_reconcile_awaiting_human_completed(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        pid, rid1, rid2 = _seed_project_and_two_runs(uow_factory)
        rec = _make_awaiting_human_record(pid, rid1, sync=False)
        eid = rec.id
        with uow_factory() as uow:
            uow._session.add(rec)
            uow.commit()
        with uow_factory() as uow:
            result = uow.workflow_executions.reconcile_awaiting_human_completed(
                pid,
                eid,
                uuid4(),
                datetime.now(UTC),
            )
            uow.commit()
        assert result.status == WorkflowExecutionStatus.COMPLETED
        assert result.checkpoint_synchronized is False


# -- I. checkpoint sync ownership --


class TestCheckpointSyncOwnership:
    @staticmethod
    def _seed_ah(uow_factory, pid, rid1):
        rec = _make_awaiting_human_record(pid, rid1, sync=False)
        eid = rec.id
        with uow_factory() as uow:
            uow._session.add(rec)
            uow.commit()
        return eid

    def test_claim_idle(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        pid, rid1, rid2 = _seed_project_and_two_runs(uow_factory)
        eid = self._seed_ah(uow_factory, pid, rid1)
        sync_token = uuid4()
        with uow_factory() as uow:
            result = uow.workflow_executions.claim_checkpoint_sync_idle(
                pid,
                eid,
                sync_token,
                "sync-w",
            )
            uow.commit()
        assert result.checkpoint_sync_token == sync_token
        assert result.checkpoint_sync_worker_id == "sync-w"

    def test_mark_synchronized_cas(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        pid, rid1, rid2 = _seed_project_and_two_runs(uow_factory)
        eid = self._seed_ah(uow_factory, pid, rid1)
        sync_token = uuid4()
        with uow_factory() as uow:
            uow.workflow_executions.claim_checkpoint_sync_idle(pid, eid, sync_token, "w")
            uow.commit()
        with uow_factory() as uow:
            result = uow.workflow_executions.mark_checkpoint_synchronized(
                pid,
                eid,
                sync_token,
                datetime.now(UTC),
                expected_generation=0,
                expected_sync_worker_id="w",
                expected_status=WorkflowExecutionStatus.AWAITING_HUMAN.value,
            )
            uow.commit()
        assert result.checkpoint_synchronized is True
        assert result.checkpoint_sync_token is None

    def test_mark_synchronized_wrong_generation(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        pid, rid1, rid2 = _seed_project_and_two_runs(uow_factory)
        eid = self._seed_ah(uow_factory, pid, rid1)
        sync_token = uuid4()
        with uow_factory() as uow:
            uow.workflow_executions.claim_checkpoint_sync_idle(pid, eid, sync_token, "w")
            uow.commit()
        with uow_factory() as uow:
            with pytest.raises(StaleGenerationConflictError):
                uow.workflow_executions.mark_checkpoint_synchronized(
                    pid,
                    eid,
                    sync_token,
                    datetime.now(UTC),
                    expected_generation=99,
                    expected_sync_worker_id="w",
                    expected_status=WorkflowExecutionStatus.AWAITING_HUMAN.value,
                )

    def test_mark_sync_pending(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        pid, rid1, rid2 = _seed_project_and_two_runs(uow_factory)
        eid = self._seed_ah(uow_factory, pid, rid1)
        sync_token = uuid4()
        with uow_factory() as uow:
            uow.workflow_executions.claim_checkpoint_sync_idle(pid, eid, sync_token, "w")
            uow.commit()
        with uow_factory() as uow:
            result = uow.workflow_executions.mark_checkpoint_sync_pending(
                pid,
                eid,
                sync_token,
                expected_generation=0,
                expected_sync_worker_id="w",
                expected_status=WorkflowExecutionStatus.AWAITING_HUMAN.value,
                safe_error_code="test_sync_failed",
            )
            uow.commit()
        assert result.checkpoint_synchronized is False
        assert result.checkpoint_sync_token is None

    def test_select_next_checkpoint_sync_pending(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        pid, rid1, rid2 = _seed_project_and_two_runs(uow_factory)
        eid = self._seed_ah(uow_factory, pid, rid1)
        with uow_factory() as uow:
            result = uow.workflow_executions.select_next_checkpoint_sync_pending(_stale_before())
            assert result is not None
            assert result.id == eid


# -- helpers --


def _seed_project_and_two_runs(uow_factory):
    with uow_factory() as uow:
        p = _seed_project(uow)
        rid1 = _seed_review_run(uow, p.id).id
        rid2 = _seed_review_run(uow, p.id).id
        return p.id, rid1, rid2
