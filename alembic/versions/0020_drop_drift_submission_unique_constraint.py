"""drop drift unique constraint word_submission_unique

Revision ID: 0020
Revises: 0019
Create Date: 2026-08-16
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """清除非 canonical 的 schema drift 约束 word_submission_unique。

    该约束从未出现在任何 ORM model 或 Alembic migration（git history 无记录），
    是直接加到数据库的 drift，与「一次 submission 多条 decision」的合法语义冲突：
    批量保存 3 个候选（同一 submission_id）时，第 2/3 条 INSERT 触发 UniqueViolation。

    使用 IF EXISTS，对从未出现过该约束的 canonical 数据库安全无操作。
    canonical 唯一约束 word_one_decision_per_candidate 保持不变。
    """
    op.execute(
        "ALTER TABLE work_order_review_decisions DROP CONSTRAINT IF EXISTS word_submission_unique"
    )


def downgrade() -> None:
    """no-op：不恢复非法/历史 drift 约束。

    该 migration 清理的是非 canonical schema drift，downgrade 不回恢复一个已知错误的约束。
    """
