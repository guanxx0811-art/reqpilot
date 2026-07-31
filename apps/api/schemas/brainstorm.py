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
