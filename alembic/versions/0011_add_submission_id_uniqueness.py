"""enforce submission_id uniqueness with payload fingerprint

Revision ID: 0011
Revises: 0010
Create Date: 2026-07-30
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Add payload_fingerprint column for idempotency fingerprint comparison
    op.add_column(
        "work_order_review_decisions",
        sa.Column("payload_fingerprint", sa.String(64), nullable=True),
    )

    # 2. Backfill existing rows with stable deterministic fingerprint
    op.execute(
        sa.text(
            "UPDATE work_order_review_decisions "
            "SET payload_fingerprint = CONCAT('backfill:', id::text) "
            "WHERE payload_fingerprint IS NULL"
        )
    )

    # 3. Make payload_fingerprint NOT NULL for future rows
    op.alter_column(
        "work_order_review_decisions",
        "payload_fingerprint",
        nullable=False,
        server_default="",
    )


def downgrade() -> None:
    op.drop_column("work_order_review_decisions", "payload_fingerprint")
