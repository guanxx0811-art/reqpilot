"""P5-B4-I3 graph nodes：execute_review_run、human_review、finalize。

使用 dependency injection 闭包传入 service，不使用模块级全局变量。
"""

from __future__ import annotations

from uuid import UUID

from langgraph.runtime import Runtime
from langgraph.types import interrupt

from reqpilot.ai.graph.review_context import WorkflowRuntimeContext
from reqpilot.ai.graph.review_state import ReviewWorkflowState
from reqpilot.application.review.execute_review_run_service import (
    ExecuteReviewRunResult,
    ExecuteReviewRunService,
    ReviewExecutionLease,
)
from reqpilot.domain.enums import ReviewRunStatus
from reqpilot.domain.reviews.workflow_execution import WorkflowExecutionStatus

# injectable 的 interrupt 实现（测试可替换）
_interrupt_impl = interrupt


# ------------------------------------------------------------------ #
# execute_review_run
# ------------------------------------------------------------------ #


def _make_execute_review_run_node(
    execute_review_run_service: ExecuteReviewRunService,
) -> object:
    """工厂函数，通过闭包注入 service。返回可注册到 StateGraph 的可调用对象。"""

    def _node(
        state: ReviewWorkflowState,
        runtime: Runtime[WorkflowRuntimeContext],
    ) -> dict[str, object]:
        """执行已封板的 P5-B3e 管线。"""

        ctx: WorkflowRuntimeContext = runtime.context

        # 校验 state / context 一致性
        _state_pid = state.get("project_id")
        if _state_pid != ctx.project_id:
            raise ValueError("state.project_id 与 context.project_id 不一致")

        _state_rid = state.get("review_run_id")
        if _state_rid != ctx.review_run_id:
            raise ValueError("state.review_run_id 与 context.review_run_id 不一致")

        # 构造 lease 并调用已有服务
        lease = ReviewExecutionLease(
            project_id=ctx.project_id,
            review_run_id=ctx.review_run_id,
            processing_token=ctx.processing_token,
        )

        result: ExecuteReviewRunResult = execute_review_run_service.execute_claimed(lease)

        # 防御性验证：result 的状态必须为 AWAITING_REVIEW
        if result.resulting_status is not ReviewRunStatus.AWAITING_REVIEW:
            raise RuntimeError(
                f"execute_claimed 期望 AWAITING_REVIEW，实际: {result.resulting_status.value}"
            )

        return {
            "review_run_status": ReviewRunStatus.AWAITING_REVIEW.value,
            "workflow_status": WorkflowExecutionStatus.AWAITING_HUMAN.value,
            "safe_error_code": None,
        }

    return _node


# ------------------------------------------------------------------ #
# human_review
# ------------------------------------------------------------------ #


def human_review_node(state: ReviewWorkflowState) -> dict[str, object]:
    """Human-in-the-loop interrupt 节点。

    暂停并等待人工 Decision。I4 将在此处桥接 ApplyHumanReviewDecisionService。
    I3 只验证 interrupt/resume contract。
    """

    payload: dict[str, str] = {
        "workflow_execution_id": str(state["workflow_execution_id"]),
        "project_id": str(state["project_id"]),
        "review_run_id": str(state["review_run_id"]),
        "status": ReviewRunStatus.AWAITING_REVIEW.value,
    }

    resumed = _interrupt_impl(payload)

    # 验证 resume payload
    if not isinstance(resumed, dict):
        raise ValueError("resume payload 必须为 dict")

    _ALLOWED_RESUME_KEYS = frozenset({"decision_id", "resulting_status"})
    if set(resumed.keys()) != _ALLOWED_RESUME_KEYS:
        raise ValueError("resume payload 必须仅包含 decision_id 和 resulting_status 两个字段")

    decision_id_str = resumed.get("decision_id")
    if decision_id_str is None:
        raise ValueError("resume payload 缺少 decision_id")
    if not isinstance(decision_id_str, str):
        raise ValueError("decision_id 必须为 str")

    try:
        decision_id = UUID(decision_id_str)
    except ValueError:
        raise ValueError(f"decision_id 不是合法 UUID: {decision_id_str!r}") from None

    resulting_status = resumed.get("resulting_status")
    if resulting_status != ReviewRunStatus.COMPLETED.value:
        raise ValueError(
            f"resulting_status 必须为 '{ReviewRunStatus.COMPLETED.value}'，"
            f"实际: {resulting_status!r}"
        )

    return {
        "decision_id": decision_id,
        "review_run_status": ReviewRunStatus.COMPLETED.value,
        "workflow_status": WorkflowExecutionStatus.COMPLETED.value,
        "safe_error_code": None,
    }


# ------------------------------------------------------------------ #
# finalize
# ------------------------------------------------------------------ #


def finalize_node(state: ReviewWorkflowState) -> dict[str, object]:
    """Graph 控制收敛节点——仅返回空 patch，不做数据库写操作。"""
    return {}
