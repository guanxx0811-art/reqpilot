"""WorkOrderStorySnapshot 领域实体。"""

from __future__ import annotations

from datetime import UTC, datetime
from hashlib import sha256
from json import dumps
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field

# ── Snapshot Payload Pydantic Schemas ──


class StorySnapshotPayload(BaseModel):
    """不可变 Story 快照内容——创建时从 adopted version 提取。"""

    model_config = ConfigDict(extra="forbid")

    title: str
    user_role: str
    goal: str
    business_value: str
    description: str
    acceptance_criteria: list[str]
    business_rules: list[str]
    assumptions: list[str]
    dependencies: list[str]
    risks: list[str]
    priority: str | None = None
    contains_assumptions: bool
    story_status: str
    version_number: int
    change_source: str


class SourceRefSnapshotItem(BaseModel):
    """单条来源快照——仅保留展示安全数据。"""

    model_config = ConfigDict(extra="forbid")

    field_name: str
    source_type: str
    source_id: UUID
    source_version_id: UUID | None = None
    display_label: str = ""
    locator: str | None = None
    is_inference: bool = False
    was_unavailable: bool = False


class SourceRefsSnapshot(BaseModel):
    """字段级来源快照集合。"""

    model_config = ConfigDict(extra="forbid")

    items: list[SourceRefSnapshotItem] = Field(default_factory=list)
    snapshot_generated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


# ── WorkOrderStorySnapshot 领域实体 ──


class WorkOrderStorySnapshot:
    """WorkOrder 中一条 Story 的不可变快照。

    仅通过 repository 创建，不提供 mutate 方法。
    """

    def __init__(
        self,
        *,
        work_order_id: UUID,
        story_id: UUID,
        story_version_id: UUID,
        story_number: int,
        snapshot_payload: StorySnapshotPayload,
        source_refs_snapshot: SourceRefsSnapshot,
        request_id: UUID | None = None,
        request_payload_fingerprint: str | None = None,
        created_by: UUID | None = None,
        id: UUID | None = None,
        snapshot_schema_version: int = 1,
        created_at: datetime | None = None,
    ) -> None:
        self.id = id or uuid4()
        self.work_order_id = work_order_id
        self.story_id = story_id
        self.story_version_id = story_version_id
        self.story_number = story_number
        self.snapshot_schema_version = snapshot_schema_version
        self.snapshot_payload = snapshot_payload
        self.source_refs_snapshot = source_refs_snapshot
        self.snapshot_checksum = _compute_checksum(snapshot_payload, source_refs_snapshot)
        self.request_id = request_id
        self.request_payload_fingerprint = request_payload_fingerprint
        self.created_at = created_at
        self.created_by = created_by

    def __repr__(self) -> str:
        return (
            f"WorkOrderStorySnapshot(id={self.id}, "
            f"work_order_id={self.work_order_id}, "
            f"story_id={self.story_id}, "
            f"story_number={self.story_number})"
        )


# ── Checksum ──


def _compute_checksum(
    payload: StorySnapshotPayload,
    source_refs: SourceRefsSnapshot,
) -> str:
    """计算 snapshot 内容的 SHA256 checksum——canonical JSON，key 排序，无空格。"""
    payload_json = _canonical_json(payload.model_dump(mode="json"))
    refs_json = _canonical_json(source_refs.model_dump(mode="json"))
    combined = f"{payload_json}\n{refs_json}"
    return sha256(combined.encode("utf-8")).hexdigest()


def _canonical_json(obj: object) -> str:
    return dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
