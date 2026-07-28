"""P5-B4-I3 review workflow graph builder。

三个业务节点 + 确定性路由 + interrupt/resume。
"""

from __future__ import annotations

from uuid import UUID

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import RunnableConfig  # type: ignore[attr-defined]

from reqpilot.ai.graph.review_context import WorkflowRuntimeContext
from reqpilot.ai.graph.review_nodes import (
    _make_execute_review_run_node,
    finalize_node,
    human_review_node,
)
from reqpilot.ai.graph.review_state import ReviewWorkflowState
from reqpilot.application.review.execute_review_run_service import (
    ExecuteReviewRunService,
)
from reqpilot.domain.enums import ReviewRunStatus
from reqpilot.domain.reviews.workflow_execution import WorkflowExecutionStatus

# ------------------------------------------------------------------ #
# Thread ID / Config factory
# ------------------------------------------------------------------ #


def build_checkpoint_thread_id(
    project_id: UUID,
    workflow_execution_id: UUID,
    checkpoint_generation: int,
) -> str:
    """构建 generation-aware thread ID。

    checkpoint_generation 改变时 thread_id 必须改变，确保不同 attempt
    的 checkpoint 隔离。
    """
    if checkpoint_generation < 0:
        raise ValueError(f"checkpoint_generation must be non-negative, got {checkpoint_generation}")
    return f"review:{project_id}:{workflow_execution_id}:{checkpoint_generation}"


def build_workflow_config(
    project_id: UUID,
    workflow_execution_id: UUID,
    checkpoint_generation: int,
) -> RunnableConfig:
    """构建 graph config，统一 thread_id 与 checkpoint_ns。

    checkpoint_ns 固定为空字符串。
    """
    return {
        "configurable": {
            "thread_id": build_checkpoint_thread_id(
                project_id,
                workflow_execution_id,
                checkpoint_generation,
            ),
            "checkpoint_ns": "",
        }
    }


# ------------------------------------------------------------------ #
# Routing
# ------------------------------------------------------------------ #


def route_by_business_state(state: ReviewWorkflowState) -> str:
    """确定性路由：按 review_run_status 决定下一步。

    RUNNING → execute_review_run
    AWAITING_REVIEW → human_review
    其他 → END
    """
    status = state.get("review_run_status")
    if status == ReviewRunStatus.RUNNING.value:
        return "execute_review_run"
    if status == ReviewRunStatus.AWAITING_REVIEW.value:
        return "human_review"
    return END


def route_after_execute(state: ReviewWorkflowState) -> str:
    """执行后条件路由：按 workflow_status 决定是否需要人工审核。

    awaiting_human → human_review（高风险）
    completed → finalize（低/中风险自动完成）
    """
    wf_status = state.get("workflow_status")
    if wf_status == WorkflowExecutionStatus.AWAITING_HUMAN.value:
        return "human_review"
    return "finalize"


# ------------------------------------------------------------------ #
# Builder
# ------------------------------------------------------------------ #


def build_review_workflow(
    *,
    execute_review_run_service: ExecuteReviewRunService,
    checkpointer: BaseCheckpointSaver | None,  # type: ignore[type-arg]
) -> CompiledStateGraph:  # type: ignore[type-arg]
    """构建 P5-B4-I3 primitive review workflow graph。

    Graph topology:
        START
          └─ conditional route_by_business_state
               ├─ RUNNING → execute_review_run → human_review → finalize → END
               ├─ AWAITING_REVIEW → human_review → finalize → END
               └─ 其他 → END

    builder 不创建数据库连接、不调用 checkpointer.setup()、不访问 Settings。
    """
    builder = StateGraph(
        state_schema=ReviewWorkflowState,
        context_schema=WorkflowRuntimeContext,
    )

    # nodes
    execute_node = _make_execute_review_run_node(execute_review_run_service)
    builder.add_node("execute_review_run", execute_node)  # type: ignore[call-overload]
    builder.add_node("human_review", human_review_node)
    builder.add_node("finalize", finalize_node)

    # edges
    builder.add_conditional_edges(START, route_by_business_state)
    builder.add_conditional_edges("execute_review_run", route_after_execute)
    builder.add_edge("human_review", "finalize")
    builder.add_edge("finalize", END)

    return builder.compile(checkpointer=checkpointer)  # type: ignore[return-value]
