"""ReviewWorkflowExecution schema integration tests."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

import pytest
import sqlalchemy.exc as sa_exc
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from reqpilot.domain.reviews.workflow_execution import (
    ReviewWorkflowExecution,
    WorkflowExecutionStatus,
)
from reqpilot.infrastructure.database.models.base import Base

_EXPECTED_COLUMNS = {
    "id",
    "project_id",
    "review_run_id",
    "request_id",
    "attempt_number",
    "status",
    "processing_token",
    "processing_started_at",
    "worker_id",
    "requested_at",
    "available_at",
    "started_at",
    "awaiting_human_at",
    "completed_at",
    "last_error_code",
    "last_error_message",
    "checkpoint_generation",
    "checkpoint_synchronized",
    "checkpoint_synced_at",
    "checkpoint_sync_error_code",
    "checkpoint_sync_token",
    "checkpoint_sync_started_at",
    "checkpoint_sync_worker_id",
    "created_at",
    "updated_at",
}


def _constraint_name(exc: sa_exc.IntegrityError) -> str | None:
    orig = getattr(exc, "orig", None)
    if orig is None:
        return None
    diag = getattr(orig, "diag", None)
    if diag is None:
        return None
    return diag.constraint_name


# -- structural checks --


def test_no_checkpoint_thread_id_column(test_engine: Engine) -> None:
    inspector = inspect(test_engine)
    cols = {c["name"] for c in inspector.get_columns("review_workflow_executions")}
    assert "checkpoint_thread_id" not in cols


def test_all_expected_columns(test_engine: Engine) -> None:
    inspector = inspect(test_engine)
    cols = {c["name"] for c in inspector.get_columns("review_workflow_executions")}
    missing = _EXPECTED_COLUMNS - cols
    assert not missing, f"Missing: {missing}"


def test_orm_maps_all_columns(test_engine: Engine) -> None:
    db_cols = {c["name"] for c in inspect(test_engine).get_columns("review_workflow_executions")}
    orm_cols = {c.name for c in Base.metadata.tables["review_workflow_executions"].columns}
    assert db_cols == orm_cols, f"Diff: {db_cols ^ orm_cols}"


# -- entity validation --


class TestEntityValidation:
    def test_running_requires_three_fields(self) -> None:
        with pytest.raises(ValueError, match="worker_id"):
            ReviewWorkflowExecution(
                project_id=uuid4(),
                review_run_id=uuid4(),
                request_id=uuid4(),
                status=WorkflowExecutionStatus.RUNNING,
                processing_token=uuid4(),
                processing_started_at=datetime.now(UTC),
            )

    def test_non_running_refuses_worker_id(self) -> None:
        with pytest.raises(ValueError, match="must not hold"):
            ReviewWorkflowExecution(
                project_id=uuid4(),
                review_run_id=uuid4(),
                request_id=uuid4(),
                worker_id="w1",
            )


# -- constraint behavior (one test per unique test function for savepoint safety) --


def _make_project(db_session: Session) -> tuple:
    """Create a project and review_run using the given session. Returns (pid, rid)."""
    pid = uuid4()
    rid = uuid4()
    db_session.execute(
        text("INSERT INTO projects (id, name) VALUES (:id, :name)"),
        {"id": pid, "name": "ct-test"},
    )
    db_session.execute(
        text("INSERT INTO review_runs (id, project_id, status) VALUES (:id, :pid, 'pending')"),
        {"id": rid, "pid": pid},
    )
    db_session.flush()
    return pid, rid


def _insert_execution(db_session: Session, pid, rid, req_id, attempt=1, status="queued"):
    db_session.execute(
        text(
            "INSERT INTO review_workflow_executions "
            "(id, project_id, review_run_id, request_id, attempt_number, status) "
            "VALUES (:id, :pid, :rid, :req, :att, :st)"
        ),
        {"id": uuid4(), "pid": pid, "rid": rid, "req": req_id, "att": attempt, "st": status},
    )
    db_session.flush()


def test_request_id_unique(db_session: Session) -> None:
    """Same (project_id, request_id) fires rwe_request_id_unique."""
    pid, rid1 = _make_project(db_session)
    rid2 = uuid4()
    db_session.execute(
        text("INSERT INTO review_runs (id, project_id, status) VALUES (:id, :pid, 'pending')"),
        {"id": rid2, "pid": pid},
    )
    db_session.flush()
    req = uuid4()

    _insert_execution(db_session, pid, rid1, req)
    db_session.flush()

    with pytest.raises(sa_exc.IntegrityError) as exc_info:
        _insert_execution(db_session, pid, rid2, req)
    assert _constraint_name(exc_info.value) == "rwe_request_id_unique"


def test_attempt_number_unique(db_session: Session) -> None:
    """Same (project_id, review_run_id, attempt_number) fires rwe_attempt_number_unique."""
    pid, rid = _make_project(db_session)
    req1 = uuid4()
    req2 = uuid4()

    _insert_execution(db_session, pid, rid, req1, attempt=1)
    db_session.flush()

    with pytest.raises(sa_exc.IntegrityError) as exc_info:
        _insert_execution(db_session, pid, rid, req2, attempt=1)
    assert _constraint_name(exc_info.value) == "rwe_attempt_number_unique"


def test_one_active_per_run(db_session: Session) -> None:
    """Two active (QUEUED) executions for same run fires rwe_one_active_per_run."""
    pid, rid = _make_project(db_session)
    req1 = uuid4()
    req2 = uuid4()

    _insert_execution(db_session, pid, rid, req1, attempt=1, status="queued")
    db_session.flush()

    with pytest.raises(sa_exc.IntegrityError) as exc_info:
        _insert_execution(db_session, pid, rid, req2, attempt=2, status="queued")
    assert _constraint_name(exc_info.value) == "rwe_one_active_per_run"


def test_terminal_allows_new_active(db_session: Session) -> None:
    """COMPLETED execution does not block new active."""
    pid, rid = _make_project(db_session)

    db_session.execute(
        text(
            "INSERT INTO review_workflow_executions "
            "(id, project_id, review_run_id, request_id, attempt_number, status, completed_at) "
            "VALUES (:id, :pid, :rid, :req, 1, 'completed', :ts)"
        ),
        {"id": uuid4(), "pid": pid, "rid": rid, "req": uuid4(), "ts": datetime.now(UTC)},
    )
    db_session.flush()

    # New active should succeed
    _insert_execution(db_session, pid, rid, uuid4(), attempt=2, status="queued")


def test_project_fk(db_session: Session) -> None:
    """Missing project fires rwe_project_id_fkey."""
    with pytest.raises(sa_exc.IntegrityError) as exc_info:
        db_session.execute(
            text(
                "INSERT INTO review_workflow_executions "
                "(id, project_id, review_run_id, request_id, attempt_number) "
                "VALUES (:id, :pid, :rid, :req, 1)"
            ),
            {"id": uuid4(), "pid": uuid4(), "rid": uuid4(), "req": uuid4()},
        )
    assert _constraint_name(exc_info.value) == "rwe_project_id_fkey"


def test_review_run_fk(db_session: Session) -> None:
    """Missing review_run fires rwe_project_review_run_fkey."""
    pid = uuid4()
    db_session.execute(
        text("INSERT INTO projects (id, name) VALUES (:id, :name)"),
        {"id": pid, "name": "fk-test"},
    )
    db_session.flush()

    with pytest.raises(sa_exc.IntegrityError) as exc_info:
        db_session.execute(
            text(
                "INSERT INTO review_workflow_executions "
                "(id, project_id, review_run_id, request_id, attempt_number) "
                "VALUES (:id, :pid, :rid, :req, 1)"
            ),
            {"id": uuid4(), "pid": pid, "rid": uuid4(), "req": uuid4()},
        )
    assert _constraint_name(exc_info.value) == "rwe_project_review_run_fkey"


def test_review_run_wrong_project(db_session: Session) -> None:
    """ReviewRun from different project fires rwe_project_review_run_fkey."""
    pid1, rid1 = _make_project(db_session)
    pid2 = uuid4()
    db_session.execute(
        text("INSERT INTO projects (id, name) VALUES (:id, :name)"),
        {"id": pid2, "name": "p2"},
    )
    db_session.flush()

    with pytest.raises(sa_exc.IntegrityError) as exc_info:
        db_session.execute(
            text(
                "INSERT INTO review_workflow_executions "
                "(id, project_id, review_run_id, request_id, attempt_number) "
                "VALUES (:id, :pid, :rid, :req, 1)"
            ),
            {"id": uuid4(), "pid": pid2, "rid": rid1, "req": uuid4()},
        )
    assert _constraint_name(exc_info.value) == "rwe_project_review_run_fkey"


def test_lease_missing_worker(db_session: Session) -> None:
    """RUNNING without worker_id fires rwe_lease_status_check."""
    pid, rid = _make_project(db_session)
    with pytest.raises(sa_exc.IntegrityError) as exc_info:
        db_session.execute(
            text(
                "INSERT INTO review_workflow_executions "
                "(id, project_id, review_run_id, request_id, attempt_number, status, "
                "processing_token, processing_started_at) "
                "VALUES (:id, :pid, :rid, :req, 1, 'running', :tok, :ts)"
            ),
            {
                "id": uuid4(),
                "pid": pid,
                "rid": rid,
                "req": uuid4(),
                "tok": uuid4(),
                "ts": datetime.now(UTC),
            },
        )
    assert _constraint_name(exc_info.value) == "rwe_lease_status_check"


def test_lease_queued_with_worker(db_session: Session) -> None:
    """QUEUED with worker_id fires rwe_lease_status_check."""
    pid, rid = _make_project(db_session)
    with pytest.raises(sa_exc.IntegrityError) as exc_info:
        db_session.execute(
            text(
                "INSERT INTO review_workflow_executions "
                "(id, project_id, review_run_id, request_id, attempt_number, status, worker_id) "
                "VALUES (:id, :pid, :rid, :req, 1, 'queued', 'w1')"
            ),
            {"id": uuid4(), "pid": pid, "rid": rid, "req": uuid4()},
        )
    assert _constraint_name(exc_info.value) == "rwe_lease_status_check"


def test_lease_valid_three_fields(db_session: Session) -> None:
    """RUNNING with all three fields succeeds."""
    pid, rid = _make_project(db_session)
    db_session.execute(
        text(
            "INSERT INTO review_workflow_executions "
            "(id, project_id, review_run_id, request_id, attempt_number, status, "
            "processing_token, processing_started_at, worker_id) "
            "VALUES (:id, :pid, :rid, :req, 1, 'running', :tok, :ts, :wid)"
        ),
        {
            "id": uuid4(),
            "pid": pid,
            "rid": rid,
            "req": uuid4(),
            "tok": uuid4(),
            "ts": datetime.now(UTC),
            "wid": "w1",
        },
    )
    db_session.flush()


# -- constraint names discovery --


class TestConstraintNames:
    def test_check_constraint_names(self, test_engine: Engine) -> None:
        inspector = inspect(test_engine)
        names = {cc["name"] for cc in inspector.get_check_constraints("review_workflow_executions")}
        for n in (
            "rwe_status_check",
            "rwe_lease_coherence_check",
            "rwe_lease_status_check",
            "rwe_error_status_check",
            "rwe_completed_at_check",
            "rwe_sync_coherence_check",
            "rwe_sync_lease_coherence_check",
            "rwe_sync_lease_status_check",
        ):
            assert n in names, f"Missing {n}"

    def test_unique_indexes(self, test_engine: Engine) -> None:
        names = {
            idx["name"] for idx in inspect(test_engine).get_indexes("review_workflow_executions")
        }
        assert "rwe_one_active_per_run" in names
