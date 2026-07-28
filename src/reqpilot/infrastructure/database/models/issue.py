"""Issue ORM Model。"""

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

_ISSUE_CATEGORIES = (
    "'direct_conflict','version_conflict','permission_conflict',"
    "'data_privacy_conflict','ambiguity','missing_exception',"
    "'missing_acceptance_criteria','insufficient_evidence',"
    "'prompt_injection_risk'"
)
_SEVERITY_VALUES = "'low','medium','high','critical'"
_STATUS_VALUES = "'open','resolved','dismissed'"


class IssueRecord(Base):
    __tablename__ = "issues"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    project_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    review_run_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="open", server_default="open"
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    origin_key: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )

    __table_args__ = (
        CheckConstraint(
            f"category IN ({_ISSUE_CATEGORIES})",
            name="issues_category_check",
        ),
        CheckConstraint(
            f"severity IN ({_SEVERITY_VALUES})",
            name="issues_severity_check",
        ),
        CheckConstraint(
            f"status IN ({_STATUS_VALUES})",
            name="issues_status_check",
        ),
        CheckConstraint(
            "char_length(title) BETWEEN 1 AND 200",
            name="issues_title_length_check",
        ),
        CheckConstraint(
            "char_length(description) BETWEEN 1 AND 4000",
            name="issues_description_length_check",
        ),
        CheckConstraint(
            "char_length(origin_key) BETWEEN 1 AND 128",
            name="issues_origin_key_length_check",
        ),
        UniqueConstraint("project_id", "id", name="issues_project_id_id_unique"),
        UniqueConstraint(
            "project_id",
            "review_run_id",
            "origin_key",
            name="issues_project_run_origin_key_unique",
        ),
        ForeignKeyConstraint(["project_id"], ["projects.id"], name="issues_project_id_fkey"),
        ForeignKeyConstraint(
            ["project_id", "review_run_id"],
            ["review_runs.project_id", "review_runs.id"],
            name="issues_project_review_run_fkey",
        ),
        Index("issues_project_run_idx", "project_id", "review_run_id"),
        Index("issues_origin_key_idx", "project_id", "review_run_id", "origin_key"),
    )
