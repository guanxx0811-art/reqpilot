"""ORM metadata 恰好 4 张业务表，且关键时间字段为 timestamptz。"""

from __future__ import annotations

from reqpilot.infrastructure.database.models import Base


def test_metadata_has_four_business_tables() -> None:
    names = set(Base.metadata.tables.keys())
    assert names == {"projects", "documents", "document_versions", "document_chunks"}


def test_document_chunk_created_at_is_timestamptz() -> None:
    col = Base.metadata.tables["document_chunks"].columns["created_at"]
    assert col.type.timezone is True


def test_document_versions_processing_started_at_is_timestamptz() -> None:
    col = Base.metadata.tables["document_versions"].columns["processing_started_at"]
    assert col.type.timezone is True
