"""SourceRef discriminated union——字段级来源追溯的严格 Schema。"""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class UserMessageSourceRef(BaseModel):
    """用户消息来源。"""

    model_config = ConfigDict(extra="forbid")
    source_type: Literal["user_message"] = "user_message"
    message_id: UUID
    display_label: str = ""


class ProjectDocumentSourceRef(BaseModel):
    """项目文档来源。"""

    model_config = ConfigDict(extra="forbid")
    source_type: Literal["project_document"] = "project_document"
    document_id: UUID
    version_id: UUID | None = None
    locator: str | None = Field(default=None, description="页码/段落位置引用")
    display_label: str = ""


class RequirementVersionSourceRef(BaseModel):
    """正式需求版本来源。"""

    model_config = ConfigDict(extra="forbid")
    source_type: Literal["requirement_version"] = "requirement_version"
    requirement_id: UUID
    version_id: UUID
    display_label: str = ""


class AIInferenceSourceRef(BaseModel):
    """AI 推断来源——必须显式标记 inference。"""

    model_config = ConfigDict(extra="forbid")
    source_type: Literal["ai_inference"] = "ai_inference"
    skill_run_id: UUID
    display_label: str = ""


SourceRef = (
    UserMessageSourceRef
    | ProjectDocumentSourceRef
    | RequirementVersionSourceRef
    | AIInferenceSourceRef
)


def validate_source_refs(raw: list[dict[str, object]]) -> list[SourceRef]:
    """校验并解析 JSONB 中的 source_refs 数组为强类型 SourceRef 列表。

    使用 Pydantic discriminated union：按 source_type 字段自动路由到正确的子类型。
    """
    from pydantic import TypeAdapter

    adapter: TypeAdapter[list[SourceRef]] = TypeAdapter(list[SourceRef])  # type: ignore[valid-type]
    return adapter.validate_python(raw)
