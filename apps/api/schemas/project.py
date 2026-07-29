"""Project API Schema。"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, field_validator


class ProjectCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    description: str | None = None
    goal: str | None = None
    tags: list[str] | None = None
    status: str | None = None

    @field_validator("name")
    @classmethod
    def _trim_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("name 不能为空")
        return v

    @field_validator("description")
    @classmethod
    def _trim_description(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return v.strip() or None

    @field_validator("goal")
    @classmethod
    def _trim_goal(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return v.strip() or None

    @field_validator("tags")
    @classmethod
    def _normalize_tags(cls, v: list[str] | None) -> list[str]:
        if v is None:
            return []
        return list(dict.fromkeys(t.strip() for t in v if t.strip()))

    @field_validator("status")
    @classmethod
    def _validate_create_status(cls, v: str | None) -> str | None:
        if v is None:
            return None
        if v not in ("planning", "active", "completed"):
            raise ValueError("创建时 status 必须为 planning / active / completed，不允许 archived")
        return v


class ProjectUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    description: str | None = None
    goal: str | None = None
    tags: list[str] | None = None
    status: str | None = None

    @field_validator("name")
    @classmethod
    def _trim_name(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        if not v:
            raise ValueError("name 不能为空")
        return v

    @field_validator("description")
    @classmethod
    def _trim_description(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return v.strip() or None

    @field_validator("goal")
    @classmethod
    def _trim_goal(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return v.strip() or None

    @field_validator("tags")
    @classmethod
    def _normalize_tags(cls, v: list[str] | None) -> list[str]:
        if v is None:
            return []
        return list(dict.fromkeys(t.strip() for t in v if t.strip()))

    @field_validator("status")
    @classmethod
    def _validate_status(cls, v: str | None) -> str | None:
        if v is None:
            return None
        if v not in ("planning", "active", "completed", "archived"):
            raise ValueError("status 必须为 planning / active / completed / archived")
        return v


class ProjectRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    description: str | None
    goal: str | None
    tags: list[str]
    status: str
    created_at: datetime
    updated_at: datetime


class ProjectOverviewRead(BaseModel):
    """批量项目概览——含统计计数字段。"""

    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: UUID
    name: str
    description: str | None
    goal: str | None
    tags: list[str]
    status: str
    created_at: datetime
    updated_at: datetime
    document_count: int
    requirement_count: int
    pending_review_count: int
    confirmed_requirement_count: int
