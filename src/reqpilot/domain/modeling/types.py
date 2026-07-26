"""Phase 4 模型领域类型——provider-neutral、不依赖外部 SDK。

ModelRole、ModelMessageRole、ModelMessage、ModelCallContext。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

# ------------------------------------------------------------------ #
# ModelRole
# ------------------------------------------------------------------ #

_OPERATION_PATTERN = re.compile(r"^[a-z0-9](?:[a-z0-9_-]*[a-z0-9])?$")


class ModelRole(StrEnum):
    """逻辑模型角色——全部映射到 glm-5.2，但控制推理预算和超时。

    - FAST：低延迟结构化任务（Query Rewrite、分类、简单 metadata）。
    - STANDARD：常规结构化生成（需求提取、分析、报告）。
    - REASONING：需要更高推理预算的复杂任务（冲突、权限、隐私）。
    """

    FAST = "fast"
    STANDARD = "standard"
    REASONING = "reasoning"


# ------------------------------------------------------------------ #
# ModelMessageRole
# ------------------------------------------------------------------ #


class ModelMessageRole(StrEnum):
    """provider-neutral 消息角色。"""

    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"


# ------------------------------------------------------------------ #
# ModelMessage
# ------------------------------------------------------------------ #


@dataclass(frozen=True, slots=True)
class ModelMessage:
    """provider-neutral 单条消息。

    不携带 tool role、attachments、arbitrary metadata 或 provider-specific 字段。
    """

    role: ModelMessageRole
    content: str

    def __post_init__(self) -> None:
        if not isinstance(self.role, ModelMessageRole):
            raise ValueError(f"role 必须为 ModelMessageRole，实际: {type(self.role).__name__}")
        if not isinstance(self.content, str):
            raise ValueError(f"content 必须为 str，实际: {type(self.content).__name__}")
        stripped = self.content.strip()
        if not stripped:
            raise ValueError("content 不能为空白")
        object.__setattr__(self, "content", stripped)


# ------------------------------------------------------------------ #
# ModelCallContext
# ------------------------------------------------------------------ #


@dataclass(frozen=True, slots=True)
class ModelCallContext:
    """模型调用溯源上下文——仅用于日志关联，不由模型决定。

    trace_id 由调用方（API middleware 或 LangGraph node）生成。
    operation 是稳定 machine-readable 标识，如 "requirement_extraction"。
    """

    trace_id: UUID
    operation: str
    prompt_version: str | None = None
    project_id: UUID | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.trace_id, UUID):
            raise ValueError(f"trace_id 必须为 UUID，实际: {type(self.trace_id).__name__}")

        if not isinstance(self.operation, str) or not self.operation.strip():
            raise ValueError("operation 不能为空白")
        cleaned_op = self.operation.strip()
        if len(cleaned_op) > 100:
            raise ValueError(f"operation 最大 100 chars，实际: {len(cleaned_op)}")
        # 允许单字符（如 "x"），但至少匹配模式
        if not _OPERATION_PATTERN.fullmatch(cleaned_op):
            raise ValueError(
                f"operation 只允许 ASCII 小写字母、数字、下划线和连字符，"
                f"首尾必须是字母或数字，实际: {cleaned_op!r}"
            )
        object.__setattr__(self, "operation", cleaned_op)

        if self.project_id is not None and not isinstance(self.project_id, UUID):
            raise ValueError(
                f"project_id 必须为 UUID 或 None，实际: {type(self.project_id).__name__}"
            )

        if self.prompt_version is not None:
            if not isinstance(self.prompt_version, str):
                raise ValueError(
                    f"prompt_version 必须为 str 或 None，实际: {type(self.prompt_version).__name__}"
                )
            pv = self.prompt_version.strip()
            if not pv:
                raise ValueError("prompt_version 存在但为空白")
            if len(pv) > 100:
                raise ValueError(f"prompt_version 最大 100 chars，实际: {len(pv)}")
            object.__setattr__(self, "prompt_version", pv)
