"""WorkOrderStorySnapshot ORM Model。"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from reqpilot.infrastructure.database.models.base import Base


class WorkOrderStorySnapshotRecord(Base):
    __tablename__ = "work_order_story_snapshots"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    work_order_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    story_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    story_version_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    story_number: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot_schema_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )
    snapshot_payload: Mapped[object] = mapped_column(JSONB, nullable=False)
    source_refs_snapshot: Mapped[object] = mapped_column(
        JSONB, nullable=False, default=lambda: {}, server_default="{}"
    )
    snapshot_checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    request_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    request_payload_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
    created_by: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)

    __table_args__ = (
        CheckConstraint("story_number >= 1", name="woss_story_number_check"),
        CheckConstraint("snapshot_schema_version >= 1", name="woss_schema_version_check"),
        UniqueConstraint("work_order_id", "story_id", name="woss_work_order_story_unique"),
        ForeignKeyConstraint(["work_order_id"], ["work_orders.id"], name="woss_work_order_id_fkey"),
        ForeignKeyConstraint(["story_id"], ["user_stories.id"], name="woss_story_id_fkey"),
        ForeignKeyConstraint(
            ["story_version_id"],
            ["user_story_versions.id"],
            name="woss_story_version_id_fkey",
        ),
        Index("woss_work_order_id_idx", "work_order_id"),
        Index("woss_story_id_idx", "story_id"),
        Index("woss_request_id_idx", "request_id"),
    )
