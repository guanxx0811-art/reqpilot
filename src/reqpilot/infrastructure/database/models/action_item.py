"""ActionItem ORM Model。"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from reqpilot.infrastructure.database.models.base import Base

_STATUS_VALUES = "'open','completed','dismissed'"


class ActionItemRecord(Base):
    __tablename__ = "action_items"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    project_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    review_run_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    origin_key: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="open", server_default="open"
    )
    source_issue_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    source_analysis_decision_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )

    __table_args__ = (
        CheckConstraint(
            f"status IN ({_STATUS_VALUES})",
            name="action_items_status_check",
        ),
        CheckConstraint(
            "char_length(description) BETWEEN 1 AND 2000",
            name="action_items_description_length_check",
        ),
        CheckConstraint(
            "char_length(origin_key) BETWEEN 1 AND 128",
            name="action_items_origin_key_length_check",
        ),
        CheckConstraint(
            "source_issue_id IS NOT NULL OR source_analysis_decision_id IS NOT NULL",
            name="action_items_source_check",
        ),
        UniqueConstraint("project_id", "id", name="action_items_project_id_id_unique"),
        UniqueConstraint(
            "project_id",
            "review_run_id",
            "origin_key",
            name="action_items_project_run_origin_key_unique",
        ),
        ForeignKeyConstraint(["project_id"], ["projects.id"], name="action_items_project_id_fkey"),
        ForeignKeyConstraint(
            ["project_id", "review_run_id"],
            ["review_runs.project_id", "review_runs.id"],
            name="action_items_project_review_run_fkey",
        ),
        ForeignKeyConstraint(
            ["project_id", "source_issue_id"],
            ["issues.project_id", "issues.id"],
            name="action_items_source_issue_fkey",
        ),
        ForeignKeyConstraint(
            ["project_id", "source_analysis_decision_id"],
            ["analysis_decisions.project_id", "analysis_decisions.id"],
            name="action_items_source_decision_fkey",
        ),
        Index("action_items_project_run_idx", "project_id", "review_run_id"),
    )
