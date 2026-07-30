"""Phase 10A-2 AI Review API Schema。"""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

# ── 文档准备 ──


class DocumentVersionEntry(BaseModel):
    """文档版本关联项。"""

    model_config = ConfigDict(extra="forbid")
    document_id: UUID
    document_version_id: UUID


class DocumentPreparationUpdate(BaseModel):
    """保存文档准备阶段输入。"""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(None, min_length=1, max_length=200)
    original_requirement: str | None = Field(None, min_length=1)
    user_business_version: str | None = Field(None, max_length=100)
    background: str | None = None
    ai_review_goal: str | None = None
    document_versions: list[DocumentVersionEntry] | None = None
    # 10A-4: optimistic concurrency
    expected_row_version: int | None = None
    lock_token: str | None = None
    request_id: str | None = None


# ── AI 评审 ──


class StartAIReviewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    review_run_id: UUID
    workflow_execution_id: UUID
    review_run_status: str
    workflow_status: str
    requirements_count: int


class AIReviewListItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    review_run_id: UUID
    status: str
    workflow_execution_id: UUID | None
    workflow_status: str | None
    review_goal: str | None
    created_at: str
    completed_at: str | None
    is_current: bool
    requirements_count: int


class SourceDocumentVersion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str
    document_version_id: str
    ordinal: int
    filename: str | None


class EvidenceItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    evidence_id: str
    document_id: str
    document_version_id: str
    text_snippet: str
    reference: str
    relation: str


class RequirementResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    requirement_id: str
    origin_key: str
    title: str
    description: str | None
    requirement_type: str
    user_role: str | None
    scenario: str | None
    expected_behavior: str | None
    business_rules: list[str]
    acceptance_criteria: list[str]
    risk_level: str
    confidence: float | None
    status: str
    evidence: list[EvidenceItem] = []


class AIReviewDetailResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    review_run_id: UUID
    status: str
    workflow_execution_id: UUID | None
    workflow_status: str | None
    review_goal: str | None
    created_at: str
    completed_at: str | None
    source_document_versions: list[SourceDocumentVersion]
    requirements: list[RequirementResult]


class UpdateAIResultsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    requirements: list[dict[str, object]]
    expected_row_version: int | None = None
    lock_token: str | None = None


class SelectReviewRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pass  # No body needed, review_run_id is in the URL


# ── Document Version Info ──


class DocumentVersionSimpleInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str
    document_version_id: str
    filename: str | None
    document_type: str | None
    version_number: int | None
