"""ReviewWorkflowExecution ORM Model。"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    Boolean,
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

_STATUS_VALUES = "'queued','running','awaiting_human','completed','failed'"


class ReviewWorkflowExecutionRecord(Base):
    __tablename__ = "review_workflow_executions"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    project_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    review_run_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    request_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="queued", server_default="queued"
    )

    # execution lease
    processing_token: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    processing_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    worker_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # timestamps
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    awaiting_human_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # error fields（仅 FAILED）
    last_error_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    last_error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    # checkpoint ownership
    checkpoint_generation: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )

    # checkpoint sync
    checkpoint_synchronized: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    checkpoint_synced_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    checkpoint_sync_error_code: Mapped[str | None] = mapped_column(String(100), nullable=True)

    # checkpoint sync lease
    checkpoint_sync_token: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    checkpoint_sync_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    checkpoint_sync_worker_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # audit
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )

    __table_args__ = (
        # status CHECK
        CheckConstraint(
            f"status in ({_STATUS_VALUES})",
            name="rwe_status_check",
        ),
        # attempt_number >= 1
        CheckConstraint(
            "attempt_number >= 1",
            name="rwe_attempt_number_check",
        ),
        # checkpoint_generation >= 0
        CheckConstraint(
            "checkpoint_generation >= 0",
            name="rwe_checkpoint_generation_check",
        ),
        # execution lease coherence
        CheckConstraint(
            "(processing_token IS NULL) = (processing_started_at IS NULL)",
            name="rwe_lease_coherence_check",
        ),
        # 仅 RUNNING 持有 execution lease（三字段）
        CheckConstraint(
            "(status = 'running' AND processing_token IS NOT NULL "
            "AND processing_started_at IS NOT NULL "
            "AND worker_id IS NOT NULL) "
            "OR (status <> 'running' AND processing_token IS NULL "
            "AND processing_started_at IS NULL "
            "AND worker_id IS NULL)",
            name="rwe_lease_status_check",
        ),
        # error 字段仅 FAILED 可持有
        CheckConstraint(
            "(status = 'failed' AND last_error_code IS NOT NULL "
            "AND last_error_message IS NOT NULL) "
            "OR (status <> 'failed' AND last_error_code IS NULL "
            "AND last_error_message IS NULL)",
            name="rwe_error_status_check",
        ),
        CheckConstraint(
            "last_error_code IS NULL OR length(last_error_code) <= 100",
            name="rwe_error_code_length_check",
        ),
        CheckConstraint(
            "last_error_message IS NULL OR length(last_error_message) <= 512",
            name="rwe_error_message_length_check",
        ),
        # COMPLETED 必须有 completed_at
        CheckConstraint(
            "(status = 'completed' AND completed_at IS NOT NULL) "
            "OR (status <> 'completed' AND completed_at IS NULL)",
            name="rwe_completed_at_check",
        ),
        # checkpoint synchronized coherence
        CheckConstraint(
            "("
            "checkpoint_synchronized = true "
            "AND checkpoint_synced_at IS NOT NULL "
            "AND checkpoint_sync_error_code IS NULL"
            ") OR ("
            "checkpoint_synchronized = false "
            "AND checkpoint_synced_at IS NULL"
            ")",
            name="rwe_sync_coherence_check",
        ),
        # checkpoint sync error code 长度
        CheckConstraint(
            "checkpoint_sync_error_code IS NULL OR length(checkpoint_sync_error_code) <= 100",
            name="rwe_sync_error_code_length_check",
        ),
        # checkpoint sync lease coherence
        CheckConstraint(
            "(checkpoint_sync_token IS NULL "
            "AND checkpoint_sync_started_at IS NULL "
            "AND checkpoint_sync_worker_id IS NULL) "
            "OR (checkpoint_sync_token IS NOT NULL "
            "AND checkpoint_sync_started_at IS NOT NULL "
            "AND checkpoint_sync_worker_id IS NOT NULL)",
            name="rwe_sync_lease_coherence_check",
        ),
        # checkpoint sync lease 仅允许在可同步状态且 sync=false 时
        CheckConstraint(
            "(checkpoint_sync_token IS NULL) OR ("
            "status IN ('awaiting_human','completed') "
            "AND checkpoint_synchronized = false"
            ")",
            name="rwe_sync_lease_status_check",
        ),
        # UNIQUE
        UniqueConstraint("project_id", "id", name="rwe_project_id_id_unique"),
        UniqueConstraint("project_id", "request_id", name="rwe_request_id_unique"),
        UniqueConstraint(
            "project_id",
            "review_run_id",
            "attempt_number",
            name="rwe_attempt_number_unique",
        ),
        # FK
        ForeignKeyConstraint(["project_id"], ["projects.id"], name="rwe_project_id_fkey"),
        ForeignKeyConstraint(
            ["project_id", "review_run_id"],
            ["review_runs.project_id", "review_runs.id"],
            name="rwe_project_review_run_fkey",
        ),
        # indexes
        Index("rwe_project_id_idx", "project_id"),
        Index("rwe_review_run_id_idx", "project_id", "review_run_id"),
        Index("rwe_request_id_idx", "project_id", "request_id"),
        Index("rwe_status_idx", "status"),
        # partial unique: one active per review_run
        Index(
            "rwe_one_active_per_run",
            "project_id",
            "review_run_id",
            unique=True,
            postgresql_where=("status IN ('queued','running','awaiting_human')"),
        ),
        # checkpoint sync claim
        Index(
            "rwe_sync_claim_idx",
            "status",
            "checkpoint_synchronized",
            "checkpoint_sync_started_at",
            "updated_at",
            "id",
            postgresql_where=(
                "status IN ('awaiting_human','completed') AND checkpoint_synchronized = false"
            ),
        ),
    )
