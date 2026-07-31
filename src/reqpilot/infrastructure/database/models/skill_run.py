"""SkillRun ORM Model。"""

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
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from reqpilot.infrastructure.database.models.base import Base

_STATUS_VALUES = "'queued','running','succeeded','failed','cancellation_requested','cancelled'"
_RESULT_STATUS_VALUES = "'valid','stale','cancelled'"


class SkillRunRecord(Base):
    __tablename__ = "skill_runs"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    session_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    skill_name: Mapped[str] = mapped_column(String(100), nullable=False)
    skill_version: Mapped[str] = mapped_column(String(50), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(50), nullable=False)
    request_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    generation_intent_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    payload_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="queued", server_default="queued"
    )
    result_status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="valid", server_default="valid"
    )
    model_provider: Mapped[str | None] = mapped_column(String(100), nullable=True)
    model_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    model_params_snapshot: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    retry_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )

    __table_args__ = (
        CheckConstraint(f"status IN ({_STATUS_VALUES})", name="sr_status_check"),
        CheckConstraint(
            f"result_status IN ({_RESULT_STATUS_VALUES})",
            name="sr_result_status_check",
        ),
        ForeignKeyConstraint(
            ["session_id"], ["brainstorm_sessions.id"], name="sr_session_id_fkey"
        ),
        UniqueConstraint("session_id", "request_id", name="sr_request_unique"),
        Index("sr_session_id_idx", "session_id"),
        Index("sr_status_idx", "status"),
        Index("sr_intent_idx", "session_id", "generation_intent_id"),
        Index(
            "sr_one_active_per_session",
            "session_id",
            unique=True,
            postgresql_where=(text("status IN ('queued', 'running')")),
        ),
    )
