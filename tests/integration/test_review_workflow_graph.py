"""P5-B4-I3 PostgreSQL PostgresSaver 集成测试。

使用真实 PostgreSQL（复用 conftest test_database_url）和同步 PostgresSaver。
每个写入 checkpoint 的测试在 finally 中通过独立连接清理 thread。
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID, uuid4

import pytest
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.types import Command

from reqpilot.ai.graph.checkpoint_sync_claim import (
    CheckpointRecoveryAction,
    CheckpointSyncClaim,
)
from reqpilot.ai.graph.checkpointer_adapter import (
    normalize_postgres_dsn,
    open_postgres_checkpointer,
    setup_postgres_checkpointer,
)
from reqpilot.ai.graph.review_context import WorkflowRuntimeContext
from reqpilot.ai.graph.review_state import ReviewWorkflowState
from reqpilot.ai.graph.review_workflow import (
    build_checkpoint_thread_id,
    build_review_workflow,
    build_workflow_config,
)
from reqpilot.application.review.review_workflow_recovery_service import (
    ReviewWorkflowRecoveryService,
)
from reqpilot.domain.enums import ReviewRunStatus
from reqpilot.domain.reviews.workflow_execution import WorkflowExecutionStatus

# ------------------------------------------------------------------ #
# Helpers
# ------------------------------------------------------------------ #


def _delete_thread_via_independent_connection(normalized_dsn: str, thread_id: str) -> None:
    """用独立 PostgresSaver 连接清理单个 thread checkpoint。

    在测试 finally 中调用，即使断言失败也会执行。
    """
    cm = PostgresSaver.from_conn_string(normalized_dsn)
    with cm as saver:
        saver.delete_thread(thread_id)


# ------------------------------------------------------------------ #
# Fake service
# ------------------------------------------------------------------ #


@dataclass(frozen=True, slots=True)
class _FakeExecuteReviewRunResult:
    review_run_id: UUID
    resulting_status: ReviewRunStatus


class _FakeExecuteService:
    def __init__(self) -> None:
        self.calls: list[object] = []

    def execute_claimed(self, lease: object) -> _FakeExecuteReviewRunResult:
        self.calls.append(lease)
        return _FakeExecuteReviewRunResult(
            review_run_id=getattr(lease, "review_run_id", UUID(int=0)),
            resulting_status=ReviewRunStatus.AWAITING_REVIEW,
        )


# ------------------------------------------------------------------ #
# DSN normalization
# ------------------------------------------------------------------ #


class TestNormalizePostgresDsn:
    def test_postgresql_psycopg_to_postgresql(self) -> None:
        result = normalize_postgres_dsn("postgresql+psycopg://user:pass@localhost:5432/db")
        assert result == "postgresql://user:pass@localhost:5432/db"

    def test_postgresql_passthrough(self) -> None:
        result = normalize_postgres_dsn("postgresql://user:pass@localhost:5432/db")
        assert result == "postgresql://user:pass@localhost:5432/db"

    def test_postgres_passthrough(self) -> None:
        result = normalize_postgres_dsn("postgres://user:pass@localhost:5432/db")
        assert result == "postgres://user:pass@localhost:5432/db"

    def test_empty_rejected(self) -> None:
        with pytest.raises(ValueError):
            normalize_postgres_dsn("")

    def test_blank_rejected(self) -> None:
        with pytest.raises(ValueError):
            normalize_postgres_dsn("   ")

    def test_unknown_dialect_rejected(self) -> None:
        with pytest.raises(ValueError):
            normalize_postgres_dsn("mysql://user:pass@localhost/db")
        with pytest.raises(ValueError):
            normalize_postgres_dsn("sqlite:///test.db")


# ------------------------------------------------------------------ #
# PostgresSaver setup
# ------------------------------------------------------------------ #


class TestPostgresCheckpointerSetup:
    def test_setup_idempotent(self, test_database_url: str) -> None:
        normalized = normalize_postgres_dsn(test_database_url)
        setup_postgres_checkpointer(normalized)
        setup_postgres_checkpointer(normalized)


# ------------------------------------------------------------------ #
# Graph + real PostgresSaver
# ------------------------------------------------------------------ #


class TestGraphWithPostgresSaver:
    def test_setup_and_compile(self, test_database_url: str) -> None:
        normalized = normalize_postgres_dsn(test_database_url)
        setup_postgres_checkpointer(normalized)

        svc = _FakeExecuteService()
        with open_postgres_checkpointer(normalized) as saver:
            graph = build_review_workflow(
                execute_review_run_service=svc,
                checkpointer=saver,
            )
            assert graph is not None

    def test_running_to_execute_to_interrupt_checkpoint(self, test_database_url: str) -> None:
        normalized = normalize_postgres_dsn(test_database_url)
        setup_postgres_checkpointer(normalized)

        pid = uuid4()
        rid = uuid4()
        wid = uuid4()
        token = uuid4()
        thread_id = build_checkpoint_thread_id(pid, wid, 0)

        try:
            svc = _FakeExecuteService()
            with open_postgres_checkpointer(normalized) as saver:
                graph = build_review_workflow(
                    execute_review_run_service=svc,
                    checkpointer=saver,
                )
                ctx = WorkflowRuntimeContext(
                    processing_token=token,
                    project_id=pid,
                    review_run_id=rid,
                )
                cfg = build_workflow_config(pid, wid, 0)

                initial = ReviewWorkflowState(
                    workflow_execution_id=wid,
                    project_id=pid,
                    review_run_id=rid,
                    review_run_status=ReviewRunStatus.RUNNING.value,
                    workflow_status=WorkflowExecutionStatus.RUNNING.value,
                )

                result = graph.invoke(initial, config=cfg, context=ctx)

                assert result is not None
                assert isinstance(result, dict)
                assert result.get("review_run_status") == ReviewRunStatus.AWAITING_REVIEW.value

                state_snapshot = graph.get_state(cfg)
                assert state_snapshot is not None
                assert state_snapshot.values is not None
                assert state_snapshot.next == ("human_review",)
        finally:
            _delete_thread_via_independent_connection(normalized, thread_id)

    def test_reopen_saver_reads_interrupt_state(self, test_database_url: str) -> None:
        normalized = normalize_postgres_dsn(test_database_url)
        setup_postgres_checkpointer(normalized)

        pid = uuid4()
        rid = uuid4()
        wid = uuid4()
        token = uuid4()
        thread_id = build_checkpoint_thread_id(pid, wid, 0)

        try:
            svc = _FakeExecuteService()
            cfg = build_workflow_config(pid, wid, 0)
            ctx = WorkflowRuntimeContext(
                processing_token=token,
                project_id=pid,
                review_run_id=rid,
            )

            with open_postgres_checkpointer(normalized) as saver:
                graph = build_review_workflow(
                    execute_review_run_service=svc,
                    checkpointer=saver,
                )
                initial = ReviewWorkflowState(
                    workflow_execution_id=wid,
                    project_id=pid,
                    review_run_id=rid,
                    review_run_status=ReviewRunStatus.RUNNING.value,
                    workflow_status=WorkflowExecutionStatus.RUNNING.value,
                )
                graph.invoke(initial, config=cfg, context=ctx)

            with open_postgres_checkpointer(normalized) as saver2:
                graph2 = build_review_workflow(
                    execute_review_run_service=svc,
                    checkpointer=saver2,
                )
                state_snapshot = graph2.get_state(cfg)
                assert state_snapshot is not None
                assert state_snapshot.values is not None
                assert (
                    state_snapshot.values.get("review_run_status")
                    == ReviewRunStatus.AWAITING_REVIEW.value
                )
        finally:
            _delete_thread_via_independent_connection(normalized, thread_id)

    def test_resume_to_terminal(self, test_database_url: str) -> None:
        normalized = normalize_postgres_dsn(test_database_url)
        setup_postgres_checkpointer(normalized)

        pid = uuid4()
        rid = uuid4()
        wid = uuid4()
        token = uuid4()
        did = uuid4()
        thread_id = build_checkpoint_thread_id(pid, wid, 0)

        try:
            svc = _FakeExecuteService()
            cfg = build_workflow_config(pid, wid, 0)
            ctx = WorkflowRuntimeContext(
                processing_token=token,
                project_id=pid,
                review_run_id=rid,
            )

            with open_postgres_checkpointer(normalized) as saver:
                graph = build_review_workflow(
                    execute_review_run_service=svc,
                    checkpointer=saver,
                )

                after_execute = ReviewWorkflowState(
                    workflow_execution_id=wid,
                    project_id=pid,
                    review_run_id=rid,
                    review_run_status=ReviewRunStatus.AWAITING_REVIEW.value,
                    workflow_status=WorkflowExecutionStatus.AWAITING_HUMAN.value,
                )
                graph.update_state(cfg, after_execute, as_node="execute_review_run")
                graph.invoke(None, config=cfg, context=ctx)

                final_state = graph.invoke(
                    Command(
                        resume={
                            "decision_id": str(did),
                            "resulting_status": ReviewRunStatus.COMPLETED.value,
                        }
                    ),
                    config=cfg,
                    context=ctx,
                )

                assert final_state is not None
                if isinstance(final_state, dict):
                    assert final_state.get("review_run_status") == ReviewRunStatus.COMPLETED.value
                    assert (
                        final_state.get("workflow_status")
                        == WorkflowExecutionStatus.COMPLETED.value
                    )
                    assert final_state.get("decision_id") == did
                    assert final_state.get("safe_error_code") is None
        finally:
            _delete_thread_via_independent_connection(normalized, thread_id)

    def test_no_token_in_checkpoint(self, test_database_url: str) -> None:
        normalized = normalize_postgres_dsn(test_database_url)
        setup_postgres_checkpointer(normalized)

        pid = uuid4()
        rid = uuid4()
        wid = uuid4()
        thread_id = build_checkpoint_thread_id(pid, wid, 0)

        try:
            svc = _FakeExecuteService()
            cfg = build_workflow_config(pid, wid, 0)

            with open_postgres_checkpointer(normalized) as saver:
                graph = build_review_workflow(
                    execute_review_run_service=svc,
                    checkpointer=saver,
                )
                after_execute = ReviewWorkflowState(
                    workflow_execution_id=wid,
                    project_id=pid,
                    review_run_id=rid,
                    review_run_status=ReviewRunStatus.AWAITING_REVIEW.value,
                    workflow_status=WorkflowExecutionStatus.AWAITING_HUMAN.value,
                )
                graph.update_state(cfg, after_execute, as_node="execute_review_run")

                state_snapshot = graph.get_state(cfg)
                assert state_snapshot is not None
                values = state_snapshot.values
                assert isinstance(values, dict)
                assert "processing_token" not in values
                assert "lease" not in values
        finally:
            _delete_thread_via_independent_connection(normalized, thread_id)

    def test_project_id_isolation(self, test_database_url: str) -> None:
        normalized = normalize_postgres_dsn(test_database_url)
        setup_postgres_checkpointer(normalized)

        pid_a = uuid4()
        pid_b = uuid4()
        wid = uuid4()
        rid = uuid4()
        tid_a = build_checkpoint_thread_id(pid_a, wid, 0)

        try:
            svc = _FakeExecuteService()
            with open_postgres_checkpointer(normalized) as saver:
                graph = build_review_workflow(
                    execute_review_run_service=svc,
                    checkpointer=saver,
                )

                cfg_a = build_workflow_config(pid_a, wid, 0)
                cfg_b = build_workflow_config(pid_b, wid, 0)

                graph.update_state(
                    cfg_a,
                    ReviewWorkflowState(
                        workflow_execution_id=wid,
                        project_id=pid_a,
                        review_run_id=rid,
                        review_run_status=ReviewRunStatus.AWAITING_REVIEW.value,
                    ),
                    as_node="execute_review_run",
                )

                state_b = graph.get_state(cfg_b)
                assert state_b is None or (
                    state_b.values is not None
                    and state_b.values.get("review_run_status") != "awaiting_review"
                )
        finally:
            _delete_thread_via_independent_connection(normalized, tid_a)

    def test_execution_id_isolation(self, test_database_url: str) -> None:
        normalized = normalize_postgres_dsn(test_database_url)
        setup_postgres_checkpointer(normalized)

        pid = uuid4()
        wid_a = uuid4()
        wid_b = uuid4()
        rid = uuid4()
        tid_a = build_checkpoint_thread_id(pid, wid_a, 0)

        try:
            svc = _FakeExecuteService()
            with open_postgres_checkpointer(normalized) as saver:
                graph = build_review_workflow(
                    execute_review_run_service=svc,
                    checkpointer=saver,
                )

                cfg_a = build_workflow_config(pid, wid_a, 0)
                cfg_b = build_workflow_config(pid, wid_b, 0)

                graph.update_state(
                    cfg_a,
                    ReviewWorkflowState(
                        workflow_execution_id=wid_a,
                        project_id=pid,
                        review_run_id=rid,
                        review_run_status=ReviewRunStatus.AWAITING_REVIEW.value,
                    ),
                    as_node="execute_review_run",
                )

                state_b = graph.get_state(cfg_b)
                assert state_b is None or (
                    state_b.values is not None
                    and state_b.values.get("review_run_status") != "awaiting_review"
                )
        finally:
            _delete_thread_via_independent_connection(normalized, tid_a)

    def test_generation_isolation(self, test_database_url: str) -> None:
        normalized = normalize_postgres_dsn(test_database_url)
        setup_postgres_checkpointer(normalized)

        pid = uuid4()
        wid = uuid4()
        rid = uuid4()
        tid_0 = build_checkpoint_thread_id(pid, wid, 0)

        try:
            svc = _FakeExecuteService()
            with open_postgres_checkpointer(normalized) as saver:
                graph = build_review_workflow(
                    execute_review_run_service=svc,
                    checkpointer=saver,
                )

                cfg0 = build_workflow_config(pid, wid, 0)
                cfg1 = build_workflow_config(pid, wid, 1)

                graph.update_state(
                    cfg0,
                    ReviewWorkflowState(
                        workflow_execution_id=wid,
                        project_id=pid,
                        review_run_id=rid,
                        review_run_status=ReviewRunStatus.AWAITING_REVIEW.value,
                    ),
                    as_node="execute_review_run",
                )

                state1 = graph.get_state(cfg1)
                assert state1 is None or (
                    state1.values is not None
                    and state1.values.get("review_run_status") != "awaiting_review"
                )
        finally:
            _delete_thread_via_independent_connection(normalized, tid_0)

    def test_checkpoint_ns_empty(self, test_database_url: str) -> None:
        normalized = normalize_postgres_dsn(test_database_url)
        setup_postgres_checkpointer(normalized)

        pid = uuid4()
        wid = uuid4()
        cfg = build_workflow_config(pid, wid, 0)
        assert cfg["configurable"]["checkpoint_ns"] == ""

    def test_delete_thread(self, test_database_url: str) -> None:
        """delete_thread 后该 thread 无 checkpoint 残留（自带清理，不额外 track）。"""
        normalized = normalize_postgres_dsn(test_database_url)
        setup_postgres_checkpointer(normalized)

        pid = uuid4()
        rid = uuid4()
        wid = uuid4()
        thread_id = build_checkpoint_thread_id(pid, wid, 0)

        svc = _FakeExecuteService()
        cfg = build_workflow_config(pid, wid, 0)

        with open_postgres_checkpointer(normalized) as saver:
            graph = build_review_workflow(
                execute_review_run_service=svc,
                checkpointer=saver,
            )
            graph.update_state(
                cfg,
                ReviewWorkflowState(
                    workflow_execution_id=wid,
                    project_id=pid,
                    review_run_id=rid,
                    review_run_status=ReviewRunStatus.AWAITING_REVIEW.value,
                ),
                as_node="execute_review_run",
            )

            saver.delete_thread(thread_id)

        with open_postgres_checkpointer(normalized) as saver2:
            graph2 = build_review_workflow(
                execute_review_run_service=svc,
                checkpointer=saver2,
            )
            state_after_delete = graph2.get_state(cfg)
            assert state_after_delete is None or not state_after_delete.values


# ==================================================================
# P5-B4-I6 Group D: checkpoint recovery matrix with real PostgresSaver
# ==================================================================


class _FakeUowFactory:
    """Minimal uow_factory stub for recovery service phase-2-only tests."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def __call__(self) -> object:
        return self

    def __enter__(self) -> _FakeUowFactory:
        return self

    def __exit__(self, *args: object) -> None:
        pass

    def commit(self) -> None:
        pass


def _make_rr_svc_for_checkpoint_test(
    graph: object,
    worker_id: str = "w1",
) -> ReviewWorkflowRecoveryService:
    return ReviewWorkflowRecoveryService(
        uow_factory=_FakeUowFactory(),  # type: ignore[arg-type]
        graph=graph,  # type: ignore[arg-type]
        worker_id=worker_id,
    )


class TestRecoveryRebuildAndInterrupt:
    """D1: AWAITING_HUMAN, checkpoint missing or incompatible → REBUILD_AND_INTERRUPT."""

    def test_rebuild_interrupt_with_postgres_saver(self, test_database_url: str) -> None:
        normalized = normalize_postgres_dsn(test_database_url)
        setup_postgres_checkpointer(normalized)

        pid = uuid4()
        rid = uuid4()
        wid = uuid4()
        gen = 0
        thread_id = build_checkpoint_thread_id(pid, wid, gen)

        try:
            svc = _FakeExecuteService()
            with open_postgres_checkpointer(normalized) as saver:
                graph = build_review_workflow(
                    execute_review_run_service=svc,
                    checkpointer=saver,
                )
                rr_svc = _make_rr_svc_for_checkpoint_test(graph)

                claim = CheckpointSyncClaim(
                    workflow_execution_id=wid,
                    project_id=pid,
                    review_run_id=rid,
                    checkpoint_generation=gen,
                    sync_token=uuid4(),
                    sync_worker_id="w1",
                    expected_execution_status=WorkflowExecutionStatus.AWAITING_HUMAN,
                    action=CheckpointRecoveryAction.REBUILD_AND_INTERRUPT,
                )

                rr_svc._phase2_rebuild_and_interrupt(claim)

                # verify interrupt state
                cfg = build_workflow_config(pid, wid, gen)
                snap = graph.get_state(cfg)
                assert snap is not None
                assert snap.next == ("human_review",)
                values = snap.values
                assert isinstance(values, dict)
                assert values.get("review_run_status") == ReviewRunStatus.AWAITING_REVIEW.value
                assert values.get("workflow_status") == WorkflowExecutionStatus.AWAITING_HUMAN.value
                assert values.get("project_id") == pid
                assert values.get("review_run_id") == rid
                assert values.get("workflow_execution_id") == wid

            # saver reopen: checkpoint persists
            with open_postgres_checkpointer(normalized) as saver2:
                graph2 = build_review_workflow(
                    execute_review_run_service=svc,
                    checkpointer=saver2,
                )
                cfg2 = build_workflow_config(pid, wid, gen)
                snap2 = graph2.get_state(cfg2)
                assert snap2 is not None
                assert snap2.next == ("human_review",)
        finally:
            _delete_thread_via_independent_connection(normalized, thread_id)

    def test_rebuild_interrupt_idempotent(self, test_database_url: str) -> None:
        normalized = normalize_postgres_dsn(test_database_url)
        setup_postgres_checkpointer(normalized)

        pid = uuid4()
        rid = uuid4()
        wid = uuid4()
        gen = 0
        thread_id = build_checkpoint_thread_id(pid, wid, gen)

        try:
            svc = _FakeExecuteService()
            with open_postgres_checkpointer(normalized) as saver:
                graph = build_review_workflow(
                    execute_review_run_service=svc,
                    checkpointer=saver,
                )
                rr_svc = _make_rr_svc_for_checkpoint_test(graph)

                claim = CheckpointSyncClaim(
                    workflow_execution_id=wid,
                    project_id=pid,
                    review_run_id=rid,
                    checkpoint_generation=gen,
                    sync_token=uuid4(),
                    sync_worker_id="w1",
                    expected_execution_status=WorkflowExecutionStatus.AWAITING_HUMAN,
                    action=CheckpointRecoveryAction.REBUILD_AND_INTERRUPT,
                )

                rr_svc._phase2_rebuild_and_interrupt(claim)
                # idempotent second call
                rr_svc._phase2_rebuild_and_interrupt(claim)

                cfg = build_workflow_config(pid, wid, gen)
                snap = graph.get_state(cfg)
                assert snap is not None
                assert snap.next == ("human_review",)
        finally:
            _delete_thread_via_independent_connection(normalized, thread_id)


class TestRecoveryEnsureTerminal:
    """D2: COMPLETED, with real ReviewDecision → ENSURE_TERMINAL."""

    def test_ensure_terminal_with_postgres_saver(self, test_database_url: str) -> None:
        normalized = normalize_postgres_dsn(test_database_url)
        setup_postgres_checkpointer(normalized)

        pid = uuid4()
        rid = uuid4()
        wid = uuid4()
        did = uuid4()
        gen = 0
        thread_id = build_checkpoint_thread_id(pid, wid, gen)

        try:
            svc = _FakeExecuteService()
            with open_postgres_checkpointer(normalized) as saver:
                graph = build_review_workflow(
                    execute_review_run_service=svc,
                    checkpointer=saver,
                )
                rr_svc = _make_rr_svc_for_checkpoint_test(graph)

                claim = CheckpointSyncClaim(
                    workflow_execution_id=wid,
                    project_id=pid,
                    review_run_id=rid,
                    checkpoint_generation=gen,
                    sync_token=uuid4(),
                    sync_worker_id="w1",
                    expected_execution_status=WorkflowExecutionStatus.COMPLETED,
                    action=CheckpointRecoveryAction.ENSURE_TERMINAL,
                    decision_id=did,
                    review_run_status=ReviewRunStatus.COMPLETED,
                    workflow_status=WorkflowExecutionStatus.COMPLETED.value,
                )

                rr_svc._phase2_ensure_terminal(claim)

                cfg = build_workflow_config(pid, wid, gen)
                snap = graph.get_state(cfg)
                assert snap is not None
                assert snap.next == ()
                values = snap.values
                assert isinstance(values, dict)
                assert values.get("decision_id") == did
                assert values.get("review_run_status") == ReviewRunStatus.COMPLETED.value
                assert values.get("workflow_status") == WorkflowExecutionStatus.COMPLETED.value

            # saver reopen: terminal state persists
            with open_postgres_checkpointer(normalized) as saver2:
                graph2 = build_review_workflow(
                    execute_review_run_service=svc,
                    checkpointer=saver2,
                )
                cfg2 = build_workflow_config(pid, wid, gen)
                snap2 = graph2.get_state(cfg2)
                assert snap2 is not None
                assert snap2.next == ()
        finally:
            _delete_thread_via_independent_connection(normalized, thread_id)

    def test_ensure_terminal_idempotent(self, test_database_url: str) -> None:
        normalized = normalize_postgres_dsn(test_database_url)
        setup_postgres_checkpointer(normalized)

        pid = uuid4()
        rid = uuid4()
        wid = uuid4()
        did = uuid4()
        gen = 0
        thread_id = build_checkpoint_thread_id(pid, wid, gen)

        try:
            svc = _FakeExecuteService()
            with open_postgres_checkpointer(normalized) as saver:
                graph = build_review_workflow(
                    execute_review_run_service=svc,
                    checkpointer=saver,
                )
                rr_svc = _make_rr_svc_for_checkpoint_test(graph)

                claim = CheckpointSyncClaim(
                    workflow_execution_id=wid,
                    project_id=pid,
                    review_run_id=rid,
                    checkpoint_generation=gen,
                    sync_token=uuid4(),
                    sync_worker_id="w1",
                    expected_execution_status=WorkflowExecutionStatus.COMPLETED,
                    action=CheckpointRecoveryAction.ENSURE_TERMINAL,
                    decision_id=did,
                    review_run_status=ReviewRunStatus.COMPLETED,
                    workflow_status=WorkflowExecutionStatus.COMPLETED.value,
                )

                rr_svc._phase2_ensure_terminal(claim)
                # idempotent second call
                rr_svc._phase2_ensure_terminal(claim)

                cfg = build_workflow_config(pid, wid, gen)
                snap = graph.get_state(cfg)
                assert snap is not None
                assert snap.next == ()
        finally:
            _delete_thread_via_independent_connection(normalized, thread_id)


class TestRecoveryRebuildTerminal:
    """D3: COMPLETED, no ReviewDecision → REBUILD_TERMINAL."""

    def test_rebuild_terminal_with_postgres_saver(self, test_database_url: str) -> None:
        normalized = normalize_postgres_dsn(test_database_url)
        setup_postgres_checkpointer(normalized)

        pid = uuid4()
        rid = uuid4()
        wid = uuid4()
        gen = 0
        thread_id = build_checkpoint_thread_id(pid, wid, gen)

        try:
            svc = _FakeExecuteService()
            with open_postgres_checkpointer(normalized) as saver:
                graph = build_review_workflow(
                    execute_review_run_service=svc,
                    checkpointer=saver,
                )
                rr_svc = _make_rr_svc_for_checkpoint_test(graph)

                claim = CheckpointSyncClaim(
                    workflow_execution_id=wid,
                    project_id=pid,
                    review_run_id=rid,
                    checkpoint_generation=gen,
                    sync_token=uuid4(),
                    sync_worker_id="w1",
                    expected_execution_status=WorkflowExecutionStatus.COMPLETED,
                    action=CheckpointRecoveryAction.REBUILD_TERMINAL,
                )

                rr_svc._phase2_rebuild_terminal(claim)

                cfg = build_workflow_config(pid, wid, gen)
                snap = graph.get_state(cfg)
                assert snap is not None
                assert snap.next == ()
                values = snap.values
                assert isinstance(values, dict)
                assert values.get("decision_id") is None
                assert values.get("review_run_status") == ReviewRunStatus.COMPLETED.value
                assert values.get("workflow_status") == WorkflowExecutionStatus.COMPLETED.value
        finally:
            _delete_thread_via_independent_connection(normalized, thread_id)
