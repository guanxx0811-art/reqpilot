"""P5-B4-I3 ReviewWorkflowState 与 WorkflowRuntimeContext 单元测试。"""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from reqpilot.ai.graph.review_context import WorkflowRuntimeContext
from reqpilot.ai.graph.review_state import ReviewWorkflowState


class TestReviewWorkflowStateFields:
    """ReviewWorkflowState 允许字段测试。"""

    def test_all_allowed_fields(self) -> None:
        """State 可包含全部允许字段。"""
        state = ReviewWorkflowState(
            workflow_execution_id=uuid4(),
            project_id=uuid4(),
            review_run_id=uuid4(),
        )
        assert isinstance(state["workflow_execution_id"], UUID)
        assert isinstance(state["project_id"], UUID)
        assert isinstance(state["review_run_id"], UUID)
        assert state.get("review_run_status") is None
        assert state.get("workflow_status") is None
        assert state.get("decision_id") is None
        assert state.get("safe_error_code") is None

    def test_all_fields_settable(self) -> None:
        """全部字段均可显式设置。"""
        wid = uuid4()
        pid = uuid4()
        rid = uuid4()
        did = uuid4()
        state = ReviewWorkflowState(
            workflow_execution_id=wid,
            project_id=pid,
            review_run_id=rid,
            review_run_status="awaiting_review",
            workflow_status="awaiting_human",
            decision_id=did,
            safe_error_code="test_error",
        )
        assert state["workflow_execution_id"] == wid
        assert state["project_id"] == pid
        assert state["review_run_id"] == rid
        assert state["review_run_status"] == "awaiting_review"
        assert state["workflow_status"] == "awaiting_human"
        assert state["decision_id"] == did
        assert state["safe_error_code"] == "test_error"

    def test_no_processing_token_field(self) -> None:
        """State 不包含 processing_token 字段声明。"""
        state = ReviewWorkflowState(
            workflow_execution_id=uuid4(),
            project_id=uuid4(),
            review_run_id=uuid4(),
        )
        assert "processing_token" not in state
        assert "processing_started_at" not in state
        assert "worker_id" not in state
        assert "sync_token" not in state
        assert "lease" not in state

    def test_no_token_in_annotations(self) -> None:
        """State 类型声明中不存在 token 相关字段。"""
        annotations = ReviewWorkflowState.__annotations__
        assert "processing_token" not in annotations
        assert "lease" not in annotations
        assert "review_execution_lease" not in annotations
        assert "evidence" not in annotations
        assert "prompt" not in annotations
        assert "model_output" not in annotations


class TestWorkflowRuntimeContext:
    """WorkflowRuntimeContext 测试。"""

    def test_valid_creation(self) -> None:
        """使用合法 UUID 创建成功。"""
        ctx = WorkflowRuntimeContext(
            processing_token=uuid4(),
            project_id=uuid4(),
            review_run_id=uuid4(),
        )
        assert isinstance(ctx.processing_token, UUID)
        assert isinstance(ctx.project_id, UUID)
        assert isinstance(ctx.review_run_id, UUID)

    def test_repr_does_not_leak_token(self) -> None:
        """repr 不泄漏 processing_token。"""
        token = UUID("12345678-1234-1234-1234-123456789abc")
        ctx = WorkflowRuntimeContext(
            processing_token=token,
            project_id=UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"),
            review_run_id=UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"),
        )
        rep = repr(ctx)
        assert str(token) not in rep
        assert "12345678" not in rep
        # project_id and review_run_id should be visible
        assert "aaaaaaaa" in rep
        assert "bbbbbbbb" in rep

    def test_frozen_dataclass(self) -> None:
        """WorkflowRuntimeContext 是 frozen dataclass，不可修改。"""
        ctx = WorkflowRuntimeContext(
            processing_token=uuid4(),
            project_id=uuid4(),
            review_run_id=uuid4(),
        )
        with pytest.raises(Exception):  # noqa: B017
            ctx.processing_token = uuid4()  # type: ignore[misc]

    def test_requires_processing_token(self) -> None:
        """processing_token 必填。"""
        with pytest.raises(TypeError):
            WorkflowRuntimeContext(project_id=uuid4(), review_run_id=uuid4())  # type: ignore[call-arg]

    def test_state_rejects_service_type(self) -> None:
        """State 不能用于存储 service / session / repository 对象。"""
        state = ReviewWorkflowState(
            workflow_execution_id=uuid4(),
            project_id=uuid4(),
            review_run_id=uuid4(),
        )
        # TypedDict 仅做类型提示，运行时仍可放入任意 key，
        # 但设计上不应存储 service 对象。本测试仅确认 TypedDict 行为。
        assert isinstance(state, dict)
