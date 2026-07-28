"""P5-B4-I3 PostgreSQL PostgresSaver 集成测试。

使用真实 PostgreSQL 和同步 PostgresSaver。
不修改 conftest.py；集成测试在此文件内定义所需 fixture。
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID, uuid4

import pytest
from langgraph.types import Command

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
from reqpilot.domain.enums import ReviewRunStatus
from reqpilot.domain.reviews.workflow_execution import WorkflowExecutionStatus
from reqpilot.infrastructure.config import get_settings

# ------------------------------------------------------------------ #
# Fixtures
# ------------------------------------------------------------------ #


@pytest.fixture(scope="module")
def _pg_dsn() -> str:
    """PostgreSQL DSN，复用 Settings。"""
    settings = get_settings()
    return settings.database_url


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
        """postgresql+psycopg:// → postgresql://"""
        result = normalize_postgres_dsn("postgresql+psycopg://user:pass@localhost:5432/db")
        assert result == "postgresql://user:pass@localhost:5432/db"

    def test_postgresql_passthrough(self) -> None:
        """postgresql:// 原样通过。"""
        result = normalize_postgres_dsn("postgresql://user:pass@localhost:5432/db")
        assert result == "postgresql://user:pass@localhost:5432/db"

    def test_postgres_passthrough(self) -> None:
        """postgres:// 原样通过。"""
        result = normalize_postgres_dsn("postgres://user:pass@localhost:5432/db")
        assert result == "postgres://user:pass@localhost:5432/db"

    def test_empty_rejected(self) -> None:
        """空字符串被拒绝。"""
        with pytest.raises(ValueError):
            normalize_postgres_dsn("")

    def test_blank_rejected(self) -> None:
        """空白串被拒绝。"""
        with pytest.raises(ValueError):
            normalize_postgres_dsn("   ")

    def test_unknown_dialect_rejected(self) -> None:
        """未知 dialect 被拒绝。"""
        with pytest.raises(ValueError):
            normalize_postgres_dsn("mysql://user:pass@localhost/db")
        with pytest.raises(ValueError):
            normalize_postgres_dsn("sqlite:///test.db")


# ------------------------------------------------------------------ #
# PostgresSaver setup
# ------------------------------------------------------------------ #


class TestPostgresCheckpointerSetup:
    def test_setup_idempotent(self, _pg_dsn: str) -> None:
        """重复 setup 幂等。"""
        normalized = normalize_postgres_dsn(_pg_dsn)
        setup_postgres_checkpointer(normalized)
        setup_postgres_checkpointer(normalized)


# ------------------------------------------------------------------ #
# Graph + real PostgresSaver
# ------------------------------------------------------------------ #


class TestGraphWithPostgresSaver:
    def test_setup_and_compile(self, _pg_dsn: str) -> None:
        """真实 PostgresSaver 编译 graph 成功。"""
        normalized = normalize_postgres_dsn(_pg_dsn)
        setup_postgres_checkpointer(normalized)

        svc = _FakeExecuteService()
        with open_postgres_checkpointer(normalized) as saver:
            graph = build_review_workflow(
                execute_review_run_service=svc,
                checkpointer=saver,
            )
            assert graph is not None

    def test_running_to_execute_to_interrupt_checkpoint(self, _pg_dsn: str) -> None:
        """RUNNING → execute → interrupt，checkpoint 持久化到 PostgreSQL。"""
        normalized = normalize_postgres_dsn(_pg_dsn)
        setup_postgres_checkpointer(normalized)

        pid = uuid4()
        rid = uuid4()
        wid = uuid4()
        token = uuid4()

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

            # execute 节点成功执行
            assert result is not None
            assert isinstance(result, dict)
            assert result.get("review_run_status") == ReviewRunStatus.AWAITING_REVIEW.value

            # checkpoint 已持久化
            state_snapshot = graph.get_state(cfg)
            assert state_snapshot is not None
            assert state_snapshot.values is not None
            # next node is human_review (waiting for interrupt)
            assert state_snapshot.next == ("human_review",)

    def test_reopen_saver_reads_interrupt_state(self, _pg_dsn: str) -> None:
        """关闭 saver 后重新打开，同一 config 能读取 interrupt state。"""
        normalized = normalize_postgres_dsn(_pg_dsn)
        setup_postgres_checkpointer(normalized)

        pid = uuid4()
        rid = uuid4()
        wid = uuid4()
        token = uuid4()

        svc = _FakeExecuteService()
        cfg = build_workflow_config(pid, wid, 0)
        ctx = WorkflowRuntimeContext(
            processing_token=token,
            project_id=pid,
            review_run_id=rid,
        )

        # First saver context: execute and reach interrupt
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

        # Second saver context: read the interrupt state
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

    def test_resume_to_terminal(self, _pg_dsn: str) -> None:
        """Command(resume=...) 完成 terminal checkpoint。"""
        normalized = normalize_postgres_dsn(_pg_dsn)
        setup_postgres_checkpointer(normalized)

        pid = uuid4()
        rid = uuid4()
        wid = uuid4()
        token = uuid4()
        did = uuid4()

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

            # 1) insert after-execute state
            after_execute = ReviewWorkflowState(
                workflow_execution_id=wid,
                project_id=pid,
                review_run_id=rid,
                review_run_status=ReviewRunStatus.AWAITING_REVIEW.value,
                workflow_status=WorkflowExecutionStatus.AWAITING_HUMAN.value,
            )
            graph.update_state(cfg, after_execute, as_node="execute_review_run")

            # 2) invoke to reach interrupt (human_review will call interrupt)
            graph.invoke(None, config=cfg, context=ctx)

            # 3) resume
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
                assert final_state.get("workflow_status") == WorkflowExecutionStatus.COMPLETED.value
                assert final_state.get("decision_id") == did
                assert final_state.get("safe_error_code") is None

        # terminal — thread can be cleanly deleted
        with open_postgres_checkpointer(normalized) as saver2:
            thread_id = build_checkpoint_thread_id(pid, wid, 0)
            saver2.delete_thread(thread_id)

    def test_no_token_in_checkpoint(self, _pg_dsn: str) -> None:
        """checkpoint 内容不含 processing token。"""
        normalized = normalize_postgres_dsn(_pg_dsn)
        setup_postgres_checkpointer(normalized)

        pid = uuid4()
        rid = uuid4()
        wid = uuid4()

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

    def test_project_id_isolation(self, _pg_dsn: str) -> None:
        """不同 project_id 的 checkpoint 隔离。"""
        normalized = normalize_postgres_dsn(_pg_dsn)
        setup_postgres_checkpointer(normalized)

        pid_a = uuid4()
        pid_b = uuid4()
        wid = uuid4()
        rid = uuid4()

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

    def test_execution_id_isolation(self, _pg_dsn: str) -> None:
        """不同 execution_id 的 checkpoint 隔离。"""
        normalized = normalize_postgres_dsn(_pg_dsn)
        setup_postgres_checkpointer(normalized)

        pid = uuid4()
        wid_a = uuid4()
        wid_b = uuid4()
        rid = uuid4()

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

    def test_generation_isolation(self, _pg_dsn: str) -> None:
        """不同 generation 的 checkpoint 隔离。"""
        normalized = normalize_postgres_dsn(_pg_dsn)
        setup_postgres_checkpointer(normalized)

        pid = uuid4()
        wid = uuid4()
        rid = uuid4()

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

    def test_checkpoint_ns_empty(self, _pg_dsn: str) -> None:
        """checkpoint_ns 在真实 PG 中保持空字符串。"""
        normalized = normalize_postgres_dsn(_pg_dsn)
        setup_postgres_checkpointer(normalized)

        pid = uuid4()
        wid = uuid4()
        cfg = build_workflow_config(pid, wid, 0)
        assert cfg["configurable"]["checkpoint_ns"] == ""

    def test_delete_thread(self, _pg_dsn: str) -> None:
        """delete_thread 后该 thread 无 checkpoint 残留。"""
        normalized = normalize_postgres_dsn(_pg_dsn)
        setup_postgres_checkpointer(normalized)

        pid = uuid4()
        rid = uuid4()
        wid = uuid4()

        svc = _FakeExecuteService()
        cfg = build_workflow_config(pid, wid, 0)
        thread_id = build_checkpoint_thread_id(pid, wid, 0)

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
