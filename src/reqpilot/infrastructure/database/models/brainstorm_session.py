"""BrainstormSession ORM Model。"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    String,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from reqpilot.infrastructure.database.models.base import Base

_MODE_VALUES = "'exploratory','project_bound'"
_STATUS_VALUES = "'active','archived'"


class BrainstormSessionRecord(Base):
    __tablename__ = "brainstorm_sessions"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    project_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    mode: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="active", server_default="active"
    )
    title: Mapped[str] = mapped_column(
        String(300), nullable=False, default="", server_default=""
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )

    __table_args__ = (
        CheckConstraint(f"mode IN ({_MODE_VALUES})", name="bs_mode_check"),
        CheckConstraint(f"status IN ({_STATUS_VALUES})", name="bs_status_check"),
        ForeignKeyConstraint(["project_id"], ["projects.id"], name="bs_project_id_fkey"),
        Index("bs_project_id_idx", "project_id"),
        Index("bs_status_idx", "status"),
    )
