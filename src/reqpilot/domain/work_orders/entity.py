"""WorkOrder 领域实体。

规则：
- 创建时默认 DOCUMENT_PREPARATION + DRAFT。
- family_id 创建时自动生成，同一版本族复用。
- workflow_version 族内从 1 开始递增。
- 同一版本族最多一个未完成版本（DB partial unique index 保证）。
- source_work_order_id 仅在重新评审时填写。
- current_review_run_id 在提交 AI 评审后赋值（10A-2）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

from reqpilot.domain.enums import WorkOrderPhase, WorkOrderStatus


def _warn_bool_int(field_name: str) -> str:
    return f"{field_name} 不允许 bool"


@dataclass(slots=True)
class WorkOrder:
    """一次需求输入或需求变更批次。

    创建时 family_id 由调用方通过 uuid4() 生成。
    workflow_version 由 Repository.get_next_workflow_version() 提供。
    """

    project_id: UUID
    name: str
    original_requirement: str

    id: UUID = field(default_factory=uuid4)
    family_id: UUID = field(default_factory=uuid4)
    workflow_version: int = 1
    user_business_version: str | None = None
    background: str | None = None
    ai_review_goal: str | None = None

    phase: WorkOrderPhase = WorkOrderPhase.DOCUMENT_PREPARATION
    status: WorkOrderStatus = WorkOrderStatus.DRAFT

    source_work_order_id: UUID | None = None
    current_review_run_id: UUID | None = None
    row_version: int = 1

    created_at: datetime | None = None
    updated_at: datetime | None = None

    def __post_init__(self) -> None:
        # ── 必填 UUID ──
        if not isinstance(self.project_id, UUID):
            raise ValueError("project_id 必须为 UUID")
        if not isinstance(self.id, UUID):
            raise ValueError("id 必须为 UUID")
        if not isinstance(self.family_id, UUID):
            raise ValueError("family_id 必须为 UUID")

        # ── name ──
        if not isinstance(self.name, str):
            raise ValueError("name 必须为 str")
        name = self.name.strip()
        if not name:
            raise ValueError("name 不能为空白")
        if len(name) > 200:
            raise ValueError(f"name 最大 200 chars，实际: {len(name)}")
        object.__setattr__(self, "name", name)

        # ── original_requirement ──
        if not isinstance(self.original_requirement, str):
            raise ValueError("original_requirement 必须为 str")
        req = self.original_requirement.strip()
        if not req:
            raise ValueError("original_requirement 不能为空白")
        object.__setattr__(self, "original_requirement", req)

        # ── workflow_version ──
        if isinstance(self.workflow_version, bool):
            raise ValueError(_warn_bool_int("workflow_version"))
        if not isinstance(self.workflow_version, int):
            raise ValueError("workflow_version 必须为 int")
        if self.workflow_version < 1:
            raise ValueError(f"workflow_version 必须 >= 1，实际: {self.workflow_version}")

        # ── user_business_version ──
        if self.user_business_version is not None:
            if not isinstance(self.user_business_version, str):
                raise ValueError("user_business_version 必须为 str 或 None")
            ubv = self.user_business_version.strip()
            if not ubv:
                object.__setattr__(self, "user_business_version", None)
            else:
                if len(ubv) > 100:
                    raise ValueError(f"user_business_version 最大 100 chars，实际: {len(ubv)}")
                object.__setattr__(self, "user_business_version", ubv)

        # ── background ──
        if self.background is not None:
            if not isinstance(self.background, str):
                raise ValueError("background 必须为 str 或 None")
            bg = self.background.strip()
            if not bg:
                object.__setattr__(self, "background", None)

        # ── ai_review_goal ──
        if self.ai_review_goal is not None:
            if not isinstance(self.ai_review_goal, str):
                raise ValueError("ai_review_goal 必须为 str 或 None")
            goal = self.ai_review_goal.strip()
            if not goal:
                object.__setattr__(self, "ai_review_goal", None)

        # ── phase ──
        if not isinstance(self.phase, WorkOrderPhase):
            raise ValueError(f"phase 必须为 WorkOrderPhase，实际: {type(self.phase).__name__}")

        # ── status ──
        if not isinstance(self.status, WorkOrderStatus):
            raise ValueError(f"status 必须为 WorkOrderStatus，实际: {type(self.status).__name__}")

        # ── source_work_order_id ──
        if self.source_work_order_id is not None:
            if not isinstance(self.source_work_order_id, UUID):
                raise ValueError("source_work_order_id 必须为 UUID 或 None")

        # ── current_review_run_id ──
        if self.current_review_run_id is not None:
            if not isinstance(self.current_review_run_id, UUID):
                raise ValueError("current_review_run_id 必须为 UUID 或 None")
