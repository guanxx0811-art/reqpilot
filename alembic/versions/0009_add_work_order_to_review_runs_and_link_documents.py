"""add work_order_id to review_runs + work_order_document_versions link table

Revision ID: 0009
Revises: 0008
Create Date: 2026-07-30
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Add work_order_id column to review_runs
    op.add_column(
        "review_runs",
        sa.Column("work_order_id", sa.Uuid, nullable=True),
    )
    # deliberately no FK on work_order_id (same pattern as current_review_run_id)

    # 2. Create work_order_document_versions link table
    op.create_table(
        "work_order_document_versions",
        sa.Column("work_order_id", sa.Uuid, nullable=False),
        sa.Column("document_id", sa.Uuid, nullable=False),
        sa.Column("document_version_id", sa.Uuid, nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.PrimaryKeyConstraint("work_order_id", "document_version_id", name="wodv_pkey"),
        sa.ForeignKeyConstraint(
            ["work_order_id"],
            ["work_orders.id"],
            name="wodv_work_order_id_fkey",
        ),
    )


def downgrade() -> None:
    op.drop_table("work_order_document_versions")
    op.drop_column("review_runs", "work_order_id")
