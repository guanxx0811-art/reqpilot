"""BrainstormMessage ORM Model。"""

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
from sqlalchemy.orm import Mapped, mapped_column

from reqpilot.infrastructure.database.models.base import Base

_ROLE_VALUES = "'user','assistant','system'"


class BrainstormMessageRecord(Base):
    __tablename__ = "brainstorm_messages"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    session_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    request_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    payload_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )

    __table_args__ = (
        CheckConstraint(f"role IN ({_ROLE_VALUES})", name="bm_role_check"),
        ForeignKeyConstraint(
            ["session_id"], ["brainstorm_sessions.id"], name="bm_session_id_fkey"
        ),
        UniqueConstraint("session_id", "sequence", name="bm_session_sequence_unique"),
        UniqueConstraint("session_id", "request_id", name="bm_request_unique"),
        Index("bm_session_id_idx", "session_id"),
    )
