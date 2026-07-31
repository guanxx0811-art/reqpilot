"""SessionContextSelection ORM Model。"""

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
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from reqpilot.infrastructure.database.models.base import Base

_RESOURCE_TYPE_VALUES = "'project_document','requirement_version'"
_STATUS_VALUES = "'active','removed'"


class SessionContextSelectionRecord(Base):
    __tablename__ = "session_context_selections"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    session_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    project_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    resource_type: Mapped[str] = mapped_column(String(32), nullable=False)
    resource_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    resource_version_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    display_label: Mapped[str] = mapped_column(
        String(300), nullable=False, default="", server_default=""
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="active", server_default="active"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)

    __table_args__ = (
        CheckConstraint(
            f"resource_type IN ({_RESOURCE_TYPE_VALUES})",
            name="sccs_resource_type_check",
        ),
        CheckConstraint(f"status IN ({_STATUS_VALUES})", name="sccs_status_check"),
        ForeignKeyConstraint(
            ["session_id"], ["brainstorm_sessions.id"], name="sccs_session_id_fkey"
        ),
        ForeignKeyConstraint(
            ["project_id"], ["projects.id"], name="sccs_project_id_fkey"
        ),
        Index(
            "sccs_session_resource_unique",
            "session_id",
            "resource_type",
            "resource_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
        Index("sccs_session_id_idx", "session_id"),
    )
