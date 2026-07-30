"""add work_order_save_requests table for request_id idempotency

Revision ID: 0014
Revises: 0013
Create Date: 2026-07-31
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "work_order_save_requests",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("project_id", sa.Uuid, nullable=False),
        sa.Column("work_order_id", sa.Uuid, nullable=False),
        sa.Column("request_id", sa.Uuid, nullable=False),
        sa.Column("payload_fingerprint", sa.String(64), nullable=False),
        sa.Column("saved_row_version", sa.Integer, nullable=False),
        sa.Column(
            "saved_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.UniqueConstraint(
            "project_id", "work_order_id", "request_id", name="wosr_request_unique"
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], name="wosr_project_id_fkey"),
        sa.ForeignKeyConstraint(["work_order_id"], ["work_orders.id"], name="wosr_work_order_fkey"),
        sa.Index("wosr_request_idx", "project_id", "work_order_id", "request_id"),
    )


def downgrade() -> None:
    op.drop_table("work_order_save_requests")
