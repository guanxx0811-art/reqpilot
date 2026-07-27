"""add review workflow executions table

Revision ID: 0004
Revises: 0003
Create Date: 2026-07-27
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_STATUS_VALUES = "'queued','running','awaiting_human','completed','failed'"


def upgrade() -> None:
    """创建 review_workflow_executions 表。"""
    op.create_table(
        "review_workflow_executions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("review_run_id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False, default=1),
        sa.Column(
            "status",
            sa.String(32),
            nullable=False,
            default="queued",
            server_default="queued",
        ),
        # execution lease
        sa.Column("processing_token", sa.Uuid(), nullable=True),
        sa.Column("processing_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("worker_id", sa.String(64), nullable=True),
        # timestamps
        sa.Column(
            "requested_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column(
            "available_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("awaiting_human_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        # error fields（仅 FAILED）
        sa.Column("last_error_code", sa.String(100), nullable=True),
        sa.Column("last_error_message", sa.Text(), nullable=True),
        # checkpoint ownership
        sa.Column(
            "checkpoint_generation",
            sa.Integer(),
            nullable=False,
            default=0,
            server_default="0",
        ),
        # checkpoint sync
        sa.Column(
            "checkpoint_synchronized",
            sa.Boolean(),
            nullable=False,
            default=False,
            server_default="false",
        ),
        sa.Column("checkpoint_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("checkpoint_sync_error_code", sa.String(100), nullable=True),
        # checkpoint sync lease
        sa.Column("checkpoint_sync_token", sa.Uuid(), nullable=True),
        sa.Column(
            "checkpoint_sync_started_at", sa.DateTime(timezone=True), nullable=True
        ),
        sa.Column("checkpoint_sync_worker_id", sa.String(64), nullable=True),
        # audit
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        # ── CHECK ──
        sa.CheckConstraint(
            f"status in ({_STATUS_VALUES})",
            name="rwe_status_check",
        ),
        sa.CheckConstraint(
            "attempt_number >= 1",
            name="rwe_attempt_number_check",
        ),
        sa.CheckConstraint(
            "checkpoint_generation >= 0",
            name="rwe_checkpoint_generation_check",
        ),
        sa.CheckConstraint(
            "(processing_token IS NULL) = (processing_started_at IS NULL)",
            name="rwe_lease_coherence_check",
        ),
        sa.CheckConstraint(
            "(status = 'running' AND processing_token IS NOT NULL "
            "AND processing_started_at IS NOT NULL "
            "AND worker_id IS NOT NULL) "
            "OR (status <> 'running' AND processing_token IS NULL "
            "AND processing_started_at IS NULL "
            "AND worker_id IS NULL)",
            name="rwe_lease_status_check",
        ),
        sa.CheckConstraint(
            "(status = 'failed' AND last_error_code IS NOT NULL "
            "AND last_error_message IS NOT NULL) "
            "OR (status <> 'failed' AND last_error_code IS NULL "
            "AND last_error_message IS NULL)",
            name="rwe_error_status_check",
        ),
        sa.CheckConstraint(
            "last_error_code IS NULL OR length(last_error_code) <= 100",
            name="rwe_error_code_length_check",
        ),
        sa.CheckConstraint(
            "last_error_message IS NULL OR length(last_error_message) <= 512",
            name="rwe_error_message_length_check",
        ),
        sa.CheckConstraint(
            "(status = 'completed' AND completed_at IS NOT NULL) "
            "OR (status <> 'completed' AND completed_at IS NULL)",
            name="rwe_completed_at_check",
        ),
        sa.CheckConstraint(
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
        sa.CheckConstraint(
            "checkpoint_sync_error_code IS NULL "
            "OR length(checkpoint_sync_error_code) <= 100",
            name="rwe_sync_error_code_length_check",
        ),
        sa.CheckConstraint(
            "(checkpoint_sync_token IS NULL "
            "AND checkpoint_sync_started_at IS NULL "
            "AND checkpoint_sync_worker_id IS NULL) "
            "OR (checkpoint_sync_token IS NOT NULL "
            "AND checkpoint_sync_started_at IS NOT NULL "
            "AND checkpoint_sync_worker_id IS NOT NULL)",
            name="rwe_sync_lease_coherence_check",
        ),
        sa.CheckConstraint(
            "(checkpoint_sync_token IS NULL) OR ("
            "status IN ('awaiting_human','completed') "
            "AND checkpoint_synchronized = false"
            ")",
            name="rwe_sync_lease_status_check",
        ),
        # ── UNIQUE ──
        sa.UniqueConstraint(
            "project_id", "id", name="rwe_project_id_id_unique"
        ),
        sa.UniqueConstraint(
            "project_id", "request_id", name="rwe_request_id_unique"
        ),
        sa.UniqueConstraint(
            "project_id",
            "review_run_id",
            "attempt_number",
            name="rwe_attempt_number_unique",
        ),
        # ── FK ──
        sa.ForeignKeyConstraint(
            ["project_id"], ["projects.id"], name="rwe_project_id_fkey"
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "review_run_id"],
            ["review_runs.project_id", "review_runs.id"],
            name="rwe_project_review_run_fkey",
        ),
    )

    # ── 普通索引 ──
    op.create_index("rwe_project_id_idx", "review_workflow_executions", ["project_id"])
    op.create_index(
        "rwe_review_run_id_idx",
        "review_workflow_executions",
        ["project_id", "review_run_id"],
    )
    op.create_index(
        "rwe_request_id_idx",
        "review_workflow_executions",
        ["project_id", "request_id"],
    )
    op.create_index("rwe_status_idx", "review_workflow_executions", ["status"])

    # ── 部分唯一索引：同一 ReviewRun 最多一个 active execution ──
    op.create_index(
        "rwe_one_active_per_run",
        "review_workflow_executions",
        ["project_id", "review_run_id"],
        unique=True,
        postgresql_where=sa.text(
            "status IN ('queued','running','awaiting_human')"
        ),
    )

    # ── checkpoint sync claim 查询索引 ──
    op.create_index(
        "rwe_sync_claim_idx",
        "review_workflow_executions",
        [
            "status",
            "checkpoint_synchronized",
            "checkpoint_sync_started_at",
            "updated_at",
            "id",
        ],
        postgresql_where=sa.text(
            "status IN ('awaiting_human','completed') "
            "AND checkpoint_synchronized = false"
        ),
    )


def downgrade() -> None:
    """删除 review_workflow_executions 表。"""
    op.drop_table("review_workflow_executions")
