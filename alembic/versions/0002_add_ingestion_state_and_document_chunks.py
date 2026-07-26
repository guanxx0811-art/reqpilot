"""add ingestion state and document_chunks

Revision ID: 0002
Revises: 0001
Create Date: 2026-07-26
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """document_versions 加摄入状态列；新增 document_chunks 表。"""
    # 1. 加列：index_status 临时 server_default 用于回填旧记录。
    op.add_column("document_versions", sa.Column("parse_error", sa.Text(), nullable=True))
    op.add_column(
        "document_versions",
        sa.Column(
            "index_status",
            sa.String(16),
            nullable=False,
            server_default="not_indexed",
        ),
    )
    op.add_column("document_versions", sa.Column("index_error", sa.Text(), nullable=True))
    op.add_column(
        "document_versions",
        sa.Column("processing_started_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column("document_versions", sa.Column("processing_token", sa.Uuid(), nullable=True))

    # 2. 显式回填（server_default 已填，保险）。
    op.execute(
        "UPDATE document_versions SET index_status = 'not_indexed' WHERE index_status IS NULL"
    )

    # 3. 移除 server_default：index_status 由 ORM 应用层默认。
    op.alter_column("document_versions", "index_status", server_default=None)

    # 4. CHECK 与 UNIQUE。
    op.create_check_constraint(
        "document_versions_index_status_check",
        "document_versions",
        "index_status in ('not_indexed','indexing','ready','failed')",
    )
    op.create_unique_constraint(
        "document_versions_project_document_id_unique",
        "document_versions",
        ["project_id", "document_id", "id"],
    )

    # 5. document_chunks 表。
    op.create_table(
        "document_chunks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("document_version_id", sa.Uuid(), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("char_count", sa.Integer(), nullable=False),
        sa.Column("source_type", sa.String(32), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=True),
        sa.Column("slide_number", sa.Integer(), nullable=True),
        sa.Column("sheet_name", sa.Text(), nullable=True),
        sa.Column("cell_range", sa.Text(), nullable=True),
        sa.Column("heading_path", postgresql.JSONB(), nullable=True),
        sa.Column("source_metadata", postgresql.JSONB(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.CheckConstraint("chunk_index >= 0", name="document_chunks_chunk_index_check"),
        sa.CheckConstraint("char_count > 0", name="document_chunks_char_count_check"),
        sa.CheckConstraint(
            "page_number IS NULL OR page_number > 0",
            name="document_chunks_page_number_check",
        ),
        sa.CheckConstraint(
            "slide_number IS NULL OR slide_number > 0",
            name="document_chunks_slide_number_check",
        ),
        sa.UniqueConstraint(
            "document_version_id",
            "chunk_index",
            name="document_chunks_document_version_chunk_unique",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "document_id", "document_version_id"],
            [
                "document_versions.project_id",
                "document_versions.document_id",
                "document_versions.id",
            ],
            name="document_chunks_project_document_version_fkey",
        ),
    )
    op.create_index(
        "document_chunks_project_document_version_idx",
        "document_chunks",
        ["project_id", "document_id", "document_version_id"],
    )


def downgrade() -> None:
    """回滚 document_chunks 与 document_versions 摄入状态列。"""
    op.drop_index("document_chunks_project_document_version_idx", table_name="document_chunks")
    op.drop_table("document_chunks")
    op.drop_constraint(
        "document_versions_project_document_id_unique", "document_versions", type_="unique"
    )
    op.drop_constraint("document_versions_index_status_check", "document_versions", type_="check")
    op.drop_column("document_versions", "processing_token")
    op.drop_column("document_versions", "processing_started_at")
    op.drop_column("document_versions", "index_error")
    op.drop_column("document_versions", "index_status")
    op.drop_column("document_versions", "parse_error")
