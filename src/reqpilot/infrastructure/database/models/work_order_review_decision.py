"""WorkOrderReviewDecision ORM Model。"""

from __future__ import annotations

from datetime import datetime
from typing import Any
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
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from reqpilot.infrastructure.database.models.base import Base

_DECISION_VALUES = "'confirmed','confirmed_after_edit','clarification_required','rejected'"
_REGISTRY_ACTION_VALUES = "'create_new','update_existing','no_longer_applicable'"


class WorkOrderReviewDecisionRecord(Base):
    __tablename__ = "work_order_review_decisions"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    project_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    work_order_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    review_run_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    requirement_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)

    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    edited_content: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    clarification_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    registry_action: Mapped[str | None] = mapped_column(String(32), nullable=True)
    target_requirement_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)

    submission_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    payload_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    actor_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.current_timestamp(),
    )

    __table_args__ = (
        CheckConstraint(
            f"decision IN ({_DECISION_VALUES})",
            name="word_decision_check",
        ),
        CheckConstraint(
            f"registry_action IS NULL OR registry_action IN ({_REGISTRY_ACTION_VALUES})",
            name="word_registry_action_check",
        ),
        # comment length check
        CheckConstraint(
            "comment IS NULL OR char_length(comment) BETWEEN 1 AND 2000",
            name="word_comment_length_check",
        ),
        # clarification_note length check
        CheckConstraint(
            "clarification_note IS NULL OR char_length(clarification_note) BETWEEN 1 AND 2000",
            name="word_clarification_note_length_check",
        ),
        # rejection_reason length check
        CheckConstraint(
            "rejection_reason IS NULL OR char_length(rejection_reason) BETWEEN 1 AND 2000",
            name="word_rejection_reason_length_check",
        ),
        # actor_id length check
        CheckConstraint(
            "actor_id IS NULL OR char_length(actor_id) BETWEEN 1 AND 128",
            name="word_actor_id_length_check",
        ),
        # Per-AI-candidate uniqueness
        UniqueConstraint(
            "project_id",
            "work_order_id",
            "review_run_id",
            "requirement_id",
            name="word_one_decision_per_candidate",
        ),
        # FK constraints
        ForeignKeyConstraint(["project_id"], ["projects.id"], name="word_project_id_fkey"),
        ForeignKeyConstraint(["work_order_id"], ["work_orders.id"], name="word_work_order_fkey"),
        ForeignKeyConstraint(
            ["project_id", "review_run_id"],
            ["review_runs.project_id", "review_runs.id"],
            name="word_review_run_fkey",
        ),
        ForeignKeyConstraint(
            ["project_id", "requirement_id"],
            ["requirements.project_id", "requirements.id"],
            name="word_requirement_fkey",
        ),
        # Indexes
        Index("word_work_order_idx", "project_id", "work_order_id"),
        Index("word_review_run_idx", "project_id", "review_run_id"),
        Index("word_submission_idx", "project_id", "work_order_id", "submission_id"),
    )
