"""StructuredConclusionItem ORM Model。"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from reqpilot.infrastructure.database.models.base import Base

_CATEGORY_VALUES = (
    "'user_role','user_goal','business_value','scenario',"
    "'in_scope','out_of_scope','business_rule','exception_path',"
    "'constraint','dependency','risk','assumption',"
    "'clarification_question','discussion_conclusion','story_readiness'"
)
_STATUS_VALUES = "'confirmed','ai_suggested','needs_clarification'"


class StructuredConclusionItemRecord(Base):
    __tablename__ = "structured_conclusion_items"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    session_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="ai_suggested", server_default="ai_suggested"
    )
    source_refs: Mapped[object] = mapped_column(
        JSONB, nullable=False, default=lambda: []
    )
    assumptions_marker: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    current_revision_number: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    row_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    sort_order: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
    discarded_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    __table_args__ = (
        CheckConstraint(
            f"category IN ({_CATEGORY_VALUES})", name="scci_category_check"
        ),
        CheckConstraint(
            f"status IN ({_STATUS_VALUES})", name="scci_status_check"
        ),
        ForeignKeyConstraint(
            ["session_id"], ["brainstorm_sessions.id"], name="scci_session_id_fkey"
        ),
        Index("scci_session_id_idx", "session_id"),
        Index("scci_category_idx", "category"),
        Index("scci_row_version_idx", "id", "row_version"),
    )
