"""add session_context_selections, structured_conclusion_items, structured_conclusion_revisions

Revision ID: 0016
Revises: 0015
Create Date: 2026-07-31
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SCCS_RESOURCE_TYPE_VALUES = "'project_document','requirement_version'"
_SCCS_STATUS_VALUES = "'active','removed'"
_SCCI_CATEGORY_VALUES = (
    "'user_role','user_goal','business_value','scenario',"
    "'in_scope','out_of_scope','business_rule','exception_path',"
    "'constraint','dependency','risk','assumption',"
    "'clarification_question','discussion_conclusion','story_readiness'"
)
_SCCI_STATUS_VALUES = "'confirmed','ai_suggested','needs_clarification'"
_SCCR_CHANGE_SOURCE_VALUES = (
    "'ai_extraction','user_edit','user_confirmation',"
    "'user_discard','clarification_resolution','retry_extraction'"
)
_SCCR_RESOLUTION_STATUS_VALUES = "'proposed','adopted','rejected'"
_SCCR_PROPOSED_BY_VALUES = "'ai','user'"


def upgrade() -> None:
    # ── session_context_selections ──
    op.create_table(
        "session_context_selections",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("resource_type", sa.String(32), nullable=False),
        sa.Column("resource_id", sa.Uuid(), nullable=False),
        sa.Column("resource_version_id", sa.Uuid(), nullable=True),
        sa.Column("display_label", sa.String(300), nullable=False, server_default=""),
        sa.Column("status", sa.String(16), nullable=False, server_default="active"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.PrimaryKeyConstraint("id", name="sccs_pkey"),
        sa.CheckConstraint(
            f"resource_type IN ({_SCCS_RESOURCE_TYPE_VALUES})",
            name="sccs_resource_type_check",
        ),
        sa.CheckConstraint(
            f"status IN ({_SCCS_STATUS_VALUES})",
            name="sccs_status_check",
        ),
        sa.ForeignKeyConstraint(
            ["session_id"], ["brainstorm_sessions.id"], name="sccs_session_id_fkey"
        ),
        sa.ForeignKeyConstraint(
            ["project_id"], ["projects.id"], name="sccs_project_id_fkey"
        ),
        sa.Index("sccs_session_id_idx", "session_id"),
    )
    # Partial unique index：每个 session 每种资源最多一个 active 选择
    op.create_index(
        "sccs_session_resource_unique",
        "session_context_selections",
        ["session_id", "resource_type", "resource_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active'"),
    )

    # ── structured_conclusion_items ──
    op.create_table(
        "structured_conclusion_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("category", sa.String(32), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "status", sa.String(32), nullable=False, server_default="ai_suggested"
        ),
        sa.Column(
            "source_refs", JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")
        ),
        sa.Column(
            "assumptions_marker",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "current_revision_number",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "row_version", sa.Integer(), nullable=False, server_default="0"
        ),
        sa.Column(
            "sort_order", sa.Integer(), nullable=False, server_default="0"
        ),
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
        sa.Column("discarded_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="scci_pkey"),
        sa.CheckConstraint(
            f"category IN ({_SCCI_CATEGORY_VALUES})",
            name="scci_category_check",
        ),
        sa.CheckConstraint(
            f"status IN ({_SCCI_STATUS_VALUES})",
            name="scci_status_check",
        ),
        sa.ForeignKeyConstraint(
            ["session_id"], ["brainstorm_sessions.id"], name="scci_session_id_fkey"
        ),
        sa.Index("scci_session_id_idx", "session_id"),
        sa.Index("scci_category_idx", "category"),
        sa.Index("scci_row_version_idx", "id", "row_version"),
    )

    # ── structured_conclusion_revisions ──
    op.create_table(
        "structured_conclusion_revisions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("revision_number", sa.Integer(), nullable=False),
        sa.Column("previous_revision_id", sa.Uuid(), nullable=True),
        sa.Column("content_snapshot", sa.Text(), nullable=False),
        sa.Column("status_snapshot", sa.String(32), nullable=False),
        sa.Column(
            "source_refs_snapshot",
            JSONB,
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("change_source", sa.String(32), nullable=False),
        sa.Column(
            "change_reason", sa.Text(), nullable=False, server_default=""
        ),
        sa.Column(
            "resolution_status",
            sa.String(16),
            nullable=False,
            server_default="proposed",
        ),
        sa.Column("proposed_by", sa.String(16), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column("adopted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="sccr_pkey"),
        sa.CheckConstraint(
            f"change_source IN ({_SCCR_CHANGE_SOURCE_VALUES})",
            name="sccr_change_source_check",
        ),
        sa.CheckConstraint(
            f"resolution_status IN ({_SCCR_RESOLUTION_STATUS_VALUES})",
            name="sccr_resolution_status_check",
        ),
        sa.CheckConstraint(
            f"proposed_by IN ({_SCCR_PROPOSED_BY_VALUES})",
            name="sccr_proposed_by_check",
        ),
        sa.CheckConstraint(
            "revision_number >= 1", name="sccr_revision_number_check"
        ),
        sa.ForeignKeyConstraint(
            ["item_id"],
            ["structured_conclusion_items.id"],
            name="sccr_item_fkey",
        ),
        sa.ForeignKeyConstraint(
            ["previous_revision_id"],
            ["structured_conclusion_revisions.id"],
            name="sccr_previous_revision_fkey",
        ),
        sa.UniqueConstraint(
            "item_id", "revision_number", name="sccr_item_revision_unique"
        ),
        sa.Index("sccr_item_id_idx", "item_id"),
        sa.Index("sccr_item_revision_idx", "item_id", "revision_number"),
    )


def downgrade() -> None:
    op.drop_table("structured_conclusion_revisions")
    op.drop_table("structured_conclusion_items")
    op.drop_table("session_context_selections")
