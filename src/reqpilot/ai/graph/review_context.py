"""WorkflowRuntimeContext——graph 运行时上下文。

通过 LangGraph context_schema 注入每轮 invoke 的 run-scoped context。
不进入 checkpoint、不进入 interrupt payload、不进入 graph output。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from uuid import UUID


@dataclass(frozen=True, slots=True)
class WorkflowRuntimeContext:
    """Graph 运行时上下文。

    processing_token repr=False 保证不泄漏到日志或 checkpoint。
    不在 context 中放 Session、Connection 或 Repository。
    """

    processing_token: UUID = field(repr=False)
    project_id: UUID
    review_run_id: UUID
