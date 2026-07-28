"""P5-B5：Issue、AnalysisDecision、ActionItem、ModelCall 持久化。

Revision ID: 0006
Revises: 0005
Create Date: 2026-07-28
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ISSUE_CATEGORIES = (
    "'direct_conflict','version_conflict','permission_conflict',"
    "'data_privacy_conflict','ambiguity','missing_exception',"
    "'missing_acceptance_criteria','insufficient_evidence',"
    "'prompt_injection_risk'"
)


def upgrade() -> None:
    # ── issues ──
    op.create_table(
        "issues",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("review_run_id", sa.Uuid(), nullable=False),
        sa.Column("category", sa.String(64), nullable=False),
        sa.Column("severity", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="open"),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("origin_key", sa.String(128), nullable=False),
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
            f"category IN ({_ISSUE_CATEGORIES})",
            name="issues_category_check",
        ),
        sa.CheckConstraint(
            "severity IN ('low','medium','high','critical')",
            name="issues_severity_check",
        ),
        sa.CheckConstraint(
            "status IN ('open','resolved','dismissed')",
            name="issues_status_check",
        ),
        sa.CheckConstraint(
            "char_length(title) BETWEEN 1 AND 200",
            name="issues_title_length_check",
        ),
        sa.CheckConstraint(
            "char_length(description) BETWEEN 1 AND 4000",
            name="issues_description_length_check",
        ),
        sa.CheckConstraint(
            "char_length(origin_key) BETWEEN 1 AND 128",
            name="issues_origin_key_length_check",
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], name="issues_project_id_fkey"),
        sa.ForeignKeyConstraint(
            ["project_id", "review_run_id"],
            ["review_runs.project_id", "review_runs.id"],
            name="issues_project_review_run_fkey",
        ),
        sa.UniqueConstraint("project_id", "id", name="issues_project_id_id_unique"),
        sa.UniqueConstraint(
            "project_id",
            "review_run_id",
            "origin_key",
            name="issues_project_run_origin_key_unique",
        ),
    )
    op.create_index("issues_project_run_idx", "issues", ["project_id", "review_run_id"])
    op.create_index(
        "issues_origin_key_idx", "issues", ["project_id", "review_run_id", "origin_key"]
    )

    # ── issue_requirement_versions ──
    op.create_table(
        "issue_requirement_versions",
        sa.Column("project_id", sa.Uuid(), primary_key=True),
        sa.Column("issue_id", sa.Uuid(), primary_key=True),
        sa.Column("requirement_version_id", sa.Uuid(), primary_key=True),
        sa.ForeignKeyConstraint(
            ["project_id", "issue_id"],
            ["issues.project_id", "issues.id"],
            name="irv_project_issue_fkey",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "requirement_version_id"],
            ["requirement_versions.project_id", "requirement_versions.id"],
            name="irv_project_version_fkey",
        ),
        sa.UniqueConstraint(
            "project_id",
            "issue_id",
            "requirement_version_id",
            name="irv_project_issue_version_unique",
        ),
    )

    # ── issue_evidence ──
    op.create_table(
        "issue_evidence",
        sa.Column("project_id", sa.Uuid(), primary_key=True),
        sa.Column("issue_id", sa.Uuid(), primary_key=True),
        sa.Column("evidence_id", sa.Uuid(), primary_key=True),
        sa.ForeignKeyConstraint(
            ["project_id", "issue_id"],
            ["issues.project_id", "issues.id"],
            name="ie_project_issue_fkey",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "evidence_id"],
            ["evidence.project_id", "evidence.id"],
            name="ie_project_evidence_fkey",
        ),
        sa.UniqueConstraint(
            "project_id",
            "issue_id",
            "evidence_id",
            name="ie_project_issue_evidence_unique",
        ),
    )

    # ── analysis_decisions ──
    op.create_table(
        "analysis_decisions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("review_run_id", sa.Uuid(), nullable=False),
        sa.Column("origin_key", sa.String(128), nullable=False),
        sa.Column("summary", sa.String(500), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("recommendation", sa.Text(), nullable=True),
        sa.Column("risk_level", sa.String(16), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.CheckConstraint(
            "risk_level IN ('low','medium','high','critical')",
            name="analysis_decisions_risk_check",
        ),
        sa.CheckConstraint(
            "char_length(summary) BETWEEN 1 AND 500",
            name="analysis_decisions_summary_length_check",
        ),
        sa.CheckConstraint(
            "char_length(rationale) BETWEEN 1 AND 4000",
            name="analysis_decisions_rationale_length_check",
        ),
        sa.CheckConstraint(
            "recommendation IS NULL OR char_length(recommendation) BETWEEN 1 AND 2000",
            name="analysis_decisions_recommendation_length_check",
        ),
        sa.CheckConstraint(
            "char_length(origin_key) BETWEEN 1 AND 128",
            name="analysis_decisions_origin_key_length_check",
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], name="ad_project_id_fkey"),
        sa.ForeignKeyConstraint(
            ["project_id", "review_run_id"],
            ["review_runs.project_id", "review_runs.id"],
            name="ad_project_review_run_fkey",
        ),
        sa.UniqueConstraint("project_id", "id", name="ad_project_id_id_unique"),
        sa.UniqueConstraint(
            "project_id",
            "review_run_id",
            "origin_key",
            name="ad_project_run_origin_key_unique",
        ),
    )
    op.create_index("ad_project_run_idx", "analysis_decisions", ["project_id", "review_run_id"])

    # ── analysis_decision_issues ──
    op.create_table(
        "analysis_decision_issues",
        sa.Column("project_id", sa.Uuid(), primary_key=True),
        sa.Column("analysis_decision_id", sa.Uuid(), primary_key=True),
        sa.Column("issue_id", sa.Uuid(), primary_key=True),
        sa.ForeignKeyConstraint(
            ["project_id", "analysis_decision_id"],
            ["analysis_decisions.project_id", "analysis_decisions.id"],
            name="adi_project_decision_fkey",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "issue_id"],
            ["issues.project_id", "issues.id"],
            name="adi_project_issue_fkey",
        ),
        sa.UniqueConstraint(
            "project_id",
            "analysis_decision_id",
            "issue_id",
            name="adi_project_decision_issue_unique",
        ),
    )

    # ── action_items ──
    op.create_table(
        "action_items",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("review_run_id", sa.Uuid(), nullable=False),
        sa.Column("origin_key", sa.String(128), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="open"),
        sa.Column("source_issue_id", sa.Uuid(), nullable=True),
        sa.Column("source_analysis_decision_id", sa.Uuid(), nullable=True),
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
            "status IN ('open','completed','dismissed')",
            name="action_items_status_check",
        ),
        sa.CheckConstraint(
            "char_length(description) BETWEEN 1 AND 2000",
            name="action_items_description_length_check",
        ),
        sa.CheckConstraint(
            "char_length(origin_key) BETWEEN 1 AND 128",
            name="action_items_origin_key_length_check",
        ),
        sa.CheckConstraint(
            "source_issue_id IS NOT NULL OR source_analysis_decision_id IS NOT NULL",
            name="action_items_source_check",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"], ["projects.id"], name="action_items_project_id_fkey"
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "review_run_id"],
            ["review_runs.project_id", "review_runs.id"],
            name="action_items_project_review_run_fkey",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "source_issue_id"],
            ["issues.project_id", "issues.id"],
            name="action_items_source_issue_fkey",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "source_analysis_decision_id"],
            ["analysis_decisions.project_id", "analysis_decisions.id"],
            name="action_items_source_decision_fkey",
        ),
        sa.UniqueConstraint("project_id", "id", name="action_items_project_id_id_unique"),
        sa.UniqueConstraint(
            "project_id",
            "review_run_id",
            "origin_key",
            name="action_items_project_run_origin_key_unique",
        ),
    )
    op.create_index("action_items_project_run_idx", "action_items", ["project_id", "review_run_id"])

    # ── model_calls ──
    op.create_table(
        "model_calls",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("project_id", sa.Uuid(), nullable=True),
        sa.Column("review_run_id", sa.Uuid(), nullable=True),
        sa.Column("workflow_execution_id", sa.Uuid(), nullable=True),
        sa.Column("provider", sa.String(64), nullable=False),
        sa.Column("model", sa.String(128), nullable=False),
        sa.Column("model_role", sa.String(32), nullable=False),
        sa.Column("prompt_version", sa.String(64), nullable=False),
        sa.Column("operation", sa.String(128), nullable=False),
        sa.Column("prompt_tokens", sa.Integer(), nullable=True),
        sa.Column("completion_tokens", sa.Integer(), nullable=True),
        sa.Column("total_tokens", sa.Integer(), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("schema_valid", sa.Boolean(), nullable=False),
        sa.Column("error_type", sa.String(128), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.CheckConstraint(
            "status IN ('succeeded','failed')",
            name="model_calls_status_check",
        ),
        sa.CheckConstraint(
            "prompt_tokens IS NULL OR prompt_tokens >= 0",
            name="model_calls_prompt_tokens_check",
        ),
        sa.CheckConstraint(
            "completion_tokens IS NULL OR completion_tokens >= 0",
            name="model_calls_completion_tokens_check",
        ),
        sa.CheckConstraint(
            "total_tokens IS NULL OR total_tokens >= 0",
            name="model_calls_total_tokens_check",
        ),
        sa.CheckConstraint("latency_ms >= 0", name="model_calls_latency_check"),
        sa.CheckConstraint(
            "(status = 'succeeded' AND error_type IS NULL) "
            "OR (status = 'failed' AND error_type IS NOT NULL)",
            name="model_calls_status_error_consistency_check",
        ),
    )
    op.create_index("model_calls_project_idx", "model_calls", ["project_id"])
    op.create_index("model_calls_review_run_idx", "model_calls", ["review_run_id"])
    op.create_index("model_calls_workflow_execution_idx", "model_calls", ["workflow_execution_id"])
    op.create_index("model_calls_created_at_idx", "model_calls", ["created_at"])


def downgrade() -> None:
    op.drop_table("model_calls")
    op.drop_table("action_items")
    op.drop_table("analysis_decision_issues")
    op.drop_table("analysis_decisions")
    op.drop_table("issue_evidence")
    op.drop_table("issue_requirement_versions")
    op.drop_table("issues")
