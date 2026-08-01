"""add request_payload_fingerprint to work_order_story_snapshots

Revision ID: 0019
Revises: 0018
Create Date: 2026-08-01
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "work_order_story_snapshots",
        sa.Column("request_payload_fingerprint", sa.String(64), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("work_order_story_snapshots", "request_payload_fingerprint")
