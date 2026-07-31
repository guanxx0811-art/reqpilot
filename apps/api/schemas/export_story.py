"""User Story 导出 API Schema。"""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class StoryExportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    format: str = Field(min_length=1)  # 'markdown' | 'txt' | 'xlsx'
    scope: str = Field(min_length=1)  # 'selected' | 'all_adopted'
    story_ids: list[UUID] = Field(default_factory=list)
