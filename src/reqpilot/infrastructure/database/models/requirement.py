"""Requirement ORM Model。"""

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
from sqlalchemy.orm import Mapped, mapped_column

from reqpilot.infrastructure.database.models.base import Base


class RequirementRecord(Base):
    __tablename__ = "requirements"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    project_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    created_by_review_run_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    origin_key: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="draft", server_default="draft"
    )
    current_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        CheckConstraint("current_version >= 1", name="requirements_current_version_check"),
        CheckConstraint(
            "status in ("
            "'draft','needs_clarification','confirmed',"
            "'rejected','superseded','implemented'"
            ")",
            name="requirements_status_check",
        ),
        UniqueConstraint("project_id", "id", name="requirements_project_id_id_unique"),
        UniqueConstraint(
            "project_id",
            "created_by_review_run_id",
            "origin_key",
            name="requirements_origin_key_unique",
        ),
        ForeignKeyConstraint(["project_id"], ["projects.id"], name="requirements_project_id_fkey"),
        ForeignKeyConstraint(
            ["project_id", "created_by_review_run_id"],
            ["review_runs.project_id", "review_runs.id"],
            name="requirements_created_by_review_run_fkey",
        ),
        Index("requirements_project_id_idx", "project_id"),
    )
