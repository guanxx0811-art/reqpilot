"""ORM metadata 包含所有 Migration 0001–0019 业务表，且关键时间字段为 timestamptz。"""

from __future__ import annotations

from reqpilot.infrastructure.database.models import Base

_EXPECTED_TABLES = {
    "brainstorm_messages",
    "brainstorm_sessions",
    "generation_batches",
    "session_context_selections",
    "skill_runs",
    "structured_conclusion_items",
    "structured_conclusion_revisions",
    "user_stories",
    "user_story_source_refs",
    "user_story_versions",
    "work_order_edit_locks",
    "work_order_review_decisions",
    "work_order_review_submissions",
    "work_order_save_requests",
    "action_items",
    "analysis_decision_issues",
    "analysis_decisions",
    "document_chunks",
    "document_versions",
    "documents",
    "evidence",
    "issue_evidence",
    "issue_requirement_versions",
    "issues",
    "model_calls",
    "projects",
    "requirement_version_evidence",
    "requirement_versions",
    "requirements",
    "review_decisions",
    "review_run_sources",
    "review_runs",
    "review_workflow_executions",
    "work_order_document_versions",
    "work_order_story_snapshots",
    "work_orders",
}


def test_metadata_has_all_business_tables() -> None:
    """验证 Base.metadata 包含所有 Migration 业务表。"""
    names = set(Base.metadata.tables.keys())
    assert names == _EXPECTED_TABLES


def test_document_chunk_created_at_is_timestamptz() -> None:
    col = Base.metadata.tables["document_chunks"].columns["created_at"]
    assert col.type.timezone is True


def test_document_versions_processing_started_at_is_timestamptz() -> None:
    col = Base.metadata.tables["document_versions"].columns["processing_started_at"]
    assert col.type.timezone is True


def test_review_runs_created_at_is_timestamptz() -> None:
    col = Base.metadata.tables["review_runs"].columns["created_at"]
    assert col.type.timezone is True


def test_review_runs_processing_started_at_is_timestamptz() -> None:
    col = Base.metadata.tables["review_runs"].columns["processing_started_at"]
    assert col.type.timezone is True


def test_evidence_created_at_is_timestamptz() -> None:
    col = Base.metadata.tables["evidence"].columns["created_at"]
    assert col.type.timezone is True
