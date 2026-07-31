"""结构化结论领域实体——StructuredConclusionItem 与 StructuredConclusionRevision。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

from reqpilot.domain.brainstorm.source_ref_schemas import SourceRef
from reqpilot.domain.enums import (
    ChangeSource,
    ConclusionCategory,
    ConclusionItemStatus,
    ConclusionRevisionStatus,
)


@dataclass(slots=True)
class StructuredConclusionItem:
    """当前有效的结构化结论条目。

    current_revision_number=0 表示尚未创建任何 revision。
    row_version 用于乐观并发控制。
    discarded_at 非 None 表示已废弃（软删除）。
    """

    session_id: UUID
    category: ConclusionCategory
    content: str

    id: UUID = field(default_factory=uuid4)
    status: ConclusionItemStatus = ConclusionItemStatus.AI_SUGGESTED
    source_refs: list[SourceRef] = field(default_factory=list)
    assumptions_marker: bool = False
    current_revision_number: int = 0
    row_version: int = 0
    sort_order: int = 0
    created_at: datetime | None = None
    updated_at: datetime | None = None
    discarded_at: datetime | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.id, UUID):
            raise ValueError("id 必须为 UUID")
        if not isinstance(self.session_id, UUID):
            raise ValueError("session_id 必须为 UUID")
        if not isinstance(self.category, ConclusionCategory):
            raise ValueError(
                f"category 必须为 ConclusionCategory，实际: {type(self.category).__name__}"
            )
        if not isinstance(self.content, str) or not self.content.strip():
            raise ValueError("content 不能为空白")
        if not isinstance(self.status, ConclusionItemStatus):
            raise ValueError(
                f"status 必须为 ConclusionItemStatus，实际: {type(self.status).__name__}"
            )
        if isinstance(self.current_revision_number, bool):
            raise ValueError("current_revision_number 不允许 bool")
        if not isinstance(self.current_revision_number, int) or self.current_revision_number < 0:
            raise ValueError(
                f"current_revision_number 不能为负数，实际: {self.current_revision_number}"
            )
        if isinstance(self.row_version, bool):
            raise ValueError("row_version 不允许 bool")
        if not isinstance(self.row_version, int) or self.row_version < 0:
            raise ValueError(f"row_version 不能为负数，实际: {self.row_version}")
        if isinstance(self.sort_order, bool):
            raise ValueError("sort_order 不允许 bool")
        if not isinstance(self.sort_order, int):
            raise ValueError("sort_order 必须为 int")
        if self.created_at is not None and not isinstance(self.created_at, datetime):
            raise ValueError("created_at 必须为 datetime 或 None")
        if self.updated_at is not None and not isinstance(self.updated_at, datetime):
            raise ValueError("updated_at 必须为 datetime 或 None")
        if self.discarded_at is not None and not isinstance(self.discarded_at, datetime):
            raise ValueError("discarded_at 必须为 datetime 或 None")


@dataclass(slots=True)
class StructuredConclusionRevision:
    """结构化结论的不可变修订记录。

    revision_number >= 1。
    previous_revision_id=NULL 表示首个修订。
    resolution_status: proposed → adopted 或 proposed → rejected。
    """

    item_id: UUID
    revision_number: int
    content_snapshot: str
    status_snapshot: ConclusionItemStatus
    change_source: ChangeSource
    proposed_by: str  # 'ai' | 'user'

    id: UUID = field(default_factory=uuid4)
    source_refs_snapshot: list[SourceRef] = field(default_factory=list)
    change_reason: str = ""
    previous_revision_id: UUID | None = None
    resolution_status: ConclusionRevisionStatus = ConclusionRevisionStatus.PROPOSED
    created_at: datetime | None = None
    adopted_at: datetime | None = None
    rejected_at: datetime | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.id, UUID):
            raise ValueError("id 必须为 UUID")
        if not isinstance(self.item_id, UUID):
            raise ValueError("item_id 必须为 UUID")
        if isinstance(self.revision_number, bool):
            raise ValueError("revision_number 不允许 bool")
        if not isinstance(self.revision_number, int) or self.revision_number < 1:
            raise ValueError(f"revision_number 必须 >= 1，实际: {self.revision_number}")
        if not isinstance(self.content_snapshot, str) or not self.content_snapshot.strip():
            raise ValueError("content_snapshot 不能为空白")
        if not isinstance(self.status_snapshot, ConclusionItemStatus):
            raise ValueError(
                f"status_snapshot 必须为 ConclusionItemStatus，"
                f"实际: {type(self.status_snapshot).__name__}"
            )
        if not isinstance(self.change_source, ChangeSource):
            raise ValueError(
                f"change_source 必须为 ChangeSource，实际: {type(self.change_source).__name__}"
            )
        if self.proposed_by not in ("ai", "user"):
            raise ValueError(f"proposed_by 必须为 'ai' 或 'user'，实际: {self.proposed_by}")
        if self.previous_revision_id is not None and not isinstance(
            self.previous_revision_id, UUID
        ):
            raise ValueError("previous_revision_id 必须为 UUID 或 None")
        if not isinstance(self.resolution_status, ConclusionRevisionStatus):
            raise ValueError(
                f"resolution_status 必须为 ConclusionRevisionStatus，"
                f"实际: {type(self.resolution_status).__name__}"
            )
        if self.created_at is not None and not isinstance(self.created_at, datetime):
            raise ValueError("created_at 必须为 datetime 或 None")
        if self.adopted_at is not None and not isinstance(self.adopted_at, datetime):
            raise ValueError("adopted_at 必须为 datetime 或 None")
        if self.rejected_at is not None and not isinstance(self.rejected_at, datetime):
            raise ValueError("rejected_at 必须为 datetime 或 None")
