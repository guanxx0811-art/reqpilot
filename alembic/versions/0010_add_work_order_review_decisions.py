"""add work_order_review_decisions table

Revision ID: 0010
Revises: 0009
Create Date: 2026-07-30
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_DECISION_VALUES = "'confirmed','confirmed_after_edit','clarification_required','rejected'"
_REGISTRY_ACTION_VALUES = "'create_new','update_existing','no_longer_applicable'"


def upgrade() -> None:
    op.create_table(
        "work_order_review_decisions",
        # Primary key
        sa.Column("id", sa.Uuid, primary_key=True),
        # Foreign keys
        sa.Column("project_id", sa.Uuid, nullable=False),
        sa.Column("work_order_id", sa.Uuid, nullable=False),
        sa.Column("review_run_id", sa.Uuid, nullable=False),
        sa.Column("requirement_id", sa.Uuid, nullable=False),
        # Decision data
        sa.Column("decision", sa.String(32), nullable=False),
        sa.Column("edited_content", JSONB, nullable=True),
        sa.Column("clarification_note", sa.Text, nullable=True),
        sa.Column("rejection_reason", sa.Text, nullable=True),
        sa.Column("registry_action", sa.String(32), nullable=True),
        sa.Column("target_requirement_id", sa.Uuid, nullable=True),
        sa.Column("comment", sa.Text, nullable=True),
        # Idempotency
        sa.Column("submission_id", sa.Uuid, nullable=False),
        # Actor / timestamps
        sa.Column("actor_id", sa.String(128), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        # ── Constraints ──
        # decision CHECK
        sa.CheckConstraint(
            f"decision IN ({_DECISION_VALUES})",
            name="word_decision_check",
        ),
        # registry_action CHECK (nullable, but when present must be valid)
        sa.CheckConstraint(
            f"registry_action IS NULL OR registry_action IN ({_REGISTRY_ACTION_VALUES})",
            name="word_registry_action_check",
        ),
        # Per-AI-candidate uniqueness: one decision per AI candidate
        sa.UniqueConstraint(
            "project_id",
            "work_order_id",
            "review_run_id",
            "requirement_id",
            name="word_one_decision_per_candidate",
        ),
        # FK to projects
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name="word_project_id_fkey",
        ),
        # FK to work_orders (single-column: id is PK)
        sa.ForeignKeyConstraint(
            ["work_order_id"],
            ["work_orders.id"],
            name="word_work_order_fkey",
        ),
        # FK to review_runs
        sa.ForeignKeyConstraint(
            ["project_id", "review_run_id"],
            ["review_runs.project_id", "review_runs.id"],
            name="word_review_run_fkey",
        ),
        # FK to requirements
        sa.ForeignKeyConstraint(
            ["project_id", "requirement_id"],
            ["requirements.project_id", "requirements.id"],
            name="word_requirement_fkey",
        ),
        # ── Indexes ──
        sa.Index("word_work_order_idx", "project_id", "work_order_id"),
        sa.Index("word_review_run_idx", "project_id", "review_run_id"),
        sa.Index("word_submission_idx", "project_id", "work_order_id", "submission_id"),
    )


def downgrade() -> None:
    op.drop_table("work_order_review_decisions")
