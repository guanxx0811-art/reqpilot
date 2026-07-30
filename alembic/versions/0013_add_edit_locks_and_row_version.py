"""add edit locks and row_version to work_orders

Revision ID: 0013
Revises: 0012
Create Date: 2026-07-30
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Add row_version to work_orders
    op.add_column(
        "work_orders",
        sa.Column("row_version", sa.Integer, nullable=False, server_default="1"),
    )
    op.create_check_constraint("wo_row_version_check", "work_orders", "row_version >= 1")

    # 2. Create edit locks table
    op.create_table(
        "work_order_edit_locks",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("project_id", sa.Uuid, nullable=False),
        sa.Column("work_order_id", sa.Uuid, nullable=False),
        sa.Column("client_session_id", sa.String(128), nullable=False),
        sa.Column("lock_token", sa.Uuid, nullable=False),
        sa.Column(
            "acquired_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column(
            "heartbeat_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("released_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        # Constraints
        sa.CheckConstraint(
            "char_length(client_session_id) BETWEEN 1 AND 128", name="woel_session_id_length_check"
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], name="woel_project_id_fkey"),
        sa.ForeignKeyConstraint(["work_order_id"], ["work_orders.id"], name="woel_work_order_fkey"),
        # Indexes
        sa.Index("woel_work_order_idx", "work_order_id"),
        sa.Index("woel_lock_token_idx", "lock_token"),
    )
    # Partial unique: one active lock per work_order
    op.create_index(
        "woel_one_active_lock_per_wo",
        "work_order_edit_locks",
        ["work_order_id"],
        unique=True,
        postgresql_where=sa.text("released_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index(
        "woel_one_active_lock_per_wo",
        table_name="work_order_edit_locks",
        postgresql_where=sa.text("released_at IS NULL"),
    )
    op.drop_table("work_order_edit_locks")
    op.drop_constraint("wo_row_version_check", "work_orders")
    op.drop_column("work_orders", "row_version")
