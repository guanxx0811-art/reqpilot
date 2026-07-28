"""P5-B4-I3 review workflow graph 单元测试（InMemorySaver）。"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID, uuid4

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from reqpilot.ai.graph.review_context import WorkflowRuntimeContext
from reqpilot.ai.graph.review_state import ReviewWorkflowState
from reqpilot.ai.graph.review_workflow import (
    build_checkpoint_thread_id,
    build_review_workflow,
    build_workflow_config,
)
from reqpilot.domain.enums import ReviewRunStatus
from reqpilot.domain.reviews.workflow_execution import WorkflowExecutionStatus

# ------------------------------------------------------------------ #
# Thread ID / Config
# ------------------------------------------------------------------ #


class TestBuildCheckpointThreadId:
    def test_format(self) -> None:
        """thread_id 格式正确。"""
        pid = UUID("a" * 32)
        wid = UUID("b" * 32)
        tid = build_checkpoint_thread_id(pid, wid, 0)
        assert tid == f"review:{pid}:{wid}:0"

    def test_negative_generation_rejected(self) -> None:
        """负 generation 被拒绝。"""
        with pytest.raises(ValueError, match="non-negative"):
            build_checkpoint_thread_id(uuid4(), uuid4(), -1)

    def test_generation_change_changes_thread_id(self) -> None:
        """generation 改变导致 thread_id 改变。"""
        pid = uuid4()
        wid = uuid4()
        t1 = build_checkpoint_thread_id(pid, wid, 0)
        t2 = build_checkpoint_thread_id(pid, wid, 1)
        assert t1 != t2

    def test_project_id_change_changes_thread_id(self) -> None:
        """project_id 改变导致 thread_id 改变。"""
        wid = uuid4()
        t1 = build_checkpoint_thread_id(uuid4(), wid, 0)
        t2 = build_checkpoint_thread_id(uuid4(), wid, 0)
        assert t1 != t2

    def test_execution_id_change_changes_thread_id(self) -> None:
        """workflow_execution_id 改变导致 thread_id 改变。"""
        pid = uuid4()
        t1 = build_checkpoint_thread_id(pid, uuid4(), 0)
        t2 = build_checkpoint_thread_id(pid, uuid4(), 0)
        assert t1 != t2


class TestBuildWorkflowConfig:
    def test_checkpoint_ns_empty(self) -> None:
        """checkpoint_ns 必为空字符串。"""
        cfg = build_workflow_config(uuid4(), uuid4(), 0)
        assert cfg["configurable"]["checkpoint_ns"] == ""

    def test_thread_id_uses_factory(self) -> None:
        """config 中 thread_id 由 factory 创建。"""
        pid = uuid4()
        wid = uuid4()
        cfg = build_workflow_config(pid, wid, 3)
        expected = build_checkpoint_thread_id(pid, wid, 3)
        assert cfg["configurable"]["thread_id"] == expected


# ------------------------------------------------------------------ #
# Fake service for graph tests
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
# Graph tests
# ------------------------------------------------------------------ #


class TestGraphCompilation:
    def test_compiles_with_memory_saver(self) -> None:
        """graph 使用 InMemorySaver 编译成功。"""
        svc = _FakeExecuteService()
        graph = build_review_workflow(
            execute_review_run_service=svc,
            checkpointer=InMemorySaver(),
        )
        assert graph is not None


class TestGraphRouting:
    def test_running_routes_to_execute_then_interrupts(self) -> None:
        """RUNNING → execute_review_run → human_review（interrupt）。

        invoke 不抛异常——LangGraph 在 interrupt 后返回当前 state 并保存 checkpoint。
        """
        pid = uuid4()
        rid = uuid4()
        wid = uuid4()
        token = uuid4()

        svc = _FakeExecuteService()
        graph = build_review_workflow(
            execute_review_run_service=svc,
            checkpointer=InMemorySaver(),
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

        # invoke — execute 节点成功，human_review 调用 interrupt 并返回
        result = graph.invoke(initial, config=cfg, context=ctx)

        assert result is not None
        if isinstance(result, dict):
            # 在 interrupt 点返回的 state
            assert result.get("review_run_status") == ReviewRunStatus.AWAITING_REVIEW.value
            # execute service 被调用
            assert len(svc.calls) == 1

        # get_state 应显示下一个节点是 human_review
        state_snapshot = graph.get_state(cfg)
        assert state_snapshot is not None
        assert state_snapshot.next == ("human_review",)

    def test_awaiting_review_goes_directly_to_interrupt(self) -> None:
        """AWAITING_REVIEW → 直接进 human_review，不调用 execute service。"""
        pid = uuid4()
        rid = uuid4()
        wid = uuid4()
        token = uuid4()

        svc = _FakeExecuteService()
        graph = build_review_workflow(
            execute_review_run_service=svc,
            checkpointer=InMemorySaver(),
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
            review_run_status=ReviewRunStatus.AWAITING_REVIEW.value,
            workflow_status=WorkflowExecutionStatus.AWAITING_HUMAN.value,
        )

        result = graph.invoke(initial, config=cfg, context=ctx)

        # execute service 不应被调用
        assert len(svc.calls) == 0
        # interrupt 返回的 state 保持 AWAITING_REVIEW
        assert result is not None
        if isinstance(result, dict):
            assert result.get("review_run_status") == ReviewRunStatus.AWAITING_REVIEW.value

    def test_completed_goes_directly_to_end(self) -> None:
        """COMPLETED state → END（不调用任何节点）。"""
        pid = uuid4()
        rid = uuid4()
        wid = uuid4()
        token = uuid4()

        svc = _FakeExecuteService()
        graph = build_review_workflow(
            execute_review_run_service=svc,
            checkpointer=InMemorySaver(),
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
            review_run_status=ReviewRunStatus.COMPLETED.value,
            workflow_status=WorkflowExecutionStatus.COMPLETED.value,
        )

        result = graph.invoke(initial, config=cfg, context=ctx)
        assert len(svc.calls) == 0
        # 已经完成，state 不变
        assert result is not None

    def test_failed_goes_directly_to_end(self) -> None:
        """FAILED state → END。"""
        pid = uuid4()
        rid = uuid4()
        wid = uuid4()
        token = uuid4()

        svc = _FakeExecuteService()
        graph = build_review_workflow(
            execute_review_run_service=svc,
            checkpointer=InMemorySaver(),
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
            review_run_status=ReviewRunStatus.FAILED.value,
            safe_error_code="some_error",
        )

        result = graph.invoke(initial, config=cfg, context=ctx)
        assert len(svc.calls) == 0
        assert result is not None


class TestResumeFlow:
    def test_resume_terminates(self) -> None:
        """完整 resume 链路：update_state → invoke → Command(resume=...) → terminal。"""
        pid = uuid4()
        rid = uuid4()
        wid = uuid4()
        token = uuid4()

        svc = _FakeExecuteService()
        saver = InMemorySaver()
        graph = build_review_workflow(
            execute_review_run_service=svc,
            checkpointer=saver,
        )

        cfg = build_workflow_config(pid, wid, 0)
        ctx = WorkflowRuntimeContext(
            processing_token=token,
            project_id=pid,
            review_run_id=rid,
        )

        # 1) insert a state as if execute_review_run already completed
        after_execute = ReviewWorkflowState(
            workflow_execution_id=wid,
            project_id=pid,
            review_run_id=rid,
            review_run_status=ReviewRunStatus.AWAITING_REVIEW.value,
            workflow_status=WorkflowExecutionStatus.AWAITING_HUMAN.value,
        )
        graph.update_state(cfg, after_execute, as_node="execute_review_run")

        # 2) invoke — goes to human_review → interrupt → returns state
        state1 = graph.invoke(None, config=cfg, context=ctx)
        assert state1 is not None
        if isinstance(state1, dict):
            assert state1.get("review_run_status") == ReviewRunStatus.AWAITING_REVIEW.value

        # Checkpoint saved, next node is human_review
        snap = graph.get_state(cfg)
        assert snap is not None
        assert snap.next == ("human_review",)

        # 3) resume with Command
        did = uuid4()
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

        # terminal — no next node
        final_snap = graph.get_state(cfg)
        assert final_snap is not None
        assert final_snap.next == ()

    def test_interrupt_payload_no_sensitive_fields(self) -> None:
        """interrupt payload 不含敏感字段。"""
        pid = uuid4()
        rid = uuid4()
        wid = uuid4()
        token = uuid4()

        svc = _FakeExecuteService()
        saver = InMemorySaver()
        graph = build_review_workflow(
            execute_review_run_service=svc,
            checkpointer=saver,
        )

        cfg = build_workflow_config(pid, wid, 0)
        ctx = WorkflowRuntimeContext(
            processing_token=token,
            project_id=pid,
            review_run_id=rid,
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

        snap = graph.get_state(cfg)
        assert snap is not None
        values = snap.values
        assert isinstance(values, dict)
        assert "processing_token" not in values
        assert "lease" not in values
        assert "comment" not in values
        assert "actor_id" not in values
        assert "submission_id" not in values
        assert "token" not in str(values)


class TestOldGenerationIsolation:
    def test_new_generation_does_not_read_old_checkpoint(self) -> None:
        """使用新 generation config 时不读取旧 generation checkpoint。"""
        pid = uuid4()
        rid = uuid4()
        wid = uuid4()

        svc = _FakeExecuteService()
        saver = InMemorySaver()
        graph = build_review_workflow(
            execute_review_run_service=svc,
            checkpointer=saver,
        )

        cfg0 = build_workflow_config(pid, wid, 0)
        state0 = ReviewWorkflowState(
            workflow_execution_id=wid,
            project_id=pid,
            review_run_id=rid,
            review_run_status=ReviewRunStatus.AWAITING_REVIEW.value,
            workflow_status=WorkflowExecutionStatus.AWAITING_HUMAN.value,
        )
        graph.update_state(cfg0, state0, as_node="execute_review_run")

        cfg1 = build_workflow_config(pid, wid, 1)
        gen1_state = graph.get_state(cfg1)
        if gen1_state is not None and gen1_state.values:
            assert gen1_state.values.get("review_run_status") != "awaiting_review"

    def test_invalid_resume_fails(self) -> None:
        """invalid resume payload 明确失败。"""
        pid = uuid4()
        rid = uuid4()
        wid = uuid4()
        token = uuid4()

        svc = _FakeExecuteService()
        saver = InMemorySaver()
        graph = build_review_workflow(
            execute_review_run_service=svc,
            checkpointer=saver,
        )

        cfg = build_workflow_config(pid, wid, 0)
        ctx = WorkflowRuntimeContext(
            processing_token=token,
            project_id=pid,
            review_run_id=rid,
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

        # resume with invalid payload — missing decision_id
        with pytest.raises(ValueError):
            graph.invoke(
                Command(resume={"resulting_status": "completed"}),
                config=cfg,
                context=ctx,
            )
