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
