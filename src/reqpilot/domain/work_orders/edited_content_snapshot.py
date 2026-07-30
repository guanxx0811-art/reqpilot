"""EditedContentSnapshot——confirmed_after_edit 的人工修改内容稳定 JSON 契约。

覆盖 RequirementVersion 的全部字段。用于 JSONB 序列化/反序列化。
"""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID

from pydantic import BaseModel, ConfigDict

if TYPE_CHECKING:
    from reqpilot.domain.requirements.entity import RequirementVersion


class EditedContentSnapshot(BaseModel):
    """人工修改后的需求内容快照——稳定的 JSON schema。

    所有字段均为可选（保持与 API 输入灵活性的一致），
    但 title 在 validated 时必须非空。
    """

    model_config = ConfigDict(extra="forbid")

    project_id: str | None = None
    requirement_id: str | None = None
    version_number: int | None = None
    title: str | None = None
    description: str | None = None
    requirement_type: str | None = None  # RequirementType value
    user_role: str | None = None
    scenario: str | None = None
    expected_behavior: str | None = None
    business_rules: list[str] | None = None
    acceptance_criteria: list[str] | None = None
    risk_level: str | None = None  # RiskLevel value
    confidence: float | None = None
    # Internal: stored for round-trip fidelity
    id: str | None = None
    review_run_id: str | None = None

    @classmethod
    def from_requirement_version(cls, rv) -> EditedContentSnapshot:
        """从 RequirementVersion 领域实体构造快照。"""
        from reqpilot.domain.requirements.entity import RequirementVersion

        if not isinstance(rv, RequirementVersion):
            raise ValueError(f"expected RequirementVersion, got {type(rv)}")
        return cls(
            id=str(rv.id) if rv.id else None,
            project_id=str(rv.project_id),
            requirement_id=str(rv.requirement_id),
            version_number=rv.version_number,
            title=rv.title,
            description=rv.description,
            requirement_type=rv.requirement_type.value,
            user_role=rv.user_role,
            scenario=rv.scenario,
            expected_behavior=rv.expected_behavior,
            business_rules=list(rv.business_rules) if rv.business_rules else None,
            acceptance_criteria=list(rv.acceptance_criteria) if rv.acceptance_criteria else None,
            risk_level=rv.risk_level.value,
            confidence=rv.confidence,
            review_run_id=str(rv.review_run_id) if rv.review_run_id else None,
        )

    def to_requirement_version(self, project_id: UUID, requirement_id: UUID) -> RequirementVersion:
        """转换为 RequirementVersion 领域实体。"""
        from uuid import uuid4

        from reqpilot.domain.enums import RequirementType, RiskLevel
        from reqpilot.domain.requirements.entity import RequirementVersion

        if not self.title or not self.title.strip():
            raise ValueError("title 不能为空")

        req_type = RequirementType(self.requirement_type or "functional")
        risk = RiskLevel(self.risk_level or "medium")

        rv_id = UUID(self.id) if self.id else uuid4()
        run_id = UUID(self.review_run_id) if self.review_run_id else None

        return RequirementVersion(
            project_id=project_id,
            requirement_id=requirement_id,
            version_number=self.version_number or 1,
            title=self.title.strip(),
            requirement_type=req_type,
            id=rv_id,
            review_run_id=run_id,
            description=self.description,
            user_role=self.user_role,
            scenario=self.scenario,
            expected_behavior=self.expected_behavior,
            business_rules=tuple(self.business_rules) if self.business_rules else (),
            acceptance_criteria=tuple(self.acceptance_criteria) if self.acceptance_criteria else (),
            risk_level=risk,
            confidence=self.confidence,
        )
