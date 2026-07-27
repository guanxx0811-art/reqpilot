"""add review_decisions table

Revision ID: 0005
Revises: 0004
Create Date: 2026-07-28
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_DECISION_VALUES = "'approve','reject'"


def upgrade() -> None:
    """创建 review_decisions 表。"""
    op.create_table(
        "review_decisions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("review_run_id", sa.Uuid(), nullable=False),
        sa.Column("workflow_execution_id", sa.Uuid(), nullable=False),
        sa.Column("submission_id", sa.Uuid(), nullable=False),
        sa.Column("decision", sa.String(16), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("actor_id", sa.String(128), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        # ── CHECK ──
        sa.CheckConstraint(
            f"decision IN ({_DECISION_VALUES})",
            name="review_decision_value_check",
        ),
        sa.CheckConstraint(
            "comment IS NULL OR char_length(comment) BETWEEN 1 AND 2000",
            name="review_decision_comment_length_check",
        ),
        sa.CheckConstraint(
            "actor_id IS NULL OR char_length(actor_id) BETWEEN 1 AND 128",
            name="review_decision_actor_length_check",
        ),
        # ── UNIQUE ──
        sa.UniqueConstraint(
            "project_id", "id", name="rd_project_id_id_unique"
        ),
        sa.UniqueConstraint(
            "project_id",
            "review_run_id",
            name="review_decision_one_per_run",
        ),
        sa.UniqueConstraint(
            "project_id",
            "review_run_id",
            "submission_id",
            name="review_decision_submission_unique",
        ),
        # ── FK ──
        sa.ForeignKeyConstraint(
            ["project_id"], ["projects.id"], name="rd_project_id_fkey"
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "review_run_id"],
            ["review_runs.project_id", "review_runs.id"],
            name="rd_project_review_run_fkey",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "workflow_execution_id"],
            [
                "review_workflow_executions.project_id",
                "review_workflow_executions.id",
            ],
            name="rd_project_execution_fkey",
        ),
    )

    # ── 索引 ──
    op.create_index(
        "rd_project_run_idx",
        "review_decisions",
        ["project_id", "review_run_id"],
    )
    op.create_index(
        "rd_project_execution_idx",
        "review_decisions",
        ["project_id", "workflow_execution_id"],
    )
    op.create_index(
        "rd_submission_idx",
        "review_decisions",
        ["project_id", "review_run_id", "submission_id"],
    )


def downgrade() -> None:
    """删除 review_decisions 表。"""
    op.drop_table("review_decisions")
