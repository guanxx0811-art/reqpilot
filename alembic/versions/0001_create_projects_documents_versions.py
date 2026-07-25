"""create projects, documents, document_versions

Revision ID: 0001
Revises:
Create Date: 2026-07-25
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """创建 projects -> documents -> document_versions 三张表。"""
    op.create_table(
        "projects",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="active"),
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
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status in ('active','archived')", name="projects_status_check"),
    )

    op.create_table(
        "documents",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="active"),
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
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status in ('active','archived')", name="documents_status_check"),
        sa.UniqueConstraint("project_id", "id", name="documents_project_id_id_unique"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], name="documents_project_id_fkey"),
    )

    op.create_table(
        "document_versions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("filename", sa.Text(), nullable=True),
        sa.Column("document_type", sa.String(16), nullable=False),
        sa.Column("source_kind", sa.String(16), nullable=False),
        sa.Column("document_date", sa.Date(), nullable=True),
        sa.Column("content_hash", sa.String(128), nullable=True),
        sa.Column("storage_path", sa.Text(), nullable=True),
        sa.Column("parse_status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.CheckConstraint("version_number >= 1", name="document_versions_version_number_check"),
        sa.CheckConstraint(
            "document_type in ('pdf','docx','pptx','xlsx','txt','pasted')",
            name="document_versions_document_type_check",
        ),
        sa.CheckConstraint(
            "source_kind in ('file','pasted_text')",
            name="document_versions_source_kind_check",
        ),
        sa.CheckConstraint(
            "parse_status in ('pending','parsing','ready','failed','needs_ocr')",
            name="document_versions_parse_status_check",
        ),
        sa.CheckConstraint(
            "NOT (source_kind = 'pasted_text' AND document_type <> 'pasted')",
            name="document_versions_pasted_text_type_check",
        ),
        sa.CheckConstraint(
            "NOT (source_kind = 'file' AND document_type = 'pasted')",
            name="document_versions_file_type_check",
        ),
        sa.CheckConstraint(
            "NOT (source_kind = 'file' AND (filename IS NULL OR btrim(filename) = ''))",
            name="document_versions_file_filename_check",
        ),
        sa.UniqueConstraint(
            "document_id",
            "version_number",
            name="document_versions_document_id_version_number_unique",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "document_id"],
            ["documents.project_id", "documents.id"],
            name="document_versions_project_document_fkey",
        ),
    )


def downgrade() -> None:
    """按反向顺序删除三张表。"""
    op.drop_table("document_versions")
    op.drop_table("documents")
    op.drop_table("projects")
