"""ModelCall ORM Model——脱敏观测记录，不加入业务结果事务。"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Index,
    Integer,
    String,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from reqpilot.infrastructure.database.models.base import Base

_STATUS_VALUES = "'succeeded','failed'"


class ModelCallRecord(Base):
    __tablename__ = "model_calls"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    project_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    review_run_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    workflow_execution_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    model_role: Mapped[str] = mapped_column(String(32), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(64), nullable=False)
    operation: Mapped[str] = mapped_column(String(128), nullable=False)
    prompt_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completion_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    schema_valid: Mapped[bool] = mapped_column(nullable=False)
    error_type: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )

    __table_args__ = (
        CheckConstraint(
            f"status IN ({_STATUS_VALUES})",
            name="model_calls_status_check",
        ),
        CheckConstraint(
            "prompt_tokens IS NULL OR prompt_tokens >= 0",
            name="model_calls_prompt_tokens_check",
        ),
        CheckConstraint(
            "completion_tokens IS NULL OR completion_tokens >= 0",
            name="model_calls_completion_tokens_check",
        ),
        CheckConstraint(
            "total_tokens IS NULL OR total_tokens >= 0",
            name="model_calls_total_tokens_check",
        ),
        CheckConstraint(
            "latency_ms >= 0",
            name="model_calls_latency_check",
        ),
        CheckConstraint(
            "(status = 'succeeded' AND error_type IS NULL) "
            "OR (status = 'failed' AND error_type IS NOT NULL)",
            name="model_calls_status_error_consistency_check",
        ),
        Index("model_calls_project_idx", "project_id"),
        Index("model_calls_review_run_idx", "review_run_id"),
        Index("model_calls_workflow_execution_idx", "workflow_execution_id"),
        Index("model_calls_created_at_idx", "created_at"),
    )
