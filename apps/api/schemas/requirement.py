"""Requirement API Schema。"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class RequirementSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: UUID
    project_id: UUID
    origin_key: str
    status: str
    requirement_type: str | None
    title: str | None
    risk_level: str | None
    current_version: int
    created_at: datetime | None


class EvidenceSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    evidence_id: UUID
    relation: str
    text_snippet: str
    reference: str
    chunk_index: int


class IssueSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    issue_id: UUID
    category: str
    severity: str
    status: str
    title: str
    origin_key: str


class DecisionSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    decision_id: UUID
    summary: str
    risk_level: str
    recommendation: str | None


class ActionItemSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    action_item_id: UUID
    description: str
    status: str
    source_issue_id: UUID | None


class SourceWorkOrderReference(BaseModel):
    """来源工作单轻量引用。"""

    model_config = ConfigDict(extra="forbid")

    work_order_id: str
    workflow_version: int | None = None
    work_order_name: str | None = None
    work_order_status: str | None = None


class RequirementVersionSummaryResponse(BaseModel):
    """版本列表项。"""

    model_config = ConfigDict(extra="forbid")

    version_id: str
    requirement_id: str
    version_number: int
    title: str
    requirement_type: str | None = None
    status: str
    is_latest: bool
    is_current_effective: bool
    previous_version_id: str | None = None
    source_work_order: SourceWorkOrderReference | None = None
    registry_action: str | None = None
    created_at: str | None = None


class RequirementVersionDetailResponse(BaseModel):
    """单个版本完整详情——历史只读。"""

    model_config = ConfigDict(extra="forbid")

    version_id: str
    requirement_id: str
    version_number: int
    title: str
    description: str | None = None
    requirement_type: str | None = None
    user_role: str | None = None
    scenario: str | None = None
    expected_behavior: str | None = None
    business_rules: list[str] = []
    acceptance_criteria: list[str] = []
    risk_level: str | None = None
    confidence: float | None = None
    status: str
    is_latest: bool
    is_current_effective: bool
    previous_version_id: str | None = None
    source_work_order: SourceWorkOrderReference | None = None
    registry_action: str | None = None
    created_at: str | None = None


class RequirementDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: UUID
    project_id: UUID
    origin_key: str
    status: str
    current_version: int
    latest_version: int
    total_versions: int
    created_at: datetime | None
    title: str | None
    description: str | None
    requirement_type: str | None
    user_role: str | None
    scenario: str | None
    expected_behavior: str | None
    business_rules: tuple[str, ...] = ()
    acceptance_criteria: tuple[str, ...] = ()
    risk_level: str | None = None
    confidence: float | None = None
    evidence: tuple[EvidenceSummaryResponse, ...] = ()
    issues: tuple[IssueSummaryResponse, ...] = ()
    analysis_decisions: tuple[DecisionSummaryResponse, ...] = ()
    action_items: tuple[ActionItemSummaryResponse, ...] = ()
    source_work_order: SourceWorkOrderReference | None = None
    current_effective_version: int | None = None
