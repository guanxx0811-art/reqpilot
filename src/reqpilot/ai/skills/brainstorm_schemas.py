"""requirement_brainstorm Skill 正式输入输出 Schema。"""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from reqpilot.domain.enums import ConclusionCategory, ConclusionDeltaAction, ConclusionItemStatus


# ── 输入 ──


class BrainstormContextRef(BaseModel):
    """单个上下文引用。"""

    model_config = ConfigDict(extra="forbid")
    resource_type: str
    resource_id: UUID
    resource_version_id: UUID | None = None
    display_label: str = ""
    excerpt: str | None = None


class ProjectBasicInfo(BaseModel):
    """项目基础信息摘要。"""

    model_config = ConfigDict(extra="forbid")
    project_id: UUID
    project_name: str = ""
    project_description: str | None = None


class ConclusionSummary(BaseModel):
    """当前结论摘要——Skill 输入中使用的精简版。"""

    model_config = ConfigDict(extra="forbid")
    item_id: UUID
    category: str
    content: str
    status: str


class RecentMessageSummary(BaseModel):
    """最近消息摘要。"""

    model_config = ConfigDict(extra="forbid")
    role: str
    content: str


class RequirementBrainstormInput(BaseModel):
    """requirement_brainstorm Skill 正式输入 Schema。"""

    model_config = ConfigDict(extra="forbid")

    session_id: UUID
    session_mode: str
    bound_project_id: UUID | None = None

    current_user_message: str = Field(min_length=1)
    recent_message_history: list[RecentMessageSummary] = Field(
        default_factory=list, max_length=20
    )
    current_conclusions: list[ConclusionSummary] = Field(default_factory=list)

    default_context_refs: list[BrainstormContextRef] = Field(default_factory=list)
    turn_context_additions: list[BrainstormContextRef] = Field(default_factory=list)
    turn_context_exclusions: list[UUID] = Field(default_factory=list)

    project_basic_info: ProjectBasicInfo | None = None
    selected_document_excerpts: list[str] = Field(default_factory=list)
    selected_requirement_snapshots: list[str] = Field(default_factory=list)

    skill_version: str
    prompt_version: str
    generation_intent_id: UUID

    message_history_max_chars: int = Field(default=8000)
    document_excerpt_max_chars: int = Field(default=3000)


# ── 输出 ──


class ConclusionDeltaItem(BaseModel):
    """单条结构化结论增量。"""

    model_config = ConfigDict(extra="forbid")

    action: ConclusionDeltaAction
    category: ConclusionCategory
    content: str = ""
    status: ConclusionItemStatus = ConclusionItemStatus.AI_SUGGESTED
    target_item_id: UUID | None = None
    assumptions_marker: bool = False
    reason: str = ""


class SourceRefOutputItem(BaseModel):
    """输出中的来源引用。"""

    model_config = ConfigDict(extra="forbid")

    source_type: str
    source_id: UUID
    version_id: UUID | None = None
    message_id: UUID | None = None
    display_label: str = ""
    locator: str | None = None
    inference: bool = False


class StructuredDelta(BaseModel):
    """本轮结构化增量——actions + source_refs + assumptions。"""

    model_config = ConfigDict(extra="forbid")

    actions: list[ConclusionDeltaItem] = Field(default_factory=list)
    source_refs: list[SourceRefOutputItem] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    readiness: str = Field(default="insufficient")


class RequirementBrainstormOutput(BaseModel):
    """requirement_brainstorm Skill 正式输出 Schema。"""

    model_config = ConfigDict(extra="forbid")

    assistant_reply: str = Field(min_length=1)
    follow_up_needed: bool = False
    follow_up_questions: list[str] = Field(default_factory=list)
    structured_delta: StructuredDelta
    readiness: str = Field(default="insufficient")
    assumptions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    model_provider: str | None = None
    model_name: str | None = None
