"""WorkOrderReviewSubmission ORM Model。"""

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

_SUBMISSION_TYPE_VALUES = "'save_decisions','complete_review'"


class WorkOrderReviewSubmissionRecord(Base):
    __tablename__ = "work_order_review_submissions"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    project_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    work_order_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    review_run_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    submission_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    submission_type: Mapped[str] = mapped_column(String(32), nullable=False)
    payload_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    decisions_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    actor_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        CheckConstraint(
            f"submission_type IN ({_SUBMISSION_TYPE_VALUES})",
            name="wos_submission_type_check",
        ),
        CheckConstraint(
            "actor_id IS NULL OR char_length(actor_id) BETWEEN 1 AND 128",
            name="wos_actor_id_length_check",
        ),
        UniqueConstraint(
            "project_id",
            "work_order_id",
            "review_run_id",
            "submission_id",
            name="wos_submission_unique",
        ),
        ForeignKeyConstraint(["project_id"], ["projects.id"], name="wos_project_id_fkey"),
        ForeignKeyConstraint(["work_order_id"], ["work_orders.id"], name="wos_work_order_fkey"),
        ForeignKeyConstraint(
            ["project_id", "review_run_id"],
            ["review_runs.project_id", "review_runs.id"],
            name="wos_review_run_fkey",
        ),
        Index("wos_work_order_idx", "project_id", "work_order_id"),
        Index("wos_submission_idx", "project_id", "work_order_id", "submission_id"),
    )
