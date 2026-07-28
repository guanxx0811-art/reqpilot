"""ActionItem 领域实体——从 Issue 或 AnalysisDecision 派生的可执行任务。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID, uuid4

from reqpilot.domain.enums import ActionItemStatus
from reqpilot.domain.issues.entity import _assert_timezone_aware

_ORIGIN_KEY_PATTERN = re.compile(r"^[a-zA-Z0-9_:][a-zA-Z0-9_\-:]{0,127}$")
_ORIGIN_KEY_MAX_LEN = 128
_DESCRIPTION_MAX_LEN = 2000


def _validate_origin_key(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("origin_key 不能为空")
    key = value.strip()
    if len(key) > _ORIGIN_KEY_MAX_LEN:
        raise ValueError(f"origin_key 最大 {_ORIGIN_KEY_MAX_LEN} chars，实际: {len(key)}")
    if not _ORIGIN_KEY_PATTERN.fullmatch(key):
        raise ValueError(f"origin_key 只允许 ASCII 字母、数字、下划线、连字符和冒号，实际: {key!r}")
    return key


@dataclass(frozen=True, slots=True)
class ActionItem:
    """从 Issue 或 AnalysisDecision 派生的可执行任务。

    - source_issue_id 与 source_analysis_decision_id 至少一个非 None。
    - status: OPEN → COMPLETED | DISMISSED（终态）。
    - 本批不提供 assignee、deadline、priority 或人工编辑 API。
    """

    project_id: UUID
    review_run_id: UUID
    origin_key: str
    description: str
    id: UUID = field(default_factory=uuid4)
    status: ActionItemStatus = ActionItemStatus.OPEN
    source_issue_id: UUID | None = None
    source_analysis_decision_id: UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.project_id, UUID):
            raise ValueError("project_id 必须为 UUID")
        if not isinstance(self.review_run_id, UUID):
            raise ValueError("review_run_id 必须为 UUID")
        if not isinstance(self.id, UUID):
            raise ValueError("id 必须为 UUID")
        if not isinstance(self.status, ActionItemStatus):
            raise ValueError(f"status 必须为 ActionItemStatus，实际: {type(self.status).__name__}")

        # description
        if not isinstance(self.description, str) or not self.description.strip():
            raise ValueError("description 不能为空白")
        desc = self.description.strip()
        if len(desc) > _DESCRIPTION_MAX_LEN:
            raise ValueError(f"description 最大 {_DESCRIPTION_MAX_LEN} chars，实际: {len(desc)}")
        object.__setattr__(self, "description", desc)

        # origin_key
        object.__setattr__(self, "origin_key", _validate_origin_key(self.origin_key))

        # source: at least one non-None
        if self.source_issue_id is None and self.source_analysis_decision_id is None:
            raise ValueError("source_issue_id 与 source_analysis_decision_id 至少一个非 None")
        if self.source_issue_id is not None and not isinstance(self.source_issue_id, UUID):
            raise ValueError("source_issue_id 必须为 UUID 或 None")
        if self.source_analysis_decision_id is not None and not isinstance(
            self.source_analysis_decision_id, UUID
        ):
            raise ValueError("source_analysis_decision_id 必须为 UUID 或 None")

        # timezone
        _assert_timezone_aware(self.created_at, "created_at")
        _assert_timezone_aware(self.updated_at, "updated_at")

    # -- 状态转换 --

    def complete(self) -> ActionItem:
        """OPEN → COMPLETED。"""
        if self.status is not ActionItemStatus.OPEN:
            raise ValueError(f"仅 OPEN 可 complete，当前: {self.status.value}")
        object.__setattr__(self, "status", ActionItemStatus.COMPLETED)
        object.__setattr__(self, "updated_at", datetime.now(UTC))
        return self

    def dismiss(self) -> ActionItem:
        """OPEN → DISMISSED。"""
        if self.status is not ActionItemStatus.OPEN:
            raise ValueError(f"仅 OPEN 可 dismiss，当前: {self.status.value}")
        object.__setattr__(self, "status", ActionItemStatus.DISMISSED)
        object.__setattr__(self, "updated_at", datetime.now(UTC))
        return self
