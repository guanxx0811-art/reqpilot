"""Brainstorm API Schema——Phase 10B1-A。"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

# ── Session ──


class BrainstormSessionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project_id: UUID | None = None
    title: str = Field(default="", max_length=300)


class BrainstormSessionUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=300)


class BrainstormSessionBindProject(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project_id: UUID


class BrainstormSessionRead(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    project_id: UUID | None
    mode: str
    status: str
    title: str
    created_at: datetime
    updated_at: datetime


# ── Message ──


class BrainstormMessageCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: str = Field(default="user")
    content: str = Field(min_length=1)
    request_id: UUID


class BrainstormMessageRead(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    session_id: UUID
    role: str
    content: str
    sequence: int
    request_id: UUID
    created_at: datetime


# ── SkillRun ──


class SkillRunStart(BaseModel):
    model_config = ConfigDict(extra="forbid")
    skill_name: str = Field(min_length=1)
    skill_version: str = Field(min_length=1)
    prompt_version: str = Field(default="1.0.0", min_length=1)
    request_id: UUID
    generation_intent_id: UUID
    input_payload: dict  # type: ignore[type-arg]


class SkillRunRead(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    session_id: UUID
    skill_name: str
    skill_version: str
    status: str
    result_status: str
    model_provider: str | None
    model_name: str | None
    input_tokens: int | None
    output_tokens: int | None
    latency_ms: int | None
    error_type: str | None
    retry_count: int
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime


# ── Error ──


class ApiErrorResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    error_code: str
    detail: str


# ── Phase 10B1-B：Brainstorm Turn、结构化结论、上下文 ──


class BrainstormTurnRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: str = Field(min_length=1)
    request_id: UUID
    generation_intent_id: UUID
    turn_context_additions: list[dict[str, object]] = Field(default_factory=list)
    turn_context_exclusions: list[UUID] = Field(default_factory=list)


class BrainstormTurnResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_message: BrainstormMessageRead
    assistant_message: BrainstormMessageRead | None
    skill_run: SkillRunRead
    structured_update_status: str
    conclusion_updates: list[dict[str, object]] = Field(default_factory=list)


class StructuredRetryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID
    generation_intent_id: UUID


class ConclusionItemRead(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    session_id: UUID
    category: str
    content: str
    status: str
    source_refs: list[dict[str, object]] = Field(default_factory=list)
    assumptions_marker: bool
    current_revision_number: int
    row_version: int
    sort_order: int
    created_at: datetime
    updated_at: datetime
    discarded_at: datetime | None


class ConclusionRevisionRead(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    item_id: UUID
    revision_number: int
    previous_revision_id: UUID | None
    content_snapshot: str
    status_snapshot: str
    source_refs_snapshot: list[dict[str, object]] = Field(default_factory=list)
    change_source: str
    change_reason: str
    resolution_status: str
    proposed_by: str
    created_at: datetime
    adopted_at: datetime | None
    rejected_at: datetime | None


class ConclusionConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_row_version: int


class ConclusionEditRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: str = Field(min_length=1)
    category: str | None = None
    expected_row_version: int
    change_reason: str = ""


class ConclusionResolveClarificationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    resolution_content: str = Field(min_length=1)
    expected_row_version: int


class ContextAddRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    resource_type: str
    resource_id: UUID
    resource_version_id: UUID | None = None
    display_label: str = ""


class ContextSelectionRead(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    session_id: UUID
    project_id: UUID
    resource_type: str
    resource_id: UUID
    resource_version_id: UUID | None
    display_label: str
    status: str
    created_at: datetime
    removed_at: datetime | None


# ── Phase 10B1-C：User Story ──


class GenerationReadinessResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    can_generate: bool
    readiness: str
    confirmed_count: int
    ai_suggested_count: int
    needs_clarification_count: int
    unresolved_items: list[dict[str, object]] = Field(default_factory=list)
    requires_acknowledgement: bool
    blocking_reasons: list[str] = Field(default_factory=list)


class StoryGenerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    generation_kind: str
    request_id: UUID
    generation_intent_id: UUID
    user_acknowledgment: bool = False
    selected_story_ids: list[UUID] = Field(default_factory=list)


class GenerationBatchRead(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    session_id: UUID
    project_id: UUID | None
    skill_run_id: UUID
    batch_number: int
    generation_kind: str
    story_count: int
    status: str
    assumptions_acknowledged: bool
    created_at: datetime


class StoryVersionRead(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    story_id: UUID
    version_number: int
    title: str
    user_role: str
    goal: str
    business_value: str
    description: str
    acceptance_criteria: list[str] = Field(default_factory=list)
    business_rules: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    priority: str | None
    change_source: str
    change_reason: str
    source_batch_id: UUID | None
    source_skill_run_id: UUID | None
    source_story_ids: list[UUID] | None
    created_at: datetime
    # is_adopted 为派生字段：由 response mapper 按 version.id == story.adopted_version_id 计算。
    # 不提供 is_candidate——当前模型不记录版本采用历史，无法区分「从未采用」与「曾采用后被替换」。
    is_adopted: bool


class StorySourceRefRead(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    story_version_id: UUID
    field_name: str
    source_type: str
    source_id: UUID
    source_version_id: UUID | None
    message_id: UUID | None
    conclusion_item_id: UUID | None
    conclusion_revision_id: UUID | None
    display_label: str
    locator: str | None
    is_inference: bool
    created_at: datetime


class UserStoryRead(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    session_id: UUID
    project_id: UUID | None
    origin_batch_id: UUID | None
    story_number: int
    status: str
    adopted_version_id: UUID | None
    row_version: int
    contains_assumptions: bool
    created_at: datetime
    updated_at: datetime
    discarded_at: datetime | None


class StoryRefineRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: str
    request_id: UUID
    generation_intent_id: UUID
    user_instruction: str = ""
    related_story_ids: list[UUID] = Field(default_factory=list)
    base_version_id: UUID | None = None


class StoryManualCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=500)
    user_role: str = Field(min_length=1)
    goal: str = Field(min_length=1)
    business_value: str = Field(min_length=1)
    description: str = ""
    acceptance_criteria: list[str] = Field(default_factory=list, min_length=1)
    business_rules: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    priority: str | None = None
    adopt_immediately: bool = False


class StoryManualEditRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=500)
    user_role: str = Field(min_length=1)
    goal: str = Field(min_length=1)
    business_value: str = Field(min_length=1)
    description: str = ""
    acceptance_criteria: list[str] = Field(default_factory=list, min_length=1)
    business_rules: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    priority: str | None = None
    expected_row_version: int
    change_reason: str = ""
    adopt_immediately: bool = False


class StoryConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_row_version: int


class StoryAdoptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_row_version: int


class FieldDiffRead(BaseModel):
    model_config = ConfigDict(extra="forbid")
    field_name: str
    old_value: object | None = None
    new_value: object | None = None
    change_type: str
    left_is_adopted: bool
    right_is_adopted: bool


class StoryRefinementRead(BaseModel):
    model_config = ConfigDict(extra="forbid")
    skill_run_id: UUID
    operation: str
    new_version: StoryVersionRead | None = None
    new_stories: list[UserStoryRead] = Field(default_factory=list)
    change_summary: str = ""
    warnings: list[str] = Field(default_factory=list)
