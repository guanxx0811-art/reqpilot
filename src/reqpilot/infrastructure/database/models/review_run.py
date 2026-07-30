"""ReviewRun ORM Model。"""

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


class ReviewRunRecord(Base):
    __tablename__ = "review_runs"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    project_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    work_order_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    review_goal: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pending", server_default="pending"
    )
    processing_token: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    processing_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )

    __table_args__ = (
        CheckConstraint(
            "status in ('pending','running','awaiting_review','completed','failed')",
            name="review_runs_status_check",
        ),
        # lease 一致性
        CheckConstraint(
            "(processing_token IS NULL) = (processing_started_at IS NULL)",
            name="review_runs_lease_coherence_check",
        ),
        # 只有 RUNNING 持有 lease
        CheckConstraint(
            "(status = 'running' AND processing_token IS NOT NULL"
            " AND processing_started_at IS NOT NULL)"
            " OR (status <> 'running' AND processing_token IS NULL"
            " AND processing_started_at IS NULL)",
            name="review_runs_lease_status_check",
        ),
        # COMPLETED 必须有 completed_at
        CheckConstraint(
            "(status = 'completed' AND completed_at IS NOT NULL) "
            "OR (status <> 'completed' AND completed_at IS NULL)",
            name="review_runs_completed_at_check",
        ),
        # FAILED 必须同时有 error_code + error_message，非 FAILED 两者都 NULL
        CheckConstraint(
            "(status = 'failed' AND error_code IS NOT NULL AND error_message IS NOT NULL) "
            "OR (status <> 'failed' AND error_code IS NULL AND error_message IS NULL)",
            name="review_runs_error_status_check",
        ),
        CheckConstraint(
            "error_code IS NULL OR length(error_code) <= 100",
            name="review_runs_error_code_length_check",
        ),
        CheckConstraint(
            "error_message IS NULL OR length(error_message) <= 512",
            name="review_runs_error_message_length_check",
        ),
        UniqueConstraint("project_id", "id", name="review_runs_project_id_id_unique"),
        ForeignKeyConstraint(["project_id"], ["projects.id"], name="review_runs_project_id_fkey"),
        Index("review_runs_project_id_idx", "project_id"),
    )
