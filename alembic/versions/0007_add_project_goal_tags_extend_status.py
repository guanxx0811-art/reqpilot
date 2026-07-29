"""add project goal, tags; extend status to planning/active/completed/archived

Revision ID: 0007
Revises: 0006
Create Date: 2026-07-29
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_OLD_STATUS_VALUES = "'active','archived'"
_NEW_STATUS_VALUES = "'planning','active','completed','archived'"


def upgrade() -> None:
    """projects 表新增 goal、tags 列；扩展 status CHECK 为四值。"""
    # 1. 加列
    op.add_column("projects", sa.Column("goal", sa.Text(), nullable=True))
    op.add_column(
        "projects",
        sa.Column(
            "tags",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )

    # 2. 扩展 status CHECK：删除旧约束并新建四值约束
    op.execute("ALTER TABLE projects DROP CONSTRAINT IF EXISTS projects_status_check")
    op.create_check_constraint(
        "projects_status_check",
        "projects",
        f"status IN ({_NEW_STATUS_VALUES})",
    )


def downgrade() -> None:
    """回退 status 为二值（planning → active，completed → archived），删除 goal、tags。"""
    # 1. 回填：planning → active，completed → archived
    op.execute("UPDATE projects SET status = 'active' WHERE status = 'planning'")
    op.execute("UPDATE projects SET status = 'archived' WHERE status = 'completed'")

    # 2. 恢复旧 CHECK
    op.execute("ALTER TABLE projects DROP CONSTRAINT IF EXISTS projects_status_check")
    op.create_check_constraint(
        "projects_status_check",
        "projects",
        f"status IN ({_OLD_STATUS_VALUES})",
    )

    # 3. 删除列
    op.drop_column("projects", "tags")
    op.drop_column("projects", "goal")
