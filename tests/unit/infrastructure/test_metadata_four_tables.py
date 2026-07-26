"""ORM metadata 恰好 10 张业务表，且关键时间字段为 timestamptz。"""

from __future__ import annotations

from reqpilot.infrastructure.database.models import Base

_EXPECTED_TABLES = {
    "projects",
    "documents",
    "document_versions",
    "document_chunks",
    "review_runs",
    "review_run_sources",
    "requirements",
    "requirement_versions",
    "evidence",
    "requirement_version_evidence",
}


def test_metadata_has_ten_business_tables() -> None:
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
