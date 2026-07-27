"""ReviewDecision ORM Model。"""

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

_DECISION_VALUES = "'approve','reject'"


class ReviewDecisionRecord(Base):
    __tablename__ = "review_decisions"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    project_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    review_run_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    workflow_execution_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    submission_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    decision: Mapped[str] = mapped_column(String(16), nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    actor_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.current_timestamp(),
    )

    __table_args__ = (
        # decision CHECK
        CheckConstraint(
            f"decision IN ({_DECISION_VALUES})",
            name="review_decision_value_check",
        ),
        # comment CHECK
        CheckConstraint(
            "comment IS NULL OR char_length(comment) BETWEEN 1 AND 2000",
            name="review_decision_comment_length_check",
        ),
        # actor_id CHECK
        CheckConstraint(
            "actor_id IS NULL OR char_length(actor_id) BETWEEN 1 AND 128",
            name="review_decision_actor_length_check",
        ),
        # UNIQUE
        UniqueConstraint("project_id", "id", name="rd_project_id_id_unique"),
        UniqueConstraint(
            "project_id",
            "review_run_id",
            name="review_decision_one_per_run",
        ),
        UniqueConstraint(
            "project_id",
            "review_run_id",
            "submission_id",
            name="review_decision_submission_unique",
        ),
        # FK
        ForeignKeyConstraint(["project_id"], ["projects.id"], name="rd_project_id_fkey"),
        ForeignKeyConstraint(
            ["project_id", "review_run_id"],
            ["review_runs.project_id", "review_runs.id"],
            name="rd_project_review_run_fkey",
        ),
        ForeignKeyConstraint(
            ["project_id", "workflow_execution_id"],
            [
                "review_workflow_executions.project_id",
                "review_workflow_executions.id",
            ],
            name="rd_project_execution_fkey",
        ),
        # indexes
        Index("rd_project_run_idx", "project_id", "review_run_id"),
        Index(
            "rd_project_execution_idx",
            "project_id",
            "workflow_execution_id",
        ),
        Index(
            "rd_submission_idx",
            "project_id",
            "review_run_id",
            "submission_id",
        ),
    )
