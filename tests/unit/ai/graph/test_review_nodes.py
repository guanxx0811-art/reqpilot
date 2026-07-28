"""P5-B4-I3 graph nodes 单元测试。

使用 fake ExecuteReviewRunService，不调用真实模型或数据库。
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID, uuid4

import pytest
from langgraph.runtime import Runtime

from reqpilot.ai.graph.review_context import WorkflowRuntimeContext
from reqpilot.ai.graph.review_nodes import (
    _make_execute_review_run_node,
    finalize_node,
    human_review_node,
)
from reqpilot.ai.graph.review_state import ReviewWorkflowState
from reqpilot.domain.enums import ReviewRunStatus
from reqpilot.domain.reviews.workflow_execution import WorkflowExecutionStatus

# ------------------------------------------------------------------ #
# Fake / Stub
# ------------------------------------------------------------------ #


@dataclass(frozen=True, slots=True)
class _FakeExecuteReviewRunResult:
    review_run_id: UUID
    resulting_status: ReviewRunStatus


class _FakeExecuteReviewRunService:
    """严格 stub——记录调用并返回可配置结果。"""

    def __init__(self, result_status: ReviewRunStatus | None = None) -> None:
        self._result_status = result_status or ReviewRunStatus.AWAITING_REVIEW
        self.calls: list[object] = []

    def execute_claimed(self, lease: object) -> _FakeExecuteReviewRunResult:
        self.calls.append(lease)
        return _FakeExecuteReviewRunResult(
            review_run_id=getattr(lease, "review_run_id", UUID(int=0)),
            resulting_status=self._result_status,
        )


class _RaisingExecuteReviewRunService:
    """总是抛出异常的 stub。"""

    def __init__(self, exc: Exception) -> None:
        self.exc = exc

    def execute_claimed(self, lease: object) -> None:
        raise self.exc


# ------------------------------------------------------------------ #
# Fixtures
# ------------------------------------------------------------------ #


def _make_state(**overrides: object) -> ReviewWorkflowState:
    return ReviewWorkflowState(
        workflow_execution_id=overrides.pop("workflow_execution_id", uuid4()),
        project_id=overrides.pop("project_id", uuid4()),
        review_run_id=overrides.pop("review_run_id", uuid4()),
        **overrides,  # type: ignore[typeddict-unknown-key]
    )


def _make_context(
    project_id: UUID | None = None,
    review_run_id: UUID | None = None,
) -> WorkflowRuntimeContext:
    return WorkflowRuntimeContext(
        processing_token=uuid4(),
        project_id=project_id or uuid4(),
        review_run_id=review_run_id or uuid4(),
    )


_RUNTIME_MARKER = "__runtime__"


def _runtime_with(ctx: WorkflowRuntimeContext) -> Runtime:
    """创建一个最小 Runtime mock，包含给定 context。"""
    from unittest.mock import MagicMock

    runtime = MagicMock()
    runtime.context = ctx
    return runtime


# ------------------------------------------------------------------ #
# execute_review_run_node
# ------------------------------------------------------------------ #


class TestExecuteReviewRunNode:
    def test_constructs_correct_lease(self) -> None:
        """execute node 使用正确的 project_id / review_run_id / processing_token
        构造 ReviewExecutionLease。"""
        ctx = _make_context()
        state = _make_state(
            project_id=ctx.project_id,
            review_run_id=ctx.review_run_id,
            review_run_status=ReviewRunStatus.RUNNING.value,
            workflow_status=WorkflowExecutionStatus.RUNNING.value,
        )
        svc = _FakeExecuteReviewRunService()
        runtime = _runtime_with(ctx)

        node = _make_execute_review_run_node(svc)
        node(state, runtime)

        assert len(svc.calls) == 1
        lease = svc.calls[0]
        # Lease 应该包含正确的三要素
        assert lease.project_id == ctx.project_id
        assert lease.review_run_id == ctx.review_run_id
        assert lease.processing_token == ctx.processing_token

    def test_project_mismatch_rejected(self) -> None:
        """state.project_id 与 context.project_id 不一致时拒绝。"""
        ctx = _make_context(project_id=uuid4())
        state = _make_state(project_id=uuid4())  # different UUID
        svc = _FakeExecuteReviewRunService()
        node = _make_execute_review_run_node(svc)
        runtime = _runtime_with(ctx)

        with pytest.raises(ValueError):
            node(state, runtime)
        assert len(svc.calls) == 0

    def test_review_run_mismatch_rejected(self) -> None:
        """state.review_run_id 与 context.review_run_id 不一致时拒绝。"""
        pid = uuid4()
        ctx = _make_context(project_id=pid, review_run_id=uuid4())
        state = _make_state(project_id=pid, review_run_id=uuid4())
        svc = _FakeExecuteReviewRunService()
        node = _make_execute_review_run_node(svc)
        runtime = _runtime_with(ctx)

        with pytest.raises(ValueError):
            node(state, runtime)
        assert len(svc.calls) == 0

    def test_success_returns_minimal_patch(self) -> None:
        """成功时只返回最小 state patch。"""
        pid = uuid4()
        rid = uuid4()
        ctx = _make_context(project_id=pid, review_run_id=rid)
        state = _make_state(
            project_id=pid,
            review_run_id=rid,
            review_run_status=ReviewRunStatus.RUNNING.value,
            workflow_status=WorkflowExecutionStatus.RUNNING.value,
        )
        svc = _FakeExecuteReviewRunService(ReviewRunStatus.AWAITING_REVIEW)
        runtime = _runtime_with(ctx)

        result = _make_execute_review_run_node(svc)(state, runtime)

        assert isinstance(result, dict)
        # 只返回允许的字段
        assert "processing_token" not in result
        assert "lease" not in result
        assert "extraction_result" not in result
        assert "evidence" not in result
        assert "prompt" not in result
        assert result.get("review_run_status") == ReviewRunStatus.AWAITING_REVIEW.value
        assert result.get("workflow_status") == WorkflowExecutionStatus.AWAITING_HUMAN.value
        assert result.get("safe_error_code") is None

    def test_service_exception_propagates(self) -> None:
        """service 异常原样传播，不做 catch。"""
        pid = uuid4()
        rid = uuid4()
        ctx = _make_context(project_id=pid, review_run_id=rid)
        state = _make_state(
            project_id=pid,
            review_run_id=rid,
            review_run_status=ReviewRunStatus.RUNNING.value,
            workflow_status=WorkflowExecutionStatus.RUNNING.value,
        )
        exc = RuntimeError("fake failure")
        svc = _RaisingExecuteReviewRunService(exc)
        runtime = _runtime_with(ctx)

        with pytest.raises(RuntimeError, match="fake failure"):
            _make_execute_review_run_node(svc)(state, runtime)

    def test_token_not_in_returned_patch(self) -> None:
        """token 不进入返回 patch。"""
        pid = uuid4()
        rid = uuid4()
        ctx = _make_context(project_id=pid, review_run_id=rid)
        state = _make_state(
            project_id=pid,
            review_run_id=rid,
            review_run_status=ReviewRunStatus.RUNNING.value,
            workflow_status=WorkflowExecutionStatus.RUNNING.value,
        )
        svc = _FakeExecuteReviewRunService()
        runtime = _runtime_with(ctx)

        result = _make_execute_review_run_node(svc)(state, runtime)

        for key in result:
            assert "token" not in key.lower()
        # repr 也不含 token
        rep = repr(result)
        assert str(ctx.processing_token) not in rep


# ------------------------------------------------------------------ #
# human_review_node
# ------------------------------------------------------------------ #


class TestHumanReviewNode:
    def test_interrupt_payload_only_four_allowed_keys(self) -> None:
        """interrupt payload 只有四个允许键。"""
        wid = uuid4()
        pid = uuid4()
        rid = uuid4()
        state = _make_state(
            workflow_execution_id=wid,
            project_id=pid,
            review_run_id=rid,
            review_run_status=ReviewRunStatus.AWAITING_REVIEW.value,
            workflow_status=WorkflowExecutionStatus.AWAITING_HUMAN.value,
        )

        # 我们无法直接拦截 interrupt() 返回值，但可以验证 payload 构造
        # 通过 monkeypatch interrupt 来捕获 payload
        captured: list[dict[str, object]] = []

        import reqpilot.ai.graph.review_nodes as nodes_module

        original = nodes_module._interrupt_impl
        try:
            nodes_module._interrupt_impl = lambda p: (
                captured.append(p)
                or {
                    "decision_id": str(uuid4()),
                    "resulting_status": ReviewRunStatus.COMPLETED.value,
                }
            )  # type: ignore[assignment]
            human_review_node(state)
        finally:
            nodes_module._interrupt_impl = original

        assert len(captured) == 1
        payload = captured[0]
        assert isinstance(payload, dict)
        assert set(payload.keys()) == {
            "workflow_execution_id",
            "project_id",
            "review_run_id",
            "status",
        }
        assert payload["workflow_execution_id"] == str(wid)
        assert payload["project_id"] == str(pid)
        assert payload["review_run_id"] == str(rid)
        assert payload["status"] == ReviewRunStatus.AWAITING_REVIEW.value

    def test_non_dict_resume_rejected(self) -> None:
        """非 dict resume 被拒绝。"""
        state = _make_state(
            review_run_status=ReviewRunStatus.AWAITING_REVIEW.value,
            workflow_status=WorkflowExecutionStatus.AWAITING_HUMAN.value,
        )

        import reqpilot.ai.graph.review_nodes as nodes_module

        original = nodes_module._interrupt_impl
        try:
            # 模拟 interrupt 返回非 dict
            nodes_module._interrupt_impl = lambda p: "not a dict"
            with pytest.raises(ValueError, match="dict"):
                human_review_node(state)
        finally:
            nodes_module._interrupt_impl = original

    def test_missing_decision_id_rejected(self) -> None:
        """缺少 decision_id 被拒绝。"""
        state = _make_state(
            review_run_status=ReviewRunStatus.AWAITING_REVIEW.value,
            workflow_status=WorkflowExecutionStatus.AWAITING_HUMAN.value,
        )

        import reqpilot.ai.graph.review_nodes as nodes_module

        original = nodes_module._interrupt_impl
        try:
            nodes_module._interrupt_impl = lambda p: {"resulting_status": "completed"}
            with pytest.raises(ValueError, match="decision_id"):
                human_review_node(state)
        finally:
            nodes_module._interrupt_impl = original

    def test_invalid_uuid_decision_id_rejected(self) -> None:
        """非法 UUID decision_id 被拒绝。"""
        state = _make_state(
            review_run_status=ReviewRunStatus.AWAITING_REVIEW.value,
            workflow_status=WorkflowExecutionStatus.AWAITING_HUMAN.value,
        )

        import reqpilot.ai.graph.review_nodes as nodes_module

        original = nodes_module._interrupt_impl
        try:
            nodes_module._interrupt_impl = lambda p: {
                "decision_id": "not-a-uuid",
                "resulting_status": "completed",
            }
            with pytest.raises(ValueError, match="UUID"):
                human_review_node(state)
        finally:
            nodes_module._interrupt_impl = original

    def test_resulting_status_not_completed_rejected(self) -> None:
        """resulting_status 非 'completed' 被拒绝。"""
        state = _make_state(
            review_run_status=ReviewRunStatus.AWAITING_REVIEW.value,
            workflow_status=WorkflowExecutionStatus.AWAITING_HUMAN.value,
        )

        import reqpilot.ai.graph.review_nodes as nodes_module

        original = nodes_module._interrupt_impl
        try:
            nodes_module._interrupt_impl = lambda p: {
                "decision_id": str(uuid4()),
                "resulting_status": "failed",
            }
            with pytest.raises(ValueError, match="completed"):
                human_review_node(state)
        finally:
            nodes_module._interrupt_impl = original

    def test_extra_field_rejected(self) -> None:
        """resume payload 含额外第三字段时明确拒绝。"""
        state = _make_state(
            review_run_status=ReviewRunStatus.AWAITING_REVIEW.value,
            workflow_status=WorkflowExecutionStatus.AWAITING_HUMAN.value,
        )

        import reqpilot.ai.graph.review_nodes as nodes_module

        original = nodes_module._interrupt_impl
        try:
            nodes_module._interrupt_impl = lambda p: {
                "decision_id": str(uuid4()),
                "resulting_status": ReviewRunStatus.COMPLETED.value,
                "extra_key": "unexpected",
            }
            with pytest.raises(ValueError, match="仅包含"):
                human_review_node(state)
        finally:
            nodes_module._interrupt_impl = original

    def test_valid_resume_returns_terminal_patch(self) -> None:
        """有效 resume 返回 terminal state patch。"""
        did = uuid4()
        state = _make_state(
            review_run_status=ReviewRunStatus.AWAITING_REVIEW.value,
            workflow_status=WorkflowExecutionStatus.AWAITING_HUMAN.value,
        )

        import reqpilot.ai.graph.review_nodes as nodes_module

        original = nodes_module._interrupt_impl
        try:
            nodes_module._interrupt_impl = lambda p: {
                "decision_id": str(did),
                "resulting_status": ReviewRunStatus.COMPLETED.value,
            }
            result = human_review_node(state)
        finally:
            nodes_module._interrupt_impl = original

        assert result["decision_id"] == did
        assert result["review_run_status"] == ReviewRunStatus.COMPLETED.value
        assert result["workflow_status"] == WorkflowExecutionStatus.COMPLETED.value
        assert result["safe_error_code"] is None


# ------------------------------------------------------------------ #
# finalize_node
# ------------------------------------------------------------------ #


class TestFinalizeNode:
    def test_returns_empty_patch(self) -> None:
        """finalize 返回空 patch。"""
        state = _make_state(
            review_run_status=ReviewRunStatus.COMPLETED.value,
            workflow_status=WorkflowExecutionStatus.COMPLETED.value,
        )
        result = finalize_node(state)
        assert result == {}
