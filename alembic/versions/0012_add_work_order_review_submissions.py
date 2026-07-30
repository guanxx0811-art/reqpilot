"""add work_order_review_submissions table for batch-level idempotency

Revision ID: 0012
Revises: 0011
Create Date: 2026-07-30
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SUBMISSION_TYPE_VALUES = "'save_decisions','complete_review'"


def upgrade() -> None:
    op.create_table(
        "work_order_review_submissions",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("project_id", sa.Uuid, nullable=False),
        sa.Column("work_order_id", sa.Uuid, nullable=False),
        sa.Column("review_run_id", sa.Uuid, nullable=False),
        sa.Column("submission_id", sa.Uuid, nullable=False),
        sa.Column("submission_type", sa.String(32), nullable=False),
        sa.Column("payload_fingerprint", sa.String(64), nullable=False),
        sa.Column("decisions_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("actor_id", sa.String(128), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        # Constraints
        sa.CheckConstraint(
            f"submission_type IN ({_SUBMISSION_TYPE_VALUES})",
            name="wos_submission_type_check",
        ),
        sa.CheckConstraint(
            "actor_id IS NULL OR char_length(actor_id) BETWEEN 1 AND 128",
            name="wos_actor_id_length_check",
        ),
        # Batch-level uniqueness: one submission_id per work_order + review_run
        sa.UniqueConstraint(
            "project_id",
            "work_order_id",
            "review_run_id",
            "submission_id",
            name="wos_submission_unique",
        ),
        # FK constraints
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], name="wos_project_id_fkey"),
        sa.ForeignKeyConstraint(["work_order_id"], ["work_orders.id"], name="wos_work_order_fkey"),
        sa.ForeignKeyConstraint(
            ["project_id", "review_run_id"],
            ["review_runs.project_id", "review_runs.id"],
            name="wos_review_run_fkey",
        ),
        # Indexes
        sa.Index("wos_work_order_idx", "project_id", "work_order_id"),
        sa.Index("wos_submission_idx", "project_id", "work_order_id", "submission_id"),
    )


def downgrade() -> None:
    op.drop_table("work_order_review_submissions")
