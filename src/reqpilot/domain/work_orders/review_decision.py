"""WorkOrderReviewDecision 领域实体——逐条 AI 候选的人工审核决定。

与 P5-B4-I2 的 ReviewDecision（approve/reject，绑定 workflow_execution_id）不同：
本实体是业务层的人工审核，逐条 AI 候选决定，绑定 work_order_id + review_run_id。

规则：
- 每条 AI 候选只能有一个决定（UNIQUE 约束保证）。
- 实体不可变（frozen dataclass），不提供更新/删除 API。
- submission_id 用于幂等——相同 submission_id 重复保存不得产生重复决定。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from reqpilot.domain.requirements.entity import RequirementVersion


class WorkOrderReviewDecisionType(StrEnum):
    """人工审核四种决定。"""

    CONFIRMED = "confirmed"
    CONFIRMED_AFTER_EDIT = "confirmed_after_edit"
    CLARIFICATION_REQUIRED = "clarification_required"
    REJECTED = "rejected"


class RegistryAction(StrEnum):
    """登记动作——非 rejected 项必须选择。"""

    CREATE_NEW = "create_new"
    UPDATE_EXISTING = "update_existing"
    NO_LONGER_APPLICABLE = "no_longer_applicable"


@dataclass(frozen=True, slots=True)
class WorkOrderReviewDecision:
    """逐条 AI 候选的人工审核决定——不可变审计记录。"""

    project_id: UUID
    work_order_id: UUID
    review_run_id: UUID
    requirement_id: UUID
    decision: WorkOrderReviewDecisionType
    submission_id: UUID
    id: UUID = field(default_factory=uuid4)
    # confirmed_after_edit 时的修改后内容快照
    edited_content: RequirementVersion | None = None
    # clarification_required 时的澄清问题
    clarification_note: str | None = None
    # rejected 时的驳回原因
    rejection_reason: str | None = None
    # 登记动作（非 rejected 必填）
    registry_action: RegistryAction | None = None
    # update_existing / no_longer_applicable 时的目标 requirement_id
    target_requirement_id: UUID | None = None
    # 审核备注
    comment: str | None = None
    actor_id: str | None = None
    # 幂等：payload 规范化指纹
    payload_fingerprint: str = ""
    decided_at: datetime | None = None
    created_at: datetime | None = None

    def __post_init__(self) -> None:
        _validate_uuid(self.project_id, "project_id")
        _validate_uuid(self.work_order_id, "work_order_id")
        _validate_uuid(self.review_run_id, "review_run_id")
        _validate_uuid(self.requirement_id, "requirement_id")
        _validate_uuid(self.id, "id")
        _validate_uuid(self.submission_id, "submission_id")

        if not isinstance(self.decision, WorkOrderReviewDecisionType):
            raise ValueError(
                f"decision 必须为 WorkOrderReviewDecisionType，实际: {type(self.decision).__name__}"
            )

        # ── 按决定类型校验必填字段 ──
        if self.decision is WorkOrderReviewDecisionType.CONFIRMED_AFTER_EDIT:
            if self.edited_content is None:
                raise ValueError("confirmed_after_edit 必须提供 edited_content")
            if not isinstance(self.edited_content, RequirementVersion):
                raise ValueError("edited_content 必须为 RequirementVersion")

        if self.decision is WorkOrderReviewDecisionType.CLARIFICATION_REQUIRED:
            if not self.clarification_note or not self.clarification_note.strip():
                raise ValueError("clarification_required 必须填写 clarification_note")

        if self.decision is WorkOrderReviewDecisionType.REJECTED:
            if not self.rejection_reason or not self.rejection_reason.strip():
                raise ValueError("rejected 必须填写 rejection_reason")

        # ── 登记动作校验 ──
        if self.decision is not WorkOrderReviewDecisionType.REJECTED:
            if self.registry_action is None:
                raise ValueError("非 rejected 决定必须选择 registry_action")
            if not isinstance(self.registry_action, RegistryAction):
                raise ValueError(
                    f"registry_action 必须为 RegistryAction，"
                    f"实际: {type(self.registry_action).__name__}"
                )
            if self.registry_action in (
                RegistryAction.UPDATE_EXISTING,
                RegistryAction.NO_LONGER_APPLICABLE,
            ):
                if self.target_requirement_id is None:
                    raise ValueError(f"{self.registry_action.value} 必须提供 target_requirement_id")
                _validate_uuid(self.target_requirement_id, "target_requirement_id")
        else:
            # rejected 不需要 registry_action
            if self.registry_action is not None:
                raise ValueError("rejected 决定不需要 registry_action")
            if self.target_requirement_id is not None:
                raise ValueError("rejected 决定不需要 target_requirement_id")

        # ── 可选字段裁剪 ──
        if self.clarification_note is not None:
            cn = self.clarification_note.strip()
            if not cn:
                object.__setattr__(self, "clarification_note", None)
            elif len(cn) > 2000:
                raise ValueError(f"clarification_note 最大 2000 chars，实际: {len(cn)}")
            else:
                object.__setattr__(self, "clarification_note", cn)

        if self.rejection_reason is not None:
            rr = self.rejection_reason.strip()
            if not rr:
                object.__setattr__(self, "rejection_reason", None)
            elif len(rr) > 2000:
                raise ValueError(f"rejection_reason 最大 2000 chars，实际: {len(rr)}")
            else:
                object.__setattr__(self, "rejection_reason", rr)

        if self.comment is not None:
            c = self.comment.strip()
            if not c:
                object.__setattr__(self, "comment", None)
            elif len(c) > 2000:
                raise ValueError(f"comment 最大 2000 chars，实际: {len(c)}")
            else:
                object.__setattr__(self, "comment", c)

        if self.actor_id is not None:
            ai = self.actor_id.strip()
            if not ai:
                object.__setattr__(self, "actor_id", None)
            elif len(ai) > 128:
                raise ValueError(f"actor_id 最大 128 chars，实际: {len(ai)}")
            else:
                object.__setattr__(self, "actor_id", ai)

        # datetime timezone check
        if self.decided_at is not None and self.decided_at.tzinfo is None:
            raise ValueError("decided_at 必须为 timezone-aware datetime")
        if self.created_at is not None and self.created_at.tzinfo is None:
            raise ValueError("created_at 必须为 timezone-aware datetime")


def _validate_uuid(value: UUID | None, field_name: str) -> None:
    if value is None:
        raise ValueError(f"{field_name} 必须为 UUID，实际为 None")
    if not isinstance(value, UUID):
        raise ValueError(f"{field_name} 必须为 UUID，实际: {type(value).__name__}")
