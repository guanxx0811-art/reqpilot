"""Phase 10A-3 人工审核与需求登记 API Schema。"""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

_VALID_DECISIONS = frozenset(
    {"confirmed", "confirmed_after_edit", "clarification_required", "rejected"}
)
_VALID_REGISTRY_ACTIONS = frozenset({"create_new", "update_existing", "no_longer_applicable"})


# ── 审核决定输入 ──


class EditedContentSchema(BaseModel):
    """人工修改后的需求内容——稳定 API contract。

    请求时只需提供业务字段。响应时包含完整 round-trip 字段。
    """

    model_config = ConfigDict(extra="forbid")

    title: str
    description: str | None = None
    requirement_type: str = "functional"
    user_role: str | None = None
    scenario: str | None = None
    expected_behavior: str | None = None
    business_rules: list[str] = []
    acceptance_criteria: list[str] = []
    risk_level: str = "medium"
    confidence: float | None = None

    @field_validator("title")
    @classmethod
    def _title_non_empty(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("title 不能为空")
        return v


class EditedContentResponseSchema(BaseModel):
    """响应中使用的完整 edited_content——含内部 round-trip 字段。"""

    model_config = ConfigDict(extra="forbid")

    title: str
    description: str | None = None
    requirement_type: str = "functional"
    user_role: str | None = None
    scenario: str | None = None
    expected_behavior: str | None = None
    business_rules: list[str] = []
    acceptance_criteria: list[str] = []
    risk_level: str = "medium"
    confidence: float | None = None
    # internal round-trip fields
    id: str | None = None
    project_id: str | None = None
    requirement_id: str | None = None
    version_number: int | None = None
    review_run_id: str | None = None


class ReviewDecisionEntry(BaseModel):
    """单条审核决定输入。"""

    model_config = ConfigDict(extra="forbid")

    requirement_id: UUID
    decision: str = Field(min_length=1, max_length=32)
    edited_content: EditedContentSchema | None = None
    clarification_note: str | None = Field(None, max_length=2000)
    rejection_reason: str | None = Field(None, max_length=2000)
    registry_action: str | None = Field(None, max_length=32)
    target_requirement_id: UUID | None = None
    comment: str | None = Field(None, max_length=2000)

    @field_validator("decision")
    @classmethod
    def _validate_decision(cls, v: str) -> str:
        v = v.strip()
        if v not in _VALID_DECISIONS:
            raise ValueError(f"decision 必须为 {sorted(_VALID_DECISIONS)} 之一，实际: {v}")
        return v

    @field_validator("registry_action")
    @classmethod
    def _validate_registry_action(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        if v not in _VALID_REGISTRY_ACTIONS:
            raise ValueError(
                f"registry_action 必须为 {sorted(_VALID_REGISTRY_ACTIONS)} 之一，实际: {v}"
            )
        return v


class SubmitDecisionsRequest(BaseModel):
    """批量提交审核决定。"""

    model_config = ConfigDict(extra="forbid")

    submission_id: UUID
    decisions: list[ReviewDecisionEntry] = Field(min_length=1)
    actor_id: str | None = Field(None, max_length=128)
    expected_row_version: int | None = None
    lock_token: str | None = None


# ── 审核决定响应 ──


class SubmitDecisionsResponse(BaseModel):
    """提交审核决定响应。"""

    model_config = ConfigDict(extra="forbid")

    accepted_count: int
    idempotent: bool
    work_order_status: str
    work_order_phase: str


class SavedDecisionItem(BaseModel):
    """已保存的单条决定。"""

    model_config = ConfigDict(extra="forbid")

    requirement_id: str
    decision: str
    registry_action: str | None = None
    target_requirement_id: str | None = None
    clarification_note: str | None = None
    rejection_reason: str | None = None
    comment: str | None = None
    edited_content: EditedContentResponseSchema | None = None
    decided_at: str | None = None


class AICandidateItem(BaseModel):
    """AI 候选概览。"""

    model_config = ConfigDict(extra="forbid")

    requirement_id: str
    origin_key: str
    status: str
    title: str
    description: str | None
    requirement_type: str


class ReviewDetailResponse(BaseModel):
    """人工审核详情。"""

    model_config = ConfigDict(extra="forbid")

    phase: str
    status: str
    current_review_run_id: str | None
    ai_candidates: list[AICandidateItem]
    saved_decisions: list[SavedDecisionItem]


# ── 登记响应 ──


class RegistrationResultResponse(BaseModel):
    """登记结果响应。"""

    model_config = ConfigDict(extra="forbid")

    confirmed_count: int = 0
    confirmed_after_edit_count: int = 0
    clarification_required_count: int = 0
    rejected_count: int = 0
    create_new_count: int = 0
    update_existing_count: int = 0
    no_longer_applicable_count: int = 0
    failed_entries: list[dict[str, object]] = []
    work_order_status: str = ""
    work_order_phase: str = ""


class RegistrationSummaryResponse(BaseModel):
    """登记结果摘要。"""

    model_config = ConfigDict(extra="forbid")

    phase: str
    status: str
    current_review_run_id: str | None
    counts: dict[str, int]
