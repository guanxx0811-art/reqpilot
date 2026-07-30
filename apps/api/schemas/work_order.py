"""WorkOrder API Schema。"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class WorkOrderCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    original_requirement: str = Field(min_length=1)
    user_business_version: str | None = Field(default=None, max_length=100)
    background: str | None = None
    ai_review_goal: str | None = None

    @field_validator("name")
    @classmethod
    def _trim_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("name 不能为空")
        if len(v) > 200:
            raise ValueError("name 最大 200 chars")
        return v

    @field_validator("original_requirement")
    @classmethod
    def _trim_original_requirement(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("original_requirement 不能为空")
        return v

    @field_validator("user_business_version")
    @classmethod
    def _trim_user_business_version(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        return v or None

    @field_validator("background")
    @classmethod
    def _trim_background(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        return v or None

    @field_validator("ai_review_goal")
    @classmethod
    def _trim_ai_review_goal(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        return v or None


class WorkOrderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: UUID
    project_id: UUID
    family_id: UUID
    workflow_version: int
    name: str
    user_business_version: str | None
    phase: str
    status: str
    original_requirement: str
    background: str | None
    ai_review_goal: str | None
    source_work_order_id: UUID | None
    current_review_run_id: UUID | None
    row_version: int = 1
    created_at: datetime
    updated_at: datetime


class WorkOrderFamilyGroupRead(BaseModel):
    """列表响应：每个版本族一组。"""

    model_config = ConfigDict(extra="forbid")

    family_id: UUID
    name: str
    user_business_version: str | None
    latest_workflow_version: int
    current_effective_version: int | None
    phase: str
    status: str
    updated_at: str
    versions: list[WorkOrderRead]
