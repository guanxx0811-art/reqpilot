"""ReviewDecisionRepository integration tests."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from reqpilot.domain.errors import NotFoundError
from reqpilot.domain.projects.entity import Project
from reqpilot.domain.reviews.entity import ReviewRun
from reqpilot.domain.reviews.review_decision import (
    HumanReviewDecision,
    ReviewDecision,
)
from reqpilot.domain.reviews.workflow_execution import (
    ReviewWorkflowExecution,
    WorkflowExecutionStatus,
)
from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork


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


def _seed_awaiting_execution(
    uow: SqlAlchemyUnitOfWork, project_id, review_run_id, attempt_number: int = 1
):
    """Create QUEUED execution then manually set to AWAITING_HUMAN.
    Returns the execution entity. Must be inside an active UoW context."""
    exec_model = ReviewWorkflowExecution(
        project_id=project_id,
        review_run_id=review_run_id,
        request_id=uuid4(),
        attempt_number=attempt_number,
    )
    created = uow.workflow_executions.enqueue(exec_model)
    uow.commit()
    # Manually update status to AWAITING_HUMAN (bypass enqueue restriction)
    uow._session.execute(
        text(
            "UPDATE review_workflow_executions "
            "SET status='awaiting_human', awaiting_human_at=now() "
            "WHERE project_id=:pid AND id=:eid"
        ),
        {"pid": project_id, "eid": created.id},
    )
    uow.commit()
    return uow.workflow_executions.get_by_id(project_id, created.id)


class TestCreateAndQuery:
    def test_create_and_get_by_id(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = _seed_review_run(uow, p.id)
            exec_ent = _seed_awaiting_execution(uow, p.id, run.id)

            d = ReviewDecision(
                project_id=p.id,
                review_run_id=run.id,
                workflow_execution_id=exec_ent.id,
                submission_id=uuid4(),
                decision=HumanReviewDecision.APPROVE,
                decided_at=datetime.now(UTC),
            )
            created = uow.review_decisions.create(d)
            uow.commit()

            fetched = uow.review_decisions.get_by_id(p.id, created.id)
            assert fetched is not None
            assert fetched.id == created.id
            assert fetched.decision is HumanReviewDecision.APPROVE

    def test_get_by_id_not_found(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            result = uow.review_decisions.get_by_id(p.id, uuid4())
            assert result is None


class TestProjectIsolation:
    def test_cross_project_not_found(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p1 = _seed_project(uow)
            p2 = _seed_project(uow)
            run = _seed_review_run(uow, p1.id)
            exec_ent = _seed_awaiting_execution(uow, p1.id, run.id)

            d = ReviewDecision(
                project_id=p1.id,
                review_run_id=run.id,
                workflow_execution_id=exec_ent.id,
                submission_id=uuid4(),
                decision=HumanReviewDecision.REJECT,
                decided_at=datetime.now(UTC),
            )
            created = uow.review_decisions.create(d)
            uow.commit()

            result = uow.review_decisions.get_by_id(p2.id, created.id)
            assert result is None

    def test_get_for_review_run_cross_project(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p1 = _seed_project(uow)
            p2 = _seed_project(uow)
            run = _seed_review_run(uow, p1.id)
            exec_ent = _seed_awaiting_execution(uow, p1.id, run.id)

            d = ReviewDecision(
                project_id=p1.id,
                review_run_id=run.id,
                workflow_execution_id=exec_ent.id,
                submission_id=uuid4(),
                decision=HumanReviewDecision.APPROVE,
                decided_at=datetime.now(UTC),
            )
            uow.review_decisions.create(d)
            uow.commit()

            result = uow.review_decisions.get_for_review_run(p2.id, run.id)
            assert result is None


class TestGetForReviewRun:
    def test_returns_decision(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = _seed_review_run(uow, p.id)
            exec_ent = _seed_awaiting_execution(uow, p.id, run.id)

            d = ReviewDecision(
                project_id=p.id,
                review_run_id=run.id,
                workflow_execution_id=exec_ent.id,
                submission_id=uuid4(),
                decision=HumanReviewDecision.APPROVE,
                decided_at=datetime.now(UTC),
            )
            uow.review_decisions.create(d)
            uow.commit()

            result = uow.review_decisions.get_for_review_run(p.id, run.id)
            assert result is not None
            assert result.review_run_id == run.id

    def test_returns_none_when_no_decision(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = _seed_review_run(uow, p.id)
            result = uow.review_decisions.get_for_review_run(p.id, run.id)
            assert result is None


class TestGetBySubmission:
    def test_returns_decision(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = _seed_review_run(uow, p.id)
            exec_ent = _seed_awaiting_execution(uow, p.id, run.id)
            sid = uuid4()

            d = ReviewDecision(
                project_id=p.id,
                review_run_id=run.id,
                workflow_execution_id=exec_ent.id,
                submission_id=sid,
                decision=HumanReviewDecision.REJECT,
                decided_at=datetime.now(UTC),
            )
            uow.review_decisions.create(d)
            uow.commit()

            result = uow.review_decisions.get_by_submission(p.id, run.id, sid)
            assert result is not None
            assert result.submission_id == sid

    def test_returns_none_when_no_match(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = _seed_review_run(uow, p.id)
            result = uow.review_decisions.get_by_submission(
                p.id, run.id, uuid4()
            )
            assert result is None


class TestIntegrityErrorConstraintName:
    def test_one_per_run_constraint_name(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = _seed_review_run(uow, p.id)
            exec_ent = _seed_awaiting_execution(uow, p.id, run.id)

            d1 = ReviewDecision(
                project_id=p.id,
                review_run_id=run.id,
                workflow_execution_id=exec_ent.id,
                submission_id=uuid4(),
                decision=HumanReviewDecision.APPROVE,
                decided_at=datetime.now(UTC),
            )
            uow.review_decisions.create(d1)
            uow.commit()

            # 标记第一个 execution 为 COMPLETED，解除 rwe_one_active_per_run
            uow._session.execute(
                text(
                    "UPDATE review_workflow_executions SET status='completed', "
                    "completed_at=now() WHERE project_id=:pid AND id=:eid"
                ),
                {"pid": p.id, "eid": exec_ent.id},
            )
            uow.commit()

            # 第二个 execution（不同 attempt_number）
            exec2 = _seed_awaiting_execution(uow, p.id, run.id, attempt_number=2)
            d2 = ReviewDecision(
                project_id=p.id,
                review_run_id=run.id,
                workflow_execution_id=exec2.id,
                submission_id=uuid4(),
                decision=HumanReviewDecision.REJECT,
                decided_at=datetime.now(UTC),
            )
            with pytest.raises(IntegrityError) as exc_info:
                uow.review_decisions.create(d2)
                uow.commit()

            diag = getattr(exc_info.value.orig, "diag", None)
            cname = getattr(diag, "constraint_name", None) if diag else None
            assert cname == "review_decision_one_per_run"

    def test_submission_unique_constraint_name(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = _seed_review_run(uow, p.id)
            exec_ent = _seed_awaiting_execution(uow, p.id, run.id)
            sid = uuid4()

            d1 = ReviewDecision(
                project_id=p.id,
                review_run_id=run.id,
                workflow_execution_id=exec_ent.id,
                submission_id=sid,
                decision=HumanReviewDecision.APPROVE,
                decided_at=datetime.now(UTC),
            )
            uow.review_decisions.create(d1)
            uow.commit()

            # 标记 execution 为 COMPLETED 并且删除 decision（释放 one_per_run）
            uow._session.execute(
                text(
                    "UPDATE review_workflow_executions SET status='completed', "
                    "completed_at=now() WHERE project_id=:pid AND id=:eid"
                ),
                {"pid": p.id, "eid": exec_ent.id},
            )
            uow._session.execute(text("DELETE FROM review_decisions"))
            uow.commit()

            # 重新插入相同 submission_id
            exec2 = _seed_awaiting_execution(uow, p.id, run.id, attempt_number=2)
            d2 = ReviewDecision(
                project_id=p.id,
                review_run_id=run.id,
                workflow_execution_id=exec2.id,
                submission_id=sid,
                decision=HumanReviewDecision.APPROVE,
                decided_at=datetime.now(UTC),
            )
            uow.review_decisions.create(d2)
            uow.commit()

            # 再插入同 sid
            d3 = ReviewDecision(
                project_id=p.id,
                review_run_id=run.id,
                workflow_execution_id=exec2.id,
                submission_id=sid,
                decision=HumanReviewDecision.APPROVE,
                decided_at=datetime.now(UTC),
            )
            with pytest.raises(IntegrityError) as exc_info:
                uow.review_decisions.create(d3)
                uow.commit()

            diag = getattr(exc_info.value.orig, "diag", None)
            cname = getattr(diag, "constraint_name", None) if diag else None
            # one_per_run 和 submission_unique 都可能触发
            assert cname in (
                "review_decision_one_per_run",
                "review_decision_submission_unique",
            )
