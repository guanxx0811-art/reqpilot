"""会话上下文选择领域实体。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

from reqpilot.domain.enums import ContextResourceType, ContextSelectionStatus


@dataclass(slots=True)
class SessionContextSelection:
    """会话默认上下文选择——记录用户选择的具体项目资源。"""

    session_id: UUID
    project_id: UUID
    resource_type: ContextResourceType
    resource_id: UUID

    id: UUID = field(default_factory=uuid4)
    resource_version_id: UUID | None = None
    display_label: str = ""
    status: ContextSelectionStatus = ContextSelectionStatus.ACTIVE
    created_at: datetime | None = None
    removed_at: datetime | None = None
    created_by: UUID | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.id, UUID):
            raise ValueError("id 必须为 UUID")
        if not isinstance(self.session_id, UUID):
            raise ValueError("session_id 必须为 UUID")
        if not isinstance(self.project_id, UUID):
            raise ValueError("project_id 必须为 UUID")
        if not isinstance(self.resource_type, ContextResourceType):
            raise ValueError(
                f"resource_type 必须为 ContextResourceType，"
                f"实际: {type(self.resource_type).__name__}"
            )
        if not isinstance(self.resource_id, UUID):
            raise ValueError("resource_id 必须为 UUID")
        if self.resource_version_id is not None and not isinstance(
            self.resource_version_id, UUID
        ):
            raise ValueError("resource_version_id 必须为 UUID 或 None")
        if not isinstance(self.display_label, str):
            raise ValueError("display_label 必须为 str")
        if len(self.display_label) > 300:
            raise ValueError(f"display_label 最大 300 chars，实际: {len(self.display_label)}")
        if not isinstance(self.status, ContextSelectionStatus):
            raise ValueError(
                f"status 必须为 ContextSelectionStatus，实际: {type(self.status).__name__}"
            )
