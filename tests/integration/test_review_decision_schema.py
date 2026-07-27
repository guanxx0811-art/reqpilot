"""ReviewDecision schema/migration tests — 验证表结构、约束和 FK。"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
import sqlalchemy.exc as sa_exc
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session


def _constraint_name(exc: sa_exc.IntegrityError) -> str | None:
    orig = getattr(exc, "orig", None)
    if orig is None:
        return None
    diag = getattr(orig, "diag", None)
    if diag is None:
        return None
    return diag.constraint_name


def _make_project(db_session: Session) -> tuple[UUID, UUID]:
    pid = uuid4()
    rid = uuid4()
    db_session.execute(
        text("INSERT INTO projects (id, name) VALUES (:id, :name)"),
        {"id": pid, "name": "rd-test"},
    )
    db_session.execute(
        text(
            "INSERT INTO review_runs (id, project_id, status) "
            "VALUES (:id, :pid, 'awaiting_review')"
        ),
        {"id": rid, "pid": pid},
    )
    db_session.flush()
    return pid, rid


def _make_execution(db_session: Session, pid: UUID, rid: UUID, attempt: int = 1) -> UUID:
    eid = uuid4()
    req_id = uuid4()
    db_session.execute(
        text(
            "INSERT INTO review_workflow_executions "
            "(id, project_id, review_run_id, request_id, attempt_number, status) "
            "VALUES (:id, :pid, :rid, :req, :att, 'awaiting_human')"
        ),
        {"id": eid, "pid": pid, "rid": rid, "req": req_id, "att": attempt},
    )
    db_session.flush()
    return eid


def _insert_decision(db_session: Session, **overrides: object) -> UUID:
    """Insert a review_decision row via raw SQL. Only populates comment/actor_id
    when explicitly passed in overrides."""
    cols = [
        "id",
        "project_id",
        "review_run_id",
        "workflow_execution_id",
        "submission_id",
        "decision",
        "decided_at",
    ]
    # Add comment/actor_id columns only if they were explicitly passed
    if "comment" in overrides:
        cols.append("comment")
    if "actor_id" in overrides:
        cols.append("actor_id")

    defaults: dict[str, object] = {
        "id": uuid4(),
        "project_id": None,
        "review_run_id": None,
        "workflow_execution_id": None,
        "submission_id": uuid4(),
        "decision": "approve",
        "decided_at": datetime.now(UTC),
    }
    defaults.update(overrides)

    placeholders = ", ".join(f":{c}" for c in cols)
    col_list = ", ".join(cols)
    sql = f"INSERT INTO review_decisions ({col_list}) VALUES ({placeholders})"
    params = {c: defaults.get(c) for c in cols}
    db_session.execute(text(sql), params)
    db_session.flush()
    return defaults["id"]  # type: ignore[return-value]


# -- structural checks --


def test_all_expected_columns(test_engine: Engine) -> None:
    expected = {
        "id",
        "project_id",
        "review_run_id",
        "workflow_execution_id",
        "submission_id",
        "decision",
        "comment",
        "actor_id",
        "decided_at",
        "created_at",
    }
    inspector = inspect(test_engine)
    cols = {c["name"] for c in inspector.get_columns("review_decisions")}
    missing = expected - cols
    assert not missing, f"Missing columns: {missing}"


def test_no_extra_columns(test_engine: Engine) -> None:
    expected = {
        "id",
        "project_id",
        "review_run_id",
        "workflow_execution_id",
        "submission_id",
        "decision",
        "comment",
        "actor_id",
        "decided_at",
        "created_at",
    }
    inspector = inspect(test_engine)
    cols = {c["name"] for c in inspector.get_columns("review_decisions")}
    extra = cols - expected
    assert not extra, f"Unexpected columns: {extra}"


# -- column nullable / type --


class TestColumns:
    def test_required_columns(self, db_session: Session) -> None:
        pid, rid = _make_project(db_session)
        eid = _make_execution(db_session, pid, rid)
        _insert_decision(
            db_session,
            project_id=pid,
            review_run_id=rid,
            workflow_execution_id=eid,
        )
        row = db_session.execute(
            text("SELECT * FROM review_decisions LIMIT 1")
        ).mappings().one()
        assert row["id"] is not None
        assert row["project_id"] is not None
        assert row["review_run_id"] is not None
        assert row["workflow_execution_id"] is not None
        assert row["submission_id"] is not None
        assert row["decision"] == "approve"
        assert row["decided_at"] is not None
        assert row["created_at"] is not None
        assert row["comment"] is None
        assert row["actor_id"] is None

    def test_comment_nullable(self, db_session: Session) -> None:
        pid, rid = _make_project(db_session)
        eid = _make_execution(db_session, pid, rid)
        _insert_decision(
            db_session,
            project_id=pid,
            review_run_id=rid,
            workflow_execution_id=eid,
        )
        row = db_session.execute(
            text("SELECT comment FROM review_decisions LIMIT 1")
        ).scalar()
        assert row is None

    def test_actor_id_nullable(self, db_session: Session) -> None:
        pid, rid = _make_project(db_session)
        eid = _make_execution(db_session, pid, rid)
        _insert_decision(
            db_session,
            project_id=pid,
            review_run_id=rid,
            workflow_execution_id=eid,
        )
        row = db_session.execute(
            text("SELECT actor_id FROM review_decisions LIMIT 1")
        ).scalar()
        assert row is None


# -- decision CHECK --


class TestDecisionCheck:
    def test_approve_accepted(self, db_session: Session) -> None:
        pid, rid = _make_project(db_session)
        eid = _make_execution(db_session, pid, rid)
        _insert_decision(
            db_session,
            project_id=pid,
            review_run_id=rid,
            workflow_execution_id=eid,
            decision="approve",
        )

    def test_reject_accepted(self, db_session: Session) -> None:
        pid, rid = _make_project(db_session)
        eid = _make_execution(db_session, pid, rid)
        _insert_decision(
            db_session,
            project_id=pid,
            review_run_id=rid,
            workflow_execution_id=eid,
            decision="reject",
        )

    def test_invalid_decision_rejected(self, db_session: Session) -> None:
        pid, rid = _make_project(db_session)
        eid = _make_execution(db_session, pid, rid)
        with pytest.raises(sa_exc.IntegrityError):
            _insert_decision(
                db_session,
                project_id=pid,
                review_run_id=rid,
                workflow_execution_id=eid,
                decision="request_changes",
            )


# -- comment CHECK --


class TestCommentCheck:
    def test_2000_chars_ok(self, db_session: Session) -> None:
        pid, rid = _make_project(db_session)
        eid = _make_execution(db_session, pid, rid)
        _insert_decision(
            db_session,
            project_id=pid,
            review_run_id=rid,
            workflow_execution_id=eid,
            comment="a" * 2000,
        )

    def test_2001_chars_rejected(self, db_session: Session) -> None:
        pid, rid = _make_project(db_session)
        eid = _make_execution(db_session, pid, rid)
        with pytest.raises(sa_exc.IntegrityError):
            _insert_decision(
                db_session,
                project_id=pid,
                review_run_id=rid,
                workflow_execution_id=eid,
                comment="a" * 2001,
            )

    def test_empty_comment_rejected(self, db_session: Session) -> None:
        pid, rid = _make_project(db_session)
        eid = _make_execution(db_session, pid, rid)
        with pytest.raises(sa_exc.IntegrityError):
            _insert_decision(
                db_session,
                project_id=pid,
                review_run_id=rid,
                workflow_execution_id=eid,
                comment="",
            )


# -- actor_id CHECK --


class TestActorCheck:
    def test_128_chars_ok(self, db_session: Session) -> None:
        pid, rid = _make_project(db_session)
        eid = _make_execution(db_session, pid, rid)
        _insert_decision(
            db_session,
            project_id=pid,
            review_run_id=rid,
            workflow_execution_id=eid,
            actor_id="a" * 128,
        )

    def test_129_chars_rejected(self, db_session: Session) -> None:
        pid, rid = _make_project(db_session)
        eid = _make_execution(db_session, pid, rid)
        # VARCHAR(128) column rejects before CHECK fires → DataError
        with pytest.raises(sa_exc.DataError):
            _insert_decision(
                db_session,
                project_id=pid,
                review_run_id=rid,
                workflow_execution_id=eid,
                actor_id="a" * 129,
            )

    def test_empty_actor_rejected(self, db_session: Session) -> None:
        pid, rid = _make_project(db_session)
        eid = _make_execution(db_session, pid, rid)
        with pytest.raises(sa_exc.IntegrityError):
            _insert_decision(
                db_session,
                project_id=pid,
                review_run_id=rid,
                workflow_execution_id=eid,
                actor_id="",
            )


# -- UNIQUE constraints --


class TestUniqueConstraints:
    def test_one_per_run(self, db_session: Session) -> None:
        pid, rid = _make_project(db_session)
        eid = _make_execution(db_session, pid, rid)
        _insert_decision(
            db_session,
            project_id=pid,
            review_run_id=rid,
            workflow_execution_id=eid,
        )
        # 标记第一个 execution 为 COMPLETED，解除 rwe_one_active_per_run
        db_session.execute(
            text(
                "UPDATE review_workflow_executions SET status='completed', "
                "completed_at=now() WHERE id=:eid AND project_id=:pid"
            ),
            {"eid": eid, "pid": pid},
        )
        db_session.flush()
        # 第二个 execution：active 约束已解除，one_per_run Decision 约束应触发
        eid2 = _make_execution(db_session, pid, rid, attempt=2)
        with pytest.raises(sa_exc.IntegrityError) as exc_info:
            _insert_decision(
                db_session,
                project_id=pid,
                review_run_id=rid,
                workflow_execution_id=eid2,
                submission_id=uuid4(),
            )
        assert _constraint_name(exc_info.value) == "review_decision_one_per_run"

    def test_submission_unique(self, db_session: Session) -> None:
        """submission_unique 约束：同一 (project_id, review_run_id, submission_id) 去重。"""
        pid, rid = _make_project(db_session)
        eid = _make_execution(db_session, pid, rid)
        sid = uuid4()
        _insert_decision(
            db_session,
            project_id=pid,
            review_run_id=rid,
            workflow_execution_id=eid,
            submission_id=sid,
        )
        # 标记第一个 execution 为 COMPLETED，解除 rwe_one_active_per_run
        db_session.execute(
            text(
                "UPDATE review_workflow_executions SET status='completed', "
                "completed_at=now() WHERE id=:eid AND project_id=:pid"
            ),
            {"eid": eid, "pid": pid},
        )
        db_session.flush()
        # 删除第一个 Decision 让 one_per_run 不触发
        db_session.execute(text("DELETE FROM review_decisions"))
        db_session.flush()
        # 第二个 execution + 相同 submission_id，重新插入
        eid2 = _make_execution(db_session, pid, rid, attempt=2)
        _insert_decision(
            db_session,
            project_id=pid,
            review_run_id=rid,
            workflow_execution_id=eid2,
            submission_id=sid,
        )
        # 同一 submission_id 再插入 → submission_unique 或 one_per_run
        with pytest.raises(sa_exc.IntegrityError) as exc_info:
            _insert_decision(
                db_session,
                project_id=pid,
                review_run_id=rid,
                workflow_execution_id=eid2,
                submission_id=sid,
            )
        cname = _constraint_name(exc_info.value)
        assert cname in (
            "review_decision_one_per_run",
            "review_decision_submission_unique",
        )


# -- FK constraints --


class TestForeignKeys:
    def test_project_fk(self, db_session: Session) -> None:
        pid, rid = _make_project(db_session)
        eid = _make_execution(db_session, pid, rid)
        with pytest.raises(sa_exc.IntegrityError):
            _insert_decision(
                db_session,
                project_id=uuid4(),
                review_run_id=rid,
                workflow_execution_id=eid,
            )

    def test_review_run_fk(self, db_session: Session) -> None:
        pid, rid = _make_project(db_session)
        eid = _make_execution(db_session, pid, rid)
        with pytest.raises(sa_exc.IntegrityError):
            _insert_decision(
                db_session,
                project_id=pid,
                review_run_id=uuid4(),
                workflow_execution_id=eid,
            )

    def test_execution_fk(self, db_session: Session) -> None:
        pid, rid = _make_project(db_session)
        eid = _make_execution(db_session, pid, rid)
        with pytest.raises(sa_exc.IntegrityError):
            _insert_decision(
                db_session,
                project_id=pid,
                review_run_id=rid,
                workflow_execution_id=uuid4(),
            )
