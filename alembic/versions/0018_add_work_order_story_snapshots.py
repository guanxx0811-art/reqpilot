"""add work_order_story_snapshots

Revision ID: 0018
Revises: 0017
Create Date: 2026-07-31
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "work_order_story_snapshots",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("work_order_id", sa.Uuid(), nullable=False),
        sa.Column("story_id", sa.Uuid(), nullable=False),
        sa.Column("story_version_id", sa.Uuid(), nullable=False),
        sa.Column("story_number", sa.Integer(), nullable=False),
        sa.Column("snapshot_schema_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("snapshot_payload", JSONB, nullable=False),
        sa.Column(
            "source_refs_snapshot",
            JSONB,
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("snapshot_checksum", sa.String(64), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.PrimaryKeyConstraint("id", name="woss_pkey"),
        sa.CheckConstraint("story_number >= 1", name="woss_story_number_check"),
        sa.CheckConstraint("snapshot_schema_version >= 1", name="woss_schema_version_check"),
        sa.ForeignKeyConstraint(
            ["work_order_id"], ["work_orders.id"], name="woss_work_order_id_fkey"
        ),
        sa.ForeignKeyConstraint(
            ["story_id"], ["user_stories.id"], name="woss_story_id_fkey"
        ),
        sa.ForeignKeyConstraint(
            ["story_version_id"],
            ["user_story_versions.id"],
            name="woss_story_version_id_fkey",
        ),
        sa.UniqueConstraint("work_order_id", "story_id", name="woss_work_order_story_unique"),
    )
    op.create_index("woss_work_order_id_idx", "work_order_story_snapshots", ["work_order_id"])
    op.create_index("woss_story_id_idx", "work_order_story_snapshots", ["story_id"])
    op.create_index("woss_request_id_idx", "work_order_story_snapshots", ["request_id"])


def downgrade() -> None:
    op.drop_table("work_order_story_snapshots")
