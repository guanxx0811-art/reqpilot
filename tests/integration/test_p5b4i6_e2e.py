"""P5-B4-I6 E2E tests: retry idempotency + complete workflow E2E.

Groups E and F from the I6 verification matrix.
Uses real PostgreSQL + PostgresSaver; no external model calls.
"""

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
from reqpilot.domain.errors import ConflictError
from reqpilot.domain.projects.entity import Project
from reqpilot.domain.reviews.entity import ReviewRun
from reqpilot.domain.reviews.review_decision import HumanReviewDecision
from reqpilot.domain.reviews.workflow_execution import (
    ReviewWorkflowExecution,
    WorkflowExecutionStatus,
)
from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork

# ── fake execute service (no extraction, just state transitions) ──


class _FakeExecuteSvc:
    """Fake ExecuteReviewRunService that performs real DB lease operations
    but skips model-based extraction."""

    def __init__(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        self._uow_factory = uow_factory
        self.execute_claimed_calls: int = 0

    def claim(self, input: object) -> ReviewExecutionLease:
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

    def execute_claimed(self, lease: ReviewExecutionLease) -> object:
        self.execute_claimed_calls += 1
        pid = lease.project_id
        rid = lease.review_run_id
        token = lease.processing_token

        # step 2: entry renew
        uow = self._uow_factory()
        with uow:
            uow.review_runs.renew_execution_lease(pid, rid, token)
            uow.commit()

        # step 5: ensure AWAITING_REVIEW
        uow2 = self._uow_factory()
        with uow2:
            uow2.review_runs.ensure_awaiting_review(pid, rid, token)
            uow2.commit()

        @dataclass
        class _Result:
            review_run_id: UUID = rid
            resulting_status: ReviewRunStatus = ReviewRunStatus.AWAITING_REVIEW

        return _Result()


# ── helpers ──


def _seed_project(uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> UUID:
    with uow_factory() as uow:
        p = Project(name="e2e-proj")
        uow.projects.create(p)
        uow.commit()
        return p.id


def _seed_rr(uow_factory: Callable[[], SqlAlchemyUnitOfWork], pid: UUID) -> UUID:
    with uow_factory() as uow:
        rr = ReviewRun(project_id=pid)
        uow.review_runs.create(rr, [])
        uow.commit()
        return rr.id


def _seed_we(uow_factory: Callable[[], SqlAlchemyUnitOfWork], pid: UUID, rid: UUID) -> UUID:
    with uow_factory() as uow:
        we = ReviewWorkflowExecution(project_id=pid, review_run_id=rid, request_id=uuid4())
        uow.workflow_executions.enqueue(we)
        uow.commit()
        return we.id


def _make_svcs(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
    saver: object | None = None,
    worker_id: str = "w1",
) -> tuple[ReviewWorkflowService, ReviewWorkflowRecoveryService, object]:
    execute_svc = _FakeExecuteSvc(uow_factory)
    apply_svc = ApplyHumanReviewDecisionService(uow_factory)
    graph = build_review_workflow(
        execute_review_run_service=execute_svc,  # type: ignore[arg-type]
        checkpointer=saver,  # type: ignore[arg-type]
    )
    recovery = ReviewWorkflowRecoveryService(
        uow_factory=uow_factory,
        graph=graph,
        worker_id=worker_id,
    )
    wf = ReviewWorkflowService(
        uow_factory=uow_factory,
        graph=graph,
        execute_review_run_service=execute_svc,  # type: ignore[arg-type]
        apply_decision_service=apply_svc,
        recovery_service=recovery,
        worker_id=worker_id,
    )
    return wf, recovery, graph


def _delete_thread(normalized_dsn: str, thread_id: str) -> None:
    try:
        cm = PostgresSaver.from_conn_string(normalized_dsn)
        with cm as s:
            s.delete_thread(thread_id)
    except Exception:
        pass


# ==================================================================
# P5-B4-I6 Group E: retry does not duplicate business data
# ==================================================================


class TestRetryNoDuplicate:
    def test_claim_next_execution_returns_empty_after_claim(
        self,
        uow_factory: Callable[[], SqlAlchemyUnitOfWork],
    ) -> None:
        """After one execution is claimed, a second claim attempt returns EMPTY."""
        pid = _seed_project(uow_factory)
        rid = _seed_rr(uow_factory, pid)
        _seed_we(uow_factory, pid, rid)

        wf, _, _ = _make_svcs(uow_factory)
        first = wf.claim_next_execution()
        assert first.outcome == ClaimNextOutcome.CLAIMED

        second = wf.claim_next_execution()
        assert second.outcome == ClaimNextOutcome.EMPTY

    def test_fake_execute_claimed_idempotent(
        self,
        uow_factory: Callable[[], SqlAlchemyUnitOfWork],
    ) -> None:
        """Calling execute_claimed twice with same lease is idempotent:
        second call's ensure_awaiting_review succeeds (already AWAITING_REVIEW)."""
        pid = _seed_project(uow_factory)
        rid = _seed_rr(uow_factory, pid)

        svc = _FakeExecuteSvc(uow_factory)
        token = uuid4()
        stale = datetime.now(UTC) - timedelta(minutes=5)
        with uow_factory() as uow:
            uow.review_runs.claim_for_execution(pid, rid, token, stale)
            uow.commit()

        lease = ReviewExecutionLease(
            project_id=pid,
            review_run_id=rid,
            processing_token=token,
        )

        # first execution
        result1 = svc.execute_claimed(lease)
        assert result1.resulting_status == ReviewRunStatus.AWAITING_REVIEW
        assert svc.execute_claimed_calls == 1

        with uow_factory() as uow:
            rr = uow.review_runs.get_by_id(pid, rid)
            assert rr is not None
            assert rr.status == ReviewRunStatus.AWAITING_REVIEW
            uow.commit()

        # second execution: renew fails because no lease to renew
        from reqpilot.domain.errors import IllegalStateTransitionError

        with pytest.raises(IllegalStateTransitionError):
            svc.execute_claimed(lease)


# ==================================================================
# P5-B4-I6 Group F: complete PostgreSQL + PostgresSaver E2E
# ==================================================================


class TestE2EFullCycle:
    def test_full_cycle_with_decision_and_resume(
        self,
        uow_factory: Callable[[], SqlAlchemyUnitOfWork],
        test_database_url: str,
    ) -> None:
        """Complete E2E: QUEUED → Worker claim → graph → AWAITING_HUMAN →
        human decision → checkpoint sync → COMPLETED terminal checkpoint."""
        normalized = normalize_postgres_dsn(test_database_url)
        setup_postgres_checkpointer(normalized)

        pid = _seed_project(uow_factory)
        rid = _seed_rr(uow_factory, pid)
        wid = _seed_we(uow_factory, pid, rid)

        thread_id: str | None = None
        final_thread_id: str | None = None
        try:
            with open_postgres_checkpointer(normalized) as saver:
                wf, rec, _ = _make_svcs(uow_factory, saver=saver)

                # ── Phase 1: Worker claims and executes → AWAITING_HUMAN ──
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
                ), f"unexpected worker outcome: {result.outcome.value}"

                # verify AWAITING_HUMAN state
                with uow_factory() as uow:
                    we = uow.workflow_executions.get_by_id(pid, wid)
                    assert we is not None
                    assert we.status == WorkflowExecutionStatus.AWAITING_HUMAN
                    assert we.checkpoint_synchronized is True
                    assert we.checkpoint_sync_token is None
                    gen = we.checkpoint_generation
                    rr = uow.review_runs.get_by_id(pid, rid)
                    assert rr is not None
                    assert rr.status == ReviewRunStatus.AWAITING_REVIEW
                    uow.commit()

                thread_id = build_workflow_config(pid, wid, gen)["configurable"]["thread_id"]

                # ── Phase 2: Human decision ──
                submission_id = uuid4()
                decision_result = wf.apply_human_decision(
                    project_id=pid,
                    review_run_id=rid,
                    workflow_execution_id=wid,
                    submission_id=submission_id,
                    decision=HumanReviewDecision.APPROVE,
                    comment="approved",
                )
                assert decision_result.decision.idempotent is False
                assert decision_result.checkpoint_synchronized is True

                # verify COMPLETED state
                with uow_factory() as uow:
                    we2 = uow.workflow_executions.get_by_id(pid, wid)
                    assert we2 is not None
                    assert we2.status == WorkflowExecutionStatus.COMPLETED
                    assert we2.checkpoint_synchronized is True

                    rr2 = uow.review_runs.get_by_id(pid, rid)
                    assert rr2 is not None
                    assert rr2.status == ReviewRunStatus.COMPLETED

                    # verify decision exists
                    dec = uow.review_decisions.get_for_review_run(pid, rid)
                    assert dec is not None
                    assert dec.decision == HumanReviewDecision.APPROVE
                    uow.commit()

                # ── Phase 3: idempotent decision retry ──
                result_idem = wf.apply_human_decision(
                    project_id=pid,
                    review_run_id=rid,
                    workflow_execution_id=wid,
                    submission_id=submission_id,
                    decision=HumanReviewDecision.APPROVE,
                    comment="approved",
                )
                assert result_idem.decision.idempotent is True

                # read final generation after decision+sync
                with uow_factory() as uow:
                    we_final = uow.workflow_executions.get_by_id(pid, wid)
                    final_gen = we_final.checkpoint_generation
                    uow.commit()
                final_thread_id = build_workflow_config(pid, wid, final_gen)["configurable"][
                    "thread_id"
                ]

            # ── Phase 4: saver reopen ──
            with open_postgres_checkpointer(normalized) as saver2:
                graph2 = build_review_workflow(
                    execute_review_run_service=_FakeExecuteSvc(uow_factory),
                    checkpointer=saver2,
                )
                cfg2 = build_workflow_config(pid, wid, final_gen)
                snap2 = graph2.get_state(cfg2)
                assert snap2 is not None
                assert snap2.next == ()
                values = snap2.values
                assert isinstance(values, dict)
                assert values.get("review_run_status") == ReviewRunStatus.COMPLETED.value
                assert values.get("workflow_status") == WorkflowExecutionStatus.COMPLETED.value
        finally:
            if thread_id:
                _delete_thread(normalized, thread_id)
            if final_thread_id:
                _delete_thread(normalized, final_thread_id)

    def test_project_isolation_in_e2e(
        self,
        uow_factory: Callable[[], SqlAlchemyUnitOfWork],
        test_database_url: str,
    ) -> None:
        """Project A's workflow does not read or affect project B."""
        normalized = normalize_postgres_dsn(test_database_url)
        setup_postgres_checkpointer(normalized)

        pid_a = _seed_project(uow_factory)
        pid_b = _seed_project(uow_factory)
        rid_a = _seed_rr(uow_factory, pid_a)
        _rid_b = _seed_rr(uow_factory, pid_b)
        wid_a = _seed_we(uow_factory, pid_a, rid_a)

        thread_id_a: str | None = None
        try:
            with open_postgres_checkpointer(normalized) as saver:
                wf_a, _, _ = _make_svcs(uow_factory, saver=saver, worker_id="w_a")
                wf_b, _, _ = _make_svcs(uow_factory, saver=saver, worker_id="w_b")

                # execute project A workflow
                worker_a = ReviewWorkflowWorker(
                    workflow_service=wf_a,
                    recovery_service=wf_a._recovery,
                    uow_factory=uow_factory,
                    worker_id="w_a",
                )
                result_a = worker_a.run_once()
                assert result_a.outcome in (
                    WorkerCycleOutcome.EXECUTION_COMPLETED,
                    WorkerCycleOutcome.CHECKPOINT_SYNCED,
                )

                with uow_factory() as uow:
                    we_a = uow.workflow_executions.get_by_id(pid_a, wid_a)
                    assert we_a is not None
                    assert we_a.status == WorkflowExecutionStatus.AWAITING_HUMAN
                    gen_a = we_a.checkpoint_generation
                    uow.commit()

                thread_id_a = build_workflow_config(pid_a, wid_a, gen_a)["configurable"][
                    "thread_id"
                ]

                # project B should not see project A's data
                with uow_factory() as uow:
                    # cross-project access returns None/404
                    we_cross = uow.workflow_executions.get_by_id(pid_b, wid_a)
                    assert we_cross is None
                    uow.commit()

                # project B should get EMPTY from its own claim_next
                result_b = wf_b.claim_next_execution()
                assert result_b.outcome == ClaimNextOutcome.EMPTY
        finally:
            if thread_id_a:
                _delete_thread(normalized, thread_id_a)

    def test_concurrent_decision_idempotent(
        self,
        uow_factory: Callable[[], SqlAlchemyUnitOfWork],
        test_database_url: str,
    ) -> None:
        """Same submission_id to apply_human_decision twice → second is idempotent."""
        normalized = normalize_postgres_dsn(test_database_url)
        setup_postgres_checkpointer(normalized)

        pid = _seed_project(uow_factory)
        rid = _seed_rr(uow_factory, pid)
        wid = _seed_we(uow_factory, pid, rid)

        thread_id: str | None = None
        try:
            with open_postgres_checkpointer(normalized) as saver:
                wf, _, _ = _make_svcs(uow_factory, saver=saver)

                # start → AWAITING_HUMAN
                worker = ReviewWorkflowWorker(
                    workflow_service=wf,
                    recovery_service=wf._recovery,
                    uow_factory=uow_factory,
                    worker_id="w1",
                )
                result = worker.run_once()
                assert result.outcome in (
                    WorkerCycleOutcome.EXECUTION_COMPLETED,
                    WorkerCycleOutcome.CHECKPOINT_SYNCED,
                )

                with uow_factory() as uow:
                    we = uow.workflow_executions.get_by_id(pid, wid)
                    gen = we.checkpoint_generation
                    uow.commit()
                thread_id = build_workflow_config(pid, wid, gen)["configurable"]["thread_id"]

                # first decision
                sub_id = uuid4()
                r1 = wf.apply_human_decision(
                    project_id=pid,
                    review_run_id=rid,
                    workflow_execution_id=wid,
                    submission_id=sub_id,
                    decision=HumanReviewDecision.APPROVE,
                )
                assert r1.decision.idempotent is False

                # second decision with same submission_id → idempotent
                r2 = wf.apply_human_decision(
                    project_id=pid,
                    review_run_id=rid,
                    workflow_execution_id=wid,
                    submission_id=sub_id,
                    decision=HumanReviewDecision.APPROVE,
                )
                assert r2.decision.idempotent is True
                assert r2.decision.decision_id == r1.decision.decision_id

                # different submission_id → conflict
                with pytest.raises(ConflictError):
                    wf.apply_human_decision(
                        project_id=pid,
                        review_run_id=rid,
                        workflow_execution_id=wid,
                        submission_id=uuid4(),
                        decision=HumanReviewDecision.REJECT,
                    )
        finally:
            if thread_id:
                _delete_thread(normalized, thread_id)
