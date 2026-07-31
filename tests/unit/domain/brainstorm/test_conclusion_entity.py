"""结构化结论领域实体单元测试。"""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from reqpilot.domain.brainstorm.conclusion_entity import (
    StructuredConclusionItem,
    StructuredConclusionRevision,
)
from reqpilot.domain.enums import (
    ChangeSource,
    ConclusionCategory,
    ConclusionItemStatus,
    ConclusionRevisionStatus,
)


class TestStructuredConclusionItem:
    def test_create_valid_item(self) -> None:
        item = StructuredConclusionItem(
            session_id=uuid4(),
            category=ConclusionCategory.USER_ROLE,
            content="测试用户角色",
        )
        assert isinstance(item.id, UUID)
        assert item.status == ConclusionItemStatus.AI_SUGGESTED
        assert item.current_revision_number == 0
        assert item.row_version == 0
        assert item.discarded_at is None
        assert item.source_refs == []

    def test_blank_content_raises(self) -> None:
        with pytest.raises(ValueError, match="content"):
            StructuredConclusionItem(
                session_id=uuid4(),
                category=ConclusionCategory.USER_ROLE,
                content="   ",
            )

    def test_invalid_category_raises(self) -> None:
        with pytest.raises(ValueError, match="category"):
            StructuredConclusionItem(
                session_id=uuid4(),
                category="invalid",  # type: ignore[arg-type]
                content="test",
            )

    def test_negative_revision_number_raises(self) -> None:
        with pytest.raises(ValueError, match="current_revision_number"):
            StructuredConclusionItem(
                session_id=uuid4(),
                category=ConclusionCategory.USER_ROLE,
                content="test",
                current_revision_number=-1,
            )

    def test_negative_row_version_raises(self) -> None:
        with pytest.raises(ValueError, match="row_version"):
            StructuredConclusionItem(
                session_id=uuid4(),
                category=ConclusionCategory.USER_ROLE,
                content="test",
                row_version=-1,
            )

    def test_all_categories_accepted(self) -> None:
        for cat in ConclusionCategory:
            item = StructuredConclusionItem(
                session_id=uuid4(),
                category=cat,
                content=f"test {cat.value}",
            )
            assert item.category == cat


class TestStructuredConclusionRevision:
    def test_create_valid_revision(self) -> None:
        rev = StructuredConclusionRevision(
            item_id=uuid4(),
            revision_number=1,
            content_snapshot="test content",
            status_snapshot=ConclusionItemStatus.AI_SUGGESTED,
            change_source=ChangeSource.AI_EXTRACTION,
            proposed_by="ai",
        )
        assert isinstance(rev.id, UUID)
        assert rev.revision_number == 1
        assert rev.resolution_status == ConclusionRevisionStatus.PROPOSED
        assert rev.previous_revision_id is None

    def test_revision_number_less_than_1_raises(self) -> None:
        with pytest.raises(ValueError, match="revision_number"):
            StructuredConclusionRevision(
                item_id=uuid4(),
                revision_number=0,
                content_snapshot="test",
                status_snapshot=ConclusionItemStatus.AI_SUGGESTED,
                change_source=ChangeSource.AI_EXTRACTION,
                proposed_by="ai",
            )

    def test_blank_content_snapshot_raises(self) -> None:
        with pytest.raises(ValueError, match="content_snapshot"):
            StructuredConclusionRevision(
                item_id=uuid4(),
                revision_number=1,
                content_snapshot="",
                status_snapshot=ConclusionItemStatus.AI_SUGGESTED,
                change_source=ChangeSource.AI_EXTRACTION,
                proposed_by="ai",
            )

    def test_invalid_proposed_by_raises(self) -> None:
        with pytest.raises(ValueError, match="proposed_by"):
            StructuredConclusionRevision(
                item_id=uuid4(),
                revision_number=1,
                content_snapshot="test",
                status_snapshot=ConclusionItemStatus.AI_SUGGESTED,
                change_source=ChangeSource.AI_EXTRACTION,
                proposed_by="system",
            )

    def test_all_change_sources_accepted(self) -> None:
        for cs in ChangeSource:
            rev = StructuredConclusionRevision(
                item_id=uuid4(),
                revision_number=1,
                content_snapshot="test",
                status_snapshot=ConclusionItemStatus.AI_SUGGESTED,
                change_source=cs,
                proposed_by="ai",
            )
            assert rev.change_source == cs
