"""add core review domain tables

Revision ID: 0003
Revises: 0002
Create Date: 2026-07-27
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """创建 Phase 5 核心评审领域六张表。"""
    # 1. review_runs
    op.create_table(
        "review_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("review_goal", sa.Text(), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("processing_token", sa.Uuid(), nullable=True),
        sa.Column("processing_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_code", sa.String(100), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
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
        sa.CheckConstraint(
            "status in ('pending','running','awaiting_review','completed','failed')",
            name="review_runs_status_check",
        ),
        sa.CheckConstraint(
            "(processing_token IS NULL) = (processing_started_at IS NULL)",
            name="review_runs_lease_coherence_check",
        ),
        sa.CheckConstraint(
            "(status = 'running' AND processing_token IS NOT NULL "
            "AND processing_started_at IS NOT NULL) "
            "OR (status <> 'running' AND processing_token IS NULL "
            "AND processing_started_at IS NULL)",
            name="review_runs_lease_status_check",
        ),
        sa.CheckConstraint(
            "(status = 'completed' AND completed_at IS NOT NULL) "
            "OR (status <> 'completed' AND completed_at IS NULL)",
            name="review_runs_completed_at_check",
        ),
        sa.CheckConstraint(
            "(status = 'failed' AND error_code IS NOT NULL AND error_message IS NOT NULL) "
            "OR (status <> 'failed' AND error_code IS NULL AND error_message IS NULL)",
            name="review_runs_error_status_check",
        ),
        sa.CheckConstraint(
            "error_code IS NULL OR length(error_code) <= 100",
            name="review_runs_error_code_length_check",
        ),
        sa.CheckConstraint(
            "error_message IS NULL OR length(error_message) <= 512",
            name="review_runs_error_message_length_check",
        ),
        sa.UniqueConstraint("project_id", "id", name="review_runs_project_id_id_unique"),
        sa.ForeignKeyConstraint(
            ["project_id"], ["projects.id"], name="review_runs_project_id_fkey"
        ),
    )
    op.create_index("review_runs_project_id_idx", "review_runs", ["project_id"])

    # 2. review_run_sources
    op.create_table(
        "review_run_sources",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("review_run_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("document_version_id", sa.Uuid(), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.CheckConstraint("ordinal >= 0", name="review_run_sources_ordinal_check"),
        sa.UniqueConstraint(
            "review_run_id",
            "document_version_id",
            name="review_run_sources_review_document_version_unique",
        ),
        sa.UniqueConstraint(
            "review_run_id",
            "ordinal",
            name="review_run_sources_review_ordinal_unique",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "review_run_id"],
            ["review_runs.project_id", "review_runs.id"],
            name="review_run_sources_project_review_fkey",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "document_id", "document_version_id"],
            [
                "document_versions.project_id",
                "document_versions.document_id",
                "document_versions.id",
            ],
            name="review_run_sources_project_document_version_fkey",
        ),
    )

    # 3. requirements
    op.create_table(
        "requirements",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("created_by_review_run_id", sa.Uuid(), nullable=True),
        sa.Column("origin_key", sa.String(128), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="draft"),
        sa.Column("current_version", sa.Integer(), nullable=False, default=1),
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
        sa.CheckConstraint("current_version >= 1", name="requirements_current_version_check"),
        sa.CheckConstraint(
            "status in ("
            "'draft','needs_clarification','confirmed','rejected','superseded','implemented'"
            ")",
            name="requirements_status_check",
        ),
        sa.UniqueConstraint("project_id", "id", name="requirements_project_id_id_unique"),
        sa.ForeignKeyConstraint(
            ["project_id"], ["projects.id"], name="requirements_project_id_fkey"
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "created_by_review_run_id"],
            ["review_runs.project_id", "review_runs.id"],
            name="requirements_created_by_review_run_fkey",
        ),
    )
    op.create_index("requirements_project_id_idx", "requirements", ["project_id"])
    # 部分唯一索引：created_by_review_run_id 非空
    op.create_index(
        "requirements_origin_key_non_null_unique",
        "requirements",
        ["project_id", "created_by_review_run_id", "origin_key"],
        unique=True,
        postgresql_where=sa.text("created_by_review_run_id IS NOT NULL"),
    )
    # 部分唯一索引：created_by_review_run_id 为空
    op.create_index(
        "requirements_origin_key_null_unique",
        "requirements",
        ["project_id", "origin_key"],
        unique=True,
        postgresql_where=sa.text("created_by_review_run_id IS NULL"),
    )

    # 4. requirement_versions
    op.create_table(
        "requirement_versions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("requirement_id", sa.Uuid(), nullable=False),
        sa.Column("review_run_id", sa.Uuid(), nullable=True),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("requirement_type", sa.String(32), nullable=False),
        sa.Column("user_role", sa.String(200), nullable=True),
        sa.Column("scenario", sa.Text(), nullable=True),
        sa.Column("expected_behavior", sa.Text(), nullable=True),
        sa.Column("business_rules", postgresql.JSONB(), nullable=True),
        sa.Column("acceptance_criteria", postgresql.JSONB(), nullable=True),
        sa.Column("risk_level", sa.String(16), nullable=False, server_default="medium"),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.CheckConstraint("version_number >= 1", name="requirement_versions_version_number_check"),
        sa.CheckConstraint(
            "requirement_type in ("
            "'functional','business_rule','permission','non_functional','data','integration'"
            ")",
            name="requirement_versions_type_check",
        ),
        sa.CheckConstraint(
            "risk_level in ('low','medium','high','critical')",
            name="requirement_versions_risk_level_check",
        ),
        sa.CheckConstraint(
            "confidence IS NULL OR (confidence >= 0.0 AND confidence <= 1.0)",
            name="requirement_versions_confidence_check",
        ),
        sa.UniqueConstraint(
            "requirement_id",
            "version_number",
            name="requirement_versions_requirement_version_unique",
        ),
        sa.UniqueConstraint("project_id", "id", name="requirement_versions_project_id_id_unique"),
        sa.UniqueConstraint(
            "project_id",
            "requirement_id",
            "id",
            name="requirement_versions_project_requirement_id_unique",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "requirement_id"],
            ["requirements.project_id", "requirements.id"],
            name="requirement_versions_project_requirement_fkey",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "review_run_id"],
            ["review_runs.project_id", "review_runs.id"],
            name="requirement_versions_project_review_run_fkey",
        ),
    )

    # 5. evidence
    op.create_table(
        "evidence",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("review_run_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("document_version_id", sa.Uuid(), nullable=False),
        sa.Column("chunk_id", sa.Uuid(), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("text_snapshot", sa.Text(), nullable=False),
        sa.Column("reference_snapshot", sa.Text(), nullable=False),
        sa.Column("source_type", sa.String(32), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=True),
        sa.Column("slide_number", sa.Integer(), nullable=True),
        sa.Column("sheet_name", sa.Text(), nullable=True),
        sa.Column("cell_range", sa.Text(), nullable=True),
        sa.Column("heading_path", postgresql.JSONB(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.CheckConstraint("chunk_index >= 0", name="evidence_chunk_index_check"),
        sa.CheckConstraint(
            "page_number IS NULL OR page_number > 0",
            name="evidence_page_number_check",
        ),
        sa.CheckConstraint(
            "slide_number IS NULL OR slide_number > 0",
            name="evidence_slide_number_check",
        ),
        sa.UniqueConstraint("review_run_id", "chunk_id", name="evidence_review_run_chunk_unique"),
        sa.UniqueConstraint("project_id", "id", name="evidence_project_id_id_unique"),
        sa.ForeignKeyConstraint(
            ["project_id", "review_run_id"],
            ["review_runs.project_id", "review_runs.id"],
            name="evidence_project_review_fkey",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "document_id", "document_version_id"],
            [
                "document_versions.project_id",
                "document_versions.document_id",
                "document_versions.id",
            ],
            name="evidence_project_document_version_fkey",
        ),
    )

    # 6. requirement_version_evidence
    op.create_table(
        "requirement_version_evidence",
        sa.Column("project_id", sa.Uuid(), primary_key=True),
        sa.Column("requirement_version_id", sa.Uuid(), primary_key=True),
        sa.Column("evidence_id", sa.Uuid(), primary_key=True),
        sa.Column("relation", sa.String(16), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.CheckConstraint(
            "relation in ('supports','refutes','context')",
            name="requirement_version_evidence_relation_check",
        ),
        sa.UniqueConstraint(
            "requirement_version_id",
            "evidence_id",
            name="rve_requirement_version_evidence_unique",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "requirement_version_id"],
            [
                "requirement_versions.project_id",
                "requirement_versions.id",
            ],
            name="rve_project_requirement_version_fkey",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "evidence_id"],
            ["evidence.project_id", "evidence.id"],
            name="rve_project_evidence_fkey",
        ),
    )


def downgrade() -> None:
    """按反向顺序删除六张表。"""
    op.drop_table("requirement_version_evidence")
    op.drop_table("evidence")
    op.drop_table("requirement_versions")
    op.drop_table("requirements")
    op.drop_table("review_run_sources")
    op.drop_table("review_runs")
