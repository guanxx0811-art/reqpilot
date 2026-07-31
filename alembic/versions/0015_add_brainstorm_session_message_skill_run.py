"""add brainstorm_sessions, brainstorm_messages, skill_runs

Revision ID: 0015
Revises: 0014
Create Date: 2026-07-31
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_MODE_VALUES = "'exploratory','project_bound'"
_STATUS_VALUES = "'active','archived'"
_ROLE_VALUES = "'user','assistant','system'"
_SR_STATUS_VALUES = "'queued','running','succeeded','failed','cancellation_requested','cancelled'"
_SR_RESULT_STATUS_VALUES = "'valid','stale','cancelled'"


def upgrade() -> None:
    # ── brainstorm_sessions ──
    op.create_table(
        "brainstorm_sessions",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("project_id", sa.Uuid, nullable=True),
        sa.Column("mode", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("title", sa.String(300), nullable=False, server_default=""),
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
        sa.CheckConstraint(f"mode IN ({_MODE_VALUES})", name="bs_mode_check"),
        sa.CheckConstraint(f"status IN ({_STATUS_VALUES})", name="bs_status_check"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], name="bs_project_id_fkey"),
        sa.Index("bs_project_id_idx", "project_id"),
        sa.Index("bs_status_idx", "status"),
    )

    # ── brainstorm_messages ──
    op.create_table(
        "brainstorm_messages",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("session_id", sa.Uuid, nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("content", sa.Text, nullable=False),
        sa.Column("sequence", sa.Integer, nullable=False),
        sa.Column("request_id", sa.Uuid, nullable=False),
        sa.Column("payload_fingerprint", sa.String(64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.CheckConstraint(f"role IN ({_ROLE_VALUES})", name="bm_role_check"),
        sa.ForeignKeyConstraint(
            ["session_id"], ["brainstorm_sessions.id"], name="bm_session_id_fkey"
        ),
        sa.UniqueConstraint("session_id", "sequence", name="bm_session_sequence_unique"),
        sa.UniqueConstraint("session_id", "request_id", name="bm_request_unique"),
        sa.Index("bm_session_id_idx", "session_id"),
    )

    # ── skill_runs ──
    op.create_table(
        "skill_runs",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("session_id", sa.Uuid, nullable=False),
        sa.Column("skill_name", sa.String(100), nullable=False),
        sa.Column("skill_version", sa.String(50), nullable=False),
        sa.Column("prompt_version", sa.String(50), nullable=False),
        sa.Column("request_id", sa.Uuid, nullable=False),
        sa.Column("generation_intent_id", sa.Uuid, nullable=False),
        sa.Column("payload_fingerprint", sa.String(64), nullable=False),
        sa.Column(
            "status",
            sa.String(32),
            nullable=False,
            server_default="queued",
        ),
        sa.Column(
            "result_status",
            sa.String(16),
            nullable=False,
            server_default="valid",
        ),
        sa.Column("model_provider", sa.String(100), nullable=True),
        sa.Column("model_name", sa.String(100), nullable=True),
        sa.Column("model_params_snapshot", JSONB, nullable=True),
        sa.Column("input_tokens", sa.Integer, nullable=True),
        sa.Column("output_tokens", sa.Integer, nullable=True),
        sa.Column("latency_ms", sa.Integer, nullable=True),
        sa.Column("error_type", sa.String(100), nullable=True),
        sa.Column("retry_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.CheckConstraint(
            f"status IN ({_SR_STATUS_VALUES})", name="sr_status_check"
        ),
        sa.CheckConstraint(
            f"result_status IN ({_SR_RESULT_STATUS_VALUES})",
            name="sr_result_status_check",
        ),
        sa.ForeignKeyConstraint(
            ["session_id"], ["brainstorm_sessions.id"], name="sr_session_id_fkey"
        ),
        sa.UniqueConstraint("session_id", "request_id", name="sr_request_unique"),
        sa.Index("sr_session_id_idx", "session_id"),
        sa.Index("sr_status_idx", "status"),
        sa.Index("sr_intent_idx", "session_id", "generation_intent_id"),
        # Partial unique index：每会话最多一个 active run
        sa.Index(
            "sr_one_active_per_session",
            "session_id",
            unique=True,
            postgresql_where=(sa.text("status IN ('queued', 'running')")),
        ),
    )


def downgrade() -> None:
    op.drop_table("skill_runs")
    op.drop_table("brainstorm_messages")
    op.drop_table("brainstorm_sessions")
