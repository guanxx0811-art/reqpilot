"""add work_orders table for requirement work orders

Revision ID: 0008
Revises: 0007
Create Date: 2026-07-30
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PHASE_VALUES = "'document_preparation','ai_review','human_review','requirement_registration'"
_STATUS_VALUES = (
    "'draft','ai_review_queued','ai_review_running',"
    "'ai_review_pending_confirmation',"
    "'awaiting_human_review','human_review_in_progress',"
    "'registration_in_progress','registration_failed',"
    "'completed','cancelling','cancelled','cancel_failed'"
)
_INCOMPLETE_STATUSES = (
    "'draft','ai_review_queued','ai_review_running',"
    "'ai_review_pending_confirmation',"
    "'awaiting_human_review','human_review_in_progress',"
    "'registration_in_progress','registration_failed',"
    "'cancelling','cancel_failed'"
)


def upgrade() -> None:
    """创建 work_orders 表 + 全部约束与索引。"""
    op.create_table(
        "work_orders",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("family_id", sa.Uuid(), nullable=False),
        sa.Column(
            "workflow_version",
            sa.Integer(),
            nullable=False,
            server_default="1",
        ),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("user_business_version", sa.String(100), nullable=True),
        sa.Column(
            "phase",
            sa.String(32),
            nullable=False,
            server_default="document_preparation",
        ),
        sa.Column(
            "status",
            sa.String(32),
            nullable=False,
            server_default="draft",
        ),
        sa.Column("original_requirement", sa.Text(), nullable=False),
        sa.Column("background", sa.Text(), nullable=True),
        sa.Column("ai_review_goal", sa.Text(), nullable=True),
        sa.Column("source_work_order_id", sa.Uuid(), nullable=True),
        sa.Column("current_review_run_id", sa.Uuid(), nullable=True),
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
        # PK
        sa.PrimaryKeyConstraint("id", name="work_orders_pkey"),
        # CHECK
        sa.CheckConstraint(
            f"phase IN ({_PHASE_VALUES})",
            name="wo_phase_check",
        ),
        sa.CheckConstraint(
            f"status IN ({_STATUS_VALUES})",
            name="wo_status_check",
        ),
        sa.CheckConstraint(
            "workflow_version >= 1",
            name="wo_workflow_version_check",
        ),
        # UNIQUE
        sa.UniqueConstraint("family_id", "workflow_version", name="wo_family_version_unique"),
        # FK
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], name="wo_project_id_fkey"),
    )

    # 普通索引
    op.create_index("wo_project_id_idx", "work_orders", ["project_id"])
    op.create_index("wo_family_id_idx", "work_orders", ["family_id"])
    op.create_index("wo_status_idx", "work_orders", ["status"])
    op.create_index("wo_project_phase_idx", "work_orders", ["project_id", "phase"])

    # Partial unique index：同一版本族最多一个未完成版本
    op.create_index(
        "wo_one_incomplete_per_family",
        "work_orders",
        ["family_id"],
        unique=True,
        postgresql_where=sa.text(f"status IN ({_INCOMPLETE_STATUSES})"),
    )


def downgrade() -> None:
    """删除 work_orders 表。"""
    op.drop_table("work_orders")
