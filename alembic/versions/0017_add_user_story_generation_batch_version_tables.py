"""add generation_batches, user_stories, user_story_versions, user_story_source_refs

Revision ID: 0017
Revises: 0016
Create Date: 2026-07-31
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_GB_GENERATION_KIND_VALUES = "'initial','regenerate_all','regenerate_selected'"
_GB_STATUS_VALUES = "'completed'"
_US_STATUS_VALUES = "'draft','confirmed','discarded'"
_USV_CHANGE_SOURCE_VALUES = (
    "'ai_generation','ai_regeneration','ai_refinement',"
    "'user_edit','user_created','split','merge'"
)
_USSR_FIELD_NAME_VALUES = (
    "'title','user_role','goal','business_value','description',"
    "'acceptance_criteria','business_rules','assumptions','dependencies','risks'"
)
_USSR_SOURCE_TYPE_VALUES = (
    "'user_message','project_document','requirement_version','ai_inference'"
)


def upgrade() -> None:
    # ── Step 1：generation_batches ──
    op.create_table(
        "generation_batches",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=True),
        sa.Column("skill_run_id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("generation_intent_id", sa.Uuid(), nullable=False),
        sa.Column("batch_number", sa.Integer(), nullable=False),
        sa.Column("generation_kind", sa.String(32), nullable=False),
        sa.Column(
            "source_conclusion_snapshot",
            JSONB,
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "unresolved_summary",
            JSONB,
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "assumptions_acknowledged",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "status",
            sa.String(16),
            nullable=False,
            server_default="completed",
        ),
        sa.Column("story_count", sa.Integer(), nullable=False),
        sa.Column(
            "payload_fingerprint",
            sa.String(64),
            nullable=False,
            server_default="",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.PrimaryKeyConstraint("id", name="gb_pkey"),
        sa.CheckConstraint(
            f"generation_kind IN ({_GB_GENERATION_KIND_VALUES})",
            name="gb_generation_kind_check",
        ),
        sa.CheckConstraint(
            f"status IN ({_GB_STATUS_VALUES})", name="gb_status_check"
        ),
        sa.CheckConstraint(
            "batch_number >= 1", name="gb_batch_number_check"
        ),
        sa.CheckConstraint(
            "story_count >= 1", name="gb_story_count_check"
        ),
        sa.ForeignKeyConstraint(
            ["session_id"], ["brainstorm_sessions.id"], name="gb_session_id_fkey"
        ),
        sa.ForeignKeyConstraint(
            ["skill_run_id"], ["skill_runs.id"], name="gb_skill_run_id_fkey"
        ),
        sa.ForeignKeyConstraint(
            ["project_id"], ["projects.id"], name="gb_project_id_fkey"
        ),
        sa.UniqueConstraint(
            "session_id", "batch_number", name="gb_session_batch_unique"
        ),
        sa.Index("gb_request_id_idx", "request_id"),
        sa.Index("gb_session_id_idx", "session_id"),
    )

    # ── Step 2：user_stories（先不加 adopted_version_id FK）──
    op.create_table(
        "user_stories",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=True),
        sa.Column("origin_batch_id", sa.Uuid(), nullable=True),
        sa.Column("story_number", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.String(16),
            nullable=False,
            server_default="draft",
        ),
        sa.Column("adopted_version_id", sa.Uuid(), nullable=True),
        sa.Column(
            "row_version",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "contains_assumptions",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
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
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.PrimaryKeyConstraint("id", name="us_pkey"),
        sa.CheckConstraint(
            f"status IN ({_US_STATUS_VALUES})", name="us_status_check"
        ),
        sa.CheckConstraint(
            "story_number >= 1", name="us_story_number_check"
        ),
        sa.ForeignKeyConstraint(
            ["session_id"], ["brainstorm_sessions.id"], name="us_session_id_fkey"
        ),
        sa.ForeignKeyConstraint(
            ["origin_batch_id"], ["generation_batches.id"],
            name="us_origin_batch_id_fkey",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"], ["projects.id"], name="us_project_id_fkey"
        ),
        sa.UniqueConstraint(
            "session_id", "story_number", name="us_session_story_unique"
        ),
        sa.Index("us_session_id_idx", "session_id"),
        sa.Index("us_project_id_idx", "project_id"),
        sa.Index("us_status_idx", "status"),
        sa.Index("us_row_version_idx", "id", "row_version"),
    )

    # ── Step 3：user_story_versions ──
    op.create_table(
        "user_story_versions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("story_id", sa.Uuid(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("user_role", sa.Text(), nullable=False),
        sa.Column("goal", sa.Text(), nullable=False),
        sa.Column("business_value", sa.Text(), nullable=False),
        sa.Column(
            "description", sa.Text(), nullable=False, server_default=""
        ),
        sa.Column(
            "acceptance_criteria",
            JSONB,
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "business_rules",
            JSONB,
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "assumptions",
            JSONB,
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "dependencies",
            JSONB,
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "risks",
            JSONB,
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("priority", sa.String(16), nullable=True),
        sa.Column("change_source", sa.String(32), nullable=False),
        sa.Column(
            "change_reason", sa.Text(), nullable=False, server_default=""
        ),
        sa.Column("source_batch_id", sa.Uuid(), nullable=True),
        sa.Column("source_skill_run_id", sa.Uuid(), nullable=True),
        sa.Column("source_story_ids", JSONB, nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.PrimaryKeyConstraint("id", name="usv_pkey"),
        sa.CheckConstraint(
            f"change_source IN ({_USV_CHANGE_SOURCE_VALUES})",
            name="usv_change_source_check",
        ),
        sa.CheckConstraint(
            "version_number >= 1", name="usv_version_number_check"
        ),
        sa.ForeignKeyConstraint(
            ["story_id"], ["user_stories.id"], name="usv_story_id_fkey"
        ),
        sa.ForeignKeyConstraint(
            ["source_batch_id"], ["generation_batches.id"],
            name="usv_source_batch_id_fkey",
        ),
        sa.ForeignKeyConstraint(
            ["source_skill_run_id"], ["skill_runs.id"],
            name="usv_source_skill_run_id_fkey",
        ),
        sa.UniqueConstraint(
            "story_id", "version_number", name="usv_story_version_unique"
        ),
        sa.Index("usv_story_id_idx", "story_id"),
        sa.Index("usv_story_version_idx", "story_id", "version_number"),
    )

    # ── Step 4：user_story_source_refs ──
    op.create_table(
        "user_story_source_refs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("story_version_id", sa.Uuid(), nullable=False),
        sa.Column("field_name", sa.String(32), nullable=False),
        sa.Column("source_type", sa.String(32), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("source_version_id", sa.Uuid(), nullable=True),
        sa.Column("message_id", sa.Uuid(), nullable=True),
        sa.Column("conclusion_item_id", sa.Uuid(), nullable=True),
        sa.Column("conclusion_revision_id", sa.Uuid(), nullable=True),
        sa.Column(
            "display_label", sa.String(300), nullable=False, server_default=""
        ),
        sa.Column("locator", sa.Text(), nullable=True),
        sa.Column(
            "is_inference",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("unavailable_snapshot", JSONB, nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.PrimaryKeyConstraint("id", name="ussr_pkey"),
        sa.CheckConstraint(
            f"field_name IN ({_USSR_FIELD_NAME_VALUES})",
            name="ussr_field_name_check",
        ),
        sa.CheckConstraint(
            f"source_type IN ({_USSR_SOURCE_TYPE_VALUES})",
            name="ussr_source_type_check",
        ),
        sa.ForeignKeyConstraint(
            ["story_version_id"], ["user_story_versions.id"],
            name="ussr_version_id_fkey",
        ),
        sa.Index("ussr_version_id_idx", "story_version_id"),
        sa.Index("ussr_field_name_idx", "story_version_id", "field_name"),
    )

    # ── Step 5：追加 user_stories.adopted_version_id FK ──
    op.create_foreign_key(
        "us_adopted_version_id_fkey",
        "user_stories",
        "user_story_versions",
        ["adopted_version_id"],
        ["id"],
    )


def downgrade() -> None:
    # 逆向：先删除 adopted_version FK，再按创建逆序删表
    op.drop_constraint(
        "us_adopted_version_id_fkey", "user_stories", type_="foreignkey"
    )
    op.drop_table("user_story_source_refs")
    op.drop_table("user_story_versions")
    op.drop_table("user_stories")
    op.drop_table("generation_batches")
