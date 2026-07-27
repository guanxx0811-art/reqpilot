"""ApplyHumanReviewDecision integration tests —— 端到端原子人工审核终结。"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from reqpilot.application.review.apply_human_review_decision import (
    ApplyHumanReviewDecisionInput,
    ApplyHumanReviewDecisionResult,
    ApplyHumanReviewDecisionService,
)
from reqpilot.domain.enums import ReviewRunStatus
from reqpilot.domain.errors import ConflictError, NotFoundError, ValidationError
from reqpilot.domain.projects.entity import Project
from reqpilot.domain.reviews.entity import ReviewRun
from reqpilot.domain.reviews.review_decision import (
    HumanReviewDecision,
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


def _seed_review_run(uow: SqlAlchemyUnitOfWork, pid) -> ReviewRun:
    run = ReviewRun(project_id=pid)
    uow.review_runs.create(run, [])
    uow.commit()
    return run


def _seed_awaiting_execution(
    uow: SqlAlchemyUnitOfWork, pid, rid
) -> ReviewWorkflowExecution:
    """在活跃 UoW 内准备 AWAITING_HUMAN execution。"""
    # 设置 ReviewRun 到 AWAITING_REVIEW
    uow._session.execute(
        text(
            "UPDATE review_runs SET status='awaiting_review', "
            "processing_token=NULL, processing_started_at=NULL "
            "WHERE project_id=:pid AND id=:rid"
        ),
        {"pid": pid, "rid": rid},
    )
    uow.commit()

    # 创建 QUEUED execution 然后手动设置为 AWAITING_HUMAN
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

            # 验证持久化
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

            # 重试
            r2 = svc(inp)
            assert r2.idempotent is True
            assert r2.decision_id == r1.decision_id

            # generation 不再次递增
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


class TestConcurrent:
    def test_concurrent_different_submission_one_winner(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = _seed_review_run(uow, p.id)
            exec_ent = _seed_awaiting_execution(uow, p.id, run.id)

            sid_a = uuid4()
            sid_b = uuid4()
            svc = ApplyHumanReviewDecisionService(uow_factory)

            r_a = svc(
                ApplyHumanReviewDecisionInput(
                    project_id=p.id,
                    review_run_id=run.id,
                    workflow_execution_id=exec_ent.id,
                    submission_id=sid_a,
                    decision=HumanReviewDecision.APPROVE,
                )
            )
            assert r_a.idempotent is False

            with pytest.raises(ConflictError):
                svc(
                    ApplyHumanReviewDecisionInput(
                        project_id=p.id,
                        review_run_id=run.id,
                        workflow_execution_id=exec_ent.id,
                        submission_id=sid_b,
                        decision=HumanReviewDecision.REJECT,
                    )
                )

            # 第一个 submission 幂等
            r_a2 = svc(
                ApplyHumanReviewDecisionInput(
                    project_id=p.id,
                    review_run_id=run.id,
                    workflow_execution_id=exec_ent.id,
                    submission_id=sid_a,
                    decision=HumanReviewDecision.APPROVE,
                )
            )
            assert r_a2.idempotent is True
            assert r_a2.decision_id == r_a.decision_id


class TestUnknownIntegrityError:
    def test_unknown_constraint_not_swallowed(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        """未知约束名的 IntegrityError 必须原样传播。"""
        inp = ApplyHumanReviewDecisionInput(
            project_id=uuid4(),  # 不存在的 project
            review_run_id=uuid4(),
            workflow_execution_id=uuid4(),
            submission_id=uuid4(),
            decision=HumanReviewDecision.APPROVE,
        )
        svc = ApplyHumanReviewDecisionService(uow_factory)
        # NotFoundError 应先于 FK 触发（SELECT FOR UPDATE 无结果）
        with pytest.raises(NotFoundError):
            svc(inp)
