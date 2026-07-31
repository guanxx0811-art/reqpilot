"""StructuredConclusionRevision ORM Model。"""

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
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from reqpilot.infrastructure.database.models.base import Base

_CHANGE_SOURCE_VALUES = (
    "'ai_extraction','user_edit','user_confirmation',"
    "'user_discard','clarification_resolution','retry_extraction'"
)
_RESOLUTION_STATUS_VALUES = "'proposed','adopted','rejected'"
_PROPOSED_BY_VALUES = "'ai','user'"


class StructuredConclusionRevisionRecord(Base):
    __tablename__ = "structured_conclusion_revisions"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    item_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    revision_number: Mapped[int] = mapped_column(Integer, nullable=False)
    previous_revision_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    content_snapshot: Mapped[str] = mapped_column(Text, nullable=False)
    status_snapshot: Mapped[str] = mapped_column(String(32), nullable=False)
    source_refs_snapshot: Mapped[object] = mapped_column(
        JSONB, nullable=False, default=lambda: []
    )
    change_source: Mapped[str] = mapped_column(String(32), nullable=False)
    change_reason: Mapped[str] = mapped_column(
        Text, nullable=False, default="", server_default=""
    )
    resolution_status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="proposed", server_default="proposed"
    )
    proposed_by: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
    adopted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    rejected_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    __table_args__ = (
        CheckConstraint(
            f"change_source IN ({_CHANGE_SOURCE_VALUES})",
            name="sccr_change_source_check",
        ),
        CheckConstraint(
            f"resolution_status IN ({_RESOLUTION_STATUS_VALUES})",
            name="sccr_resolution_status_check",
        ),
        CheckConstraint(
            f"proposed_by IN ({_PROPOSED_BY_VALUES})",
            name="sccr_proposed_by_check",
        ),
        CheckConstraint(
            "revision_number >= 1", name="sccr_revision_number_check"
        ),
        ForeignKeyConstraint(
            ["item_id"],
            ["structured_conclusion_items.id"],
            name="sccr_item_fkey",
        ),
        ForeignKeyConstraint(
            ["previous_revision_id"],
            ["structured_conclusion_revisions.id"],
            name="sccr_previous_revision_fkey",
        ),
        UniqueConstraint(
            "item_id", "revision_number", name="sccr_item_revision_unique"
        ),
        Index("sccr_item_id_idx", "item_id"),
        Index("sccr_item_revision_idx", "item_id", "revision_number"),
    )
