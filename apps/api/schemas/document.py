"""Document API Schema。"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, field_validator


class DocumentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    description: str | None = None

    @field_validator("title")
    @classmethod
    def _trim_title(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("title 不能为空")
        return v

    @field_validator("description")
    @classmethod
    def _trim_description(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return v.strip() or None


class DocumentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = None
    description: str | None = None
    status: str | None = None

    @field_validator("title")
    @classmethod
    def _trim_title(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        if not v:
            raise ValueError("title 不能为空")
        return v

    @field_validator("description")
    @classmethod
    def _trim_description(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return v.strip() or None

    @field_validator("status")
    @classmethod
    def _validate_status(cls, v: str | None) -> str | None:
        if v is None:
            return None
        if v not in ("active", "archived"):
            raise ValueError("status 必须为 active 或 archived")
        return v


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    title: str
    description: str | None
    status: str
    created_at: datetime
    updated_at: datetime
