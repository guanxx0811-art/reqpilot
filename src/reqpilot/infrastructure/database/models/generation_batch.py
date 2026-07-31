"""GenerationBatch ORM Model。"""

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
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from reqpilot.infrastructure.database.models.base import Base

_GENERATION_KIND_VALUES = "'initial','regenerate_all','regenerate_selected'"
_STATUS_VALUES = "'completed'"


class GenerationBatchRecord(Base):
    __tablename__ = "generation_batches"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    session_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    project_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    skill_run_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    request_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    generation_intent_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    batch_number: Mapped[int] = mapped_column(Integer, nullable=False)
    generation_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    source_conclusion_snapshot: Mapped[object] = mapped_column(
        JSONB, nullable=False, default=lambda: []
    )
    unresolved_summary: Mapped[object] = mapped_column(JSONB, nullable=False, default=lambda: {})
    assumptions_acknowledged: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="completed", server_default="completed"
    )
    story_count: Mapped[int] = mapped_column(Integer, nullable=False)
    payload_fingerprint: Mapped[str] = mapped_column(
        String(64), nullable=False, default="", server_default=""
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
    created_by: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)

    __table_args__ = (
        CheckConstraint(
            f"generation_kind IN ({_GENERATION_KIND_VALUES})",
            name="gb_generation_kind_check",
        ),
        CheckConstraint(f"status IN ({_STATUS_VALUES})", name="gb_status_check"),
        CheckConstraint("batch_number >= 1", name="gb_batch_number_check"),
        CheckConstraint("story_count >= 1", name="gb_story_count_check"),
        ForeignKeyConstraint(["session_id"], ["brainstorm_sessions.id"], name="gb_session_id_fkey"),
        ForeignKeyConstraint(["skill_run_id"], ["skill_runs.id"], name="gb_skill_run_id_fkey"),
        ForeignKeyConstraint(["project_id"], ["projects.id"], name="gb_project_id_fkey"),
        UniqueConstraint("session_id", "batch_number", name="gb_session_batch_unique"),
        Index("gb_request_id_idx", "request_id"),
        Index("gb_session_id_idx", "session_id"),
    )
