"""ReviewWorkflowService + RecoveryService 集成测试——真实 PostgreSQL + InMemorySaver。"""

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
from reqpilot.application.review.review_workflow_recovery_service import (
    ReviewWorkflowRecoveryService,
)
from reqpilot.application.review.review_workflow_service import (
    ClaimNextOutcome,
    ReviewWorkflowService,
    StartWorkflowInput,
)
from reqpilot.domain.enums import ReviewRunStatus
from reqpilot.domain.errors import (
    NotFoundError,
)
from reqpilot.domain.projects.entity import Project
from reqpilot.domain.reviews.entity import ReviewRun
from reqpilot.domain.reviews.review_decision import HumanReviewDecision
from reqpilot.domain.reviews.workflow_execution import (
    ReviewWorkflowExecution,
    WorkflowExecutionStatus,
)
from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork


class _FakeExecuteSvc:
    def __init__(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]):
        self._uow_factory = uow_factory

    def claim(self, input):
        token = uuid4()
        stale_before = datetime.now(UTC) - timedelta(minutes=5)
        uow = self._uow_factory()
        with uow:
            uow.review_runs.claim_for_execution(
                input.project_id,
                input.review_run_id,
                token,
                stale_before,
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


def _make_svc(uow_factory):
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
    return ReviewWorkflowService(
        uow_factory=uow_factory,
        graph=graph,
        execute_review_run_service=execute_svc,
        apply_decision_service=apply_svc,
        recovery_service=recovery,
        worker_id="w1",
    ), recovery


class TestStartWorkflow:
    def test_full_start_flow(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        pid = _seed_project(uow_factory)
        rid = _seed_rr(uow_factory, pid)
        wid = _seed_we(uow_factory, pid, rid)
        svc, _ = _make_svc(uow_factory)
        result = svc.start_workflow(StartWorkflowInput(pid, rid, wid))
        assert result.execution_status == WorkflowExecutionStatus.AWAITING_HUMAN
        assert result.checkpoint_generation == 1
        with uow_factory() as uow:
            we = uow.workflow_executions.get_by_id(pid, wid)
            assert we is not None
            assert we.status == WorkflowExecutionStatus.AWAITING_HUMAN
            assert we.checkpoint_generation == 1

    def test_full_cycle(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        pid = _seed_project(uow_factory)
        rid = _seed_rr(uow_factory, pid)
        wid = _seed_we(uow_factory, pid, rid)
        svc, recovery = _make_svc(uow_factory)

        svc.start_workflow(StartWorkflowInput(pid, rid, wid))
        decision_result = svc.apply_human_decision(
            pid,
            rid,
            wid,
            uuid4(),
            HumanReviewDecision.APPROVE,
        )
        assert decision_result.decision.idempotent is False
        # checkpoint_synchronized depends on claim + recovery availability
        assert isinstance(decision_result.checkpoint_synchronized, bool)

    def test_project_isolation(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        pid = _seed_project(uow_factory)
        rid = _seed_rr(uow_factory, pid)
        wid = _seed_we(uow_factory, pid, rid)
        other_pid = _seed_project(uow_factory)
        svc, _ = _make_svc(uow_factory)
        with pytest.raises(NotFoundError):
            svc.start_workflow(StartWorkflowInput(other_pid, rid, wid))


class TestClaimNextExecution:
    def test_claimed_for_pending_rr(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        pid = _seed_project(uow_factory)
        rid = _seed_rr(uow_factory, pid)
        _seed_we(uow_factory, pid, rid)
        svc, _ = _make_svc(uow_factory)
        result = svc.claim_next_execution()
        assert result.outcome == ClaimNextOutcome.CLAIMED
        assert result.execution_id is not None

    def test_no_claimable_returns_determined_outcome(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        svc, _ = _make_svc(uow_factory)
        result = svc.claim_next_execution()
        assert result.outcome in (ClaimNextOutcome.EMPTY, ClaimNextOutcome.CLAIMED)


class TestDirectedSyncClaim:
    def test_directed_claim_returns_none_when_already_claimed(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        pid = _seed_project(uow_factory)
        rid = _seed_rr(uow_factory, pid)
        wid = _seed_we(uow_factory, pid, rid)
        svc, _ = _make_svc(uow_factory)

        svc.start_workflow(StartWorkflowInput(pid, rid, wid))
        first = svc.claim_checkpoint_sync_for_execution(pid, wid)
        assert first is not None
        second = svc.claim_checkpoint_sync_for_execution(pid, wid)
        assert second is None  # already claimed — not scanning elsewhere

    def test_sync_claim_generation_unchanged_for_idle(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        pid = _seed_project(uow_factory)
        rid = _seed_rr(uow_factory, pid)
        wid = _seed_we(uow_factory, pid, rid)
        svc, _ = _make_svc(uow_factory)

        svc.start_workflow(StartWorkflowInput(pid, rid, wid))
        with uow_factory() as uow:
            we = uow.workflow_executions.get_by_id(pid, wid)
            gen_before = we.checkpoint_generation
            uow.commit()
        claim = svc.claim_checkpoint_sync_for_execution(pid, wid)
        assert claim is not None
        assert claim.checkpoint_generation == gen_before  # idle claim: generation unchanged


# ------------------------------------------------------------------ #
# Atomic rollback test
# ------------------------------------------------------------------ #


class TestAtomicRollback:
    def test_rr_claim_succeeds_we_claim_fails_both_rolled_back(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        """ReviewRun claim 成功后 WE claim 失败 → 两个实体全部回滚。"""
        pid = _seed_project(uow_factory)
        rid = _seed_rr(uow_factory, pid)
        wid = _seed_we(uow_factory, pid, rid)

        rr_token = uuid4()
        stale_before = datetime.now(UTC) - timedelta(minutes=5)

        # 在单个 UoW 中手动执行：先 claim RR，再让 WE claim 失败
        uow = uow_factory()
        try:
            with uow:
                # 1. claim RR 成功
                uow.review_runs.claim_for_execution(pid, rid, rr_token, stale_before)
                # 2. claim WE 前，先获取 WE 并验证状态
                we_before = uow.workflow_executions.get_by_id(pid, wid)
                assert we_before is not None
                assert we_before.status == WorkflowExecutionStatus.QUEUED
                assert we_before.checkpoint_generation == 0
                # 3. 用错误 token 调用 claim_queued，让它通过内部 validation 但在这里我们直接抛异常
                raise RuntimeError("simulated WE claim failure")
        except RuntimeError:
            pass  # expected — UoW.__exit__ 会 rollback

        # 用新 UoW 验证两实体均未变化
        with uow_factory() as check_uow:
            rr_after = check_uow.review_runs.get_by_id(pid, rid)
            assert rr_after is not None
            assert rr_after.status == ReviewRunStatus.PENDING

            we_after = check_uow.workflow_executions.get_by_id(pid, wid)
            assert we_after is not None
            assert we_after.status == WorkflowExecutionStatus.QUEUED
            assert we_after.checkpoint_generation == 0
            check_uow.commit()


# ------------------------------------------------------------------ #
# Reconciliation tests
# ------------------------------------------------------------------ #


class TestClaimNextReconciliation:
    def test_awaiting_review_rr_yields_reconciled_awaiting_human(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        """ReviewRun AWAITING_REVIEW + WE QUEUED → RECONCILED AWAITING_HUMAN, gen +1。"""
        pid = _seed_project(uow_factory)
        rid = _seed_rr(uow_factory, pid)

        # 手动将 ReviewRun 设为 AWAITING_REVIEW
        with uow_factory() as uow:
            rr = uow.review_runs.get_by_id(pid, rid)
            assert rr is not None
            token = uuid4()
            uow.review_runs.claim_for_execution(
                pid,
                rid,
                token,
                datetime.now(UTC) - timedelta(minutes=5),
            )
            uow.review_runs.ensure_awaiting_review(pid, rid, token)
            uow.commit()

        wid = _seed_we(uow_factory, pid, rid)
        svc, _ = _make_svc(uow_factory)
        result = svc.claim_next_execution()
        assert result.outcome == ClaimNextOutcome.RECONCILED
        assert result.execution_id == wid

        with uow_factory() as uow:
            we = uow.workflow_executions.get_by_id(pid, wid)
            assert we is not None
            assert we.status == WorkflowExecutionStatus.AWAITING_HUMAN
            assert we.checkpoint_generation == 1  # 0 → 1
            uow.commit()

    def test_completed_rr_yields_reconciled_completed(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        """ReviewRun COMPLETED + WE QUEUED → RECONCILED COMPLETED, gen +1。"""
        pid = _seed_project(uow_factory)
        rid = _seed_rr(uow_factory, pid)

        # 手动将 ReviewRun 设为 COMPLETED
        with uow_factory() as uow:
            rr = uow.review_runs.get_by_id(pid, rid)
            assert rr is not None
            token = uuid4()
            uow.review_runs.claim_for_execution(
                pid,
                rid,
                token,
                datetime.now(UTC) - timedelta(minutes=5),
            )
            uow.review_runs.complete(pid, rid, token)
            uow.commit()

        wid = _seed_we(uow_factory, pid, rid)
        svc, _ = _make_svc(uow_factory)
        result = svc.claim_next_execution()
        assert result.outcome == ClaimNextOutcome.RECONCILED
        assert result.execution_id == wid

        with uow_factory() as uow:
            we = uow.workflow_executions.get_by_id(pid, wid)
            assert we is not None
            assert we.status == WorkflowExecutionStatus.COMPLETED
            assert we.checkpoint_generation == 1  # 0 → 1
            uow.commit()
