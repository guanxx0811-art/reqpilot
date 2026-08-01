"""WorkOrder Grouping API Schema。"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

# ── Preview ──


class WorkOrderGroupingPreviewRequest(BaseModel):
    """分组预览请求。"""

    model_config = ConfigDict(extra="forbid")

    story_ids: list[UUID] = Field(min_length=1)
    strategy: str = Field(default="one_story_per_work_order", max_length=50)


class StoryGroupingSummaryRead(BaseModel):
    """Preview 中的单条 Story 摘要。"""

    model_config = ConfigDict(extra="forbid")

    story_id: UUID
    story_number: int
    title: str
    status: str
    adopted_version_id: UUID
    version_number: int
    contains_assumptions: bool


class WorkOrderGroupPreviewRead(BaseModel):
    """单个分组预览。"""

    model_config = ConfigDict(extra="forbid")

    group_key: str
    suggested_title: str
    suggested_description: str
    story_ids: list[UUID]
    story_summaries: list[StoryGroupingSummaryRead]
    acceptance_criteria_preview: list[str]
    assumptions_warning: bool
    source_version_ids: list[UUID]


class WorkOrderGroupingPreviewResponse(BaseModel):
    """分组预览完整响应。"""

    model_config = ConfigDict(extra="forbid")

    session_id: UUID
    project_id: UUID
    selected_story_ids: list[UUID]
    strategy: str
    groups: list[WorkOrderGroupPreviewRead]
    warnings: list[str]
    source_fingerprint: str
    generated_at: datetime = Field(default_factory=datetime.now)


# ── Confirm ──


class WorkOrderGroupConfirmItem(BaseModel):
    """单个确认分组——映射到一个 WorkOrder。"""

    model_config = ConfigDict(extra="forbid")

    group_key: str
    name: str = Field(min_length=1, max_length=200)
    original_requirement: str = Field(min_length=1)
    background: str | None = None
    ai_review_goal: str | None = None
    user_business_version: str | None = None
    story_ids: list[UUID] = Field(min_length=1)


class WorkOrderGroupingConfirmRequest(BaseModel):
    """用户确认的分组结构。"""

    model_config = ConfigDict(extra="forbid")

    request_id: UUID
    expected_source_fingerprint: str
    groups: list[WorkOrderGroupConfirmItem] = Field(min_length=1)


class WorkOrderGroupMappingRead(BaseModel):
    """单个 group → WorkOrder 映射。"""

    model_config = ConfigDict(extra="forbid")

    group_key: str
    work_order_id: UUID
    story_ids: list[UUID]


class WorkOrderGroupingConfirmResponse(BaseModel):
    """Confirm 创建结果。"""

    model_config = ConfigDict(extra="forbid")

    request_id: UUID
    created_work_orders: list[WorkOrderGroupMappingRead]
    snapshot_count: int
    is_replay: bool


# ── Snapshot Read ──


class WorkOrderStorySnapshotRead(BaseModel):
    """只读 snapshot 响应。"""

    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: UUID
    work_order_id: UUID
    story_id: UUID
    story_version_id: UUID
    story_number: int
    snapshot_schema_version: int
    title: str = ""
    version_number: int = 0
    snapshot_checksum: str
    contains_assumptions: bool = False
    source_ref_count: int = 0
    created_at: datetime | None = None
