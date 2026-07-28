"""ReviewWorkflowState——LangGraph 评审工作流 State。

只包含可由 checkpoint 安全持久的简单类型字段。
严禁放入 processing_token、lease、完整 Domain Entity、
Evidence text、prompt、model raw output 或 service 对象。
"""

from __future__ import annotations

from typing import TypedDict
from uuid import UUID


class ReviewWorkflowState(TypedDict, total=False):
    """评审工作流 State。

    所有字段值只能是 UUID、str 或 None。token/lease/Entity/service
    等对象通过 Runtime context 传入，不进入 State。
    """

    workflow_execution_id: UUID
    project_id: UUID
    review_run_id: UUID
    review_run_status: str | None
    workflow_status: str | None
    decision_id: UUID | None
    safe_error_code: str | None
