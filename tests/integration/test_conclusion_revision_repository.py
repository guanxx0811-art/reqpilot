"""ConclusionRevisionRepository 集成测试——真实 PostgreSQL。"""

from __future__ import annotations

import pytest

from reqpilot.domain.brainstorm.conclusion_entity import (
    StructuredConclusionItem,
    StructuredConclusionRevision,
)
from reqpilot.domain.brainstorm.entity import BrainstormSession
from reqpilot.domain.enums import (
    ChangeSource,
    ConclusionCategory,
    ConclusionItemStatus,
    ConclusionRevisionStatus,
)
from reqpilot.domain.errors import RevisionAlreadyResolvedError
from reqpilot.infrastructure.database.repositories.brainstorm_session_repository import (
    SqlAlchemyBrainstormSessionRepository,
)
from reqpilot.infrastructure.database.repositories.conclusion_item_repository import (
    SqlAlchemyConclusionItemRepository,
)
from reqpilot.infrastructure.database.repositories.conclusion_revision_repository import (
    SqlAlchemyConclusionRevisionRepository,
)


def _setup_item(db_session: object) -> StructuredConclusionItem:
    """创建测试用的 session 和 item，返回 item。"""
    session_repo = SqlAlchemyBrainstormSessionRepository(db_session)  # type: ignore[arg-type]
    bs = session_repo.create(BrainstormSession(title="test"))
    item_repo = SqlAlchemyConclusionItemRepository(db_session)  # type: ignore[arg-type]
    return item_repo.create(
        StructuredConclusionItem(
            session_id=bs.id,
            category=ConclusionCategory.USER_ROLE,
            content="initial",
        )
    )


def test_create_revision(db_session: object) -> None:
    item = _setup_item(db_session)
    repo = SqlAlchemyConclusionRevisionRepository(db_session)  # type: ignore[arg-type]

    rev = StructuredConclusionRevision(
        item_id=item.id,
        revision_number=1,
        content_snapshot="new content",
        status_snapshot=ConclusionItemStatus.AI_SUGGESTED,
        change_source=ChangeSource.AI_EXTRACTION,
        proposed_by="ai",
    )
    created = repo.create(rev)
    assert created.revision_number == 1
    assert created.resolution_status == ConclusionRevisionStatus.PROPOSED


def test_list_by_item_ordered(db_session: object) -> None:
    item = _setup_item(db_session)
    repo = SqlAlchemyConclusionRevisionRepository(db_session)  # type: ignore[arg-type]

    repo.create(
        StructuredConclusionRevision(
            item_id=item.id,
            revision_number=1,
            content_snapshot="v1",
            status_snapshot=ConclusionItemStatus.AI_SUGGESTED,
            change_source=ChangeSource.AI_EXTRACTION,
            proposed_by="ai",
        )
    )
    repo.create(
        StructuredConclusionRevision(
            item_id=item.id,
            revision_number=2,
            content_snapshot="v2",
            status_snapshot=ConclusionItemStatus.CONFIRMED,
            change_source=ChangeSource.USER_CONFIRMATION,
            proposed_by="user",
        )
    )
    revisions = repo.list_by_item(item.id)
    assert len(revisions) == 2
    assert revisions[0].revision_number == 1
    assert revisions[1].revision_number == 2


def test_get_by_item_and_number(db_session: object) -> None:
    item = _setup_item(db_session)
    repo = SqlAlchemyConclusionRevisionRepository(db_session)  # type: ignore[arg-type]

    repo.create(
        StructuredConclusionRevision(
            item_id=item.id,
            revision_number=1,
            content_snapshot="test",
            status_snapshot=ConclusionItemStatus.AI_SUGGESTED,
            change_source=ChangeSource.AI_EXTRACTION,
            proposed_by="ai",
        )
    )
    found = repo.get_by_item_and_number(item.id, 1)
    assert found is not None
    assert found.revision_number == 1


def test_update_resolution_adopt(db_session: object) -> None:
    item = _setup_item(db_session)
    repo = SqlAlchemyConclusionRevisionRepository(db_session)  # type: ignore[arg-type]

    rev = repo.create(
        StructuredConclusionRevision(
            item_id=item.id,
            revision_number=1,
            content_snapshot="test",
            status_snapshot=ConclusionItemStatus.AI_SUGGESTED,
            change_source=ChangeSource.AI_EXTRACTION,
            proposed_by="ai",
        )
    )
    rev.resolution_status = ConclusionRevisionStatus.ADOPTED
    from datetime import UTC, datetime

    rev.adopted_at = datetime.now(UTC)
    updated = repo.update_resolution(rev)
    assert updated.resolution_status == ConclusionRevisionStatus.ADOPTED
    assert updated.adopted_at is not None


def test_update_resolution_twice_raises(db_session: object) -> None:
    item = _setup_item(db_session)
    repo = SqlAlchemyConclusionRevisionRepository(db_session)  # type: ignore[arg-type]

    rev = repo.create(
        StructuredConclusionRevision(
            item_id=item.id,
            revision_number=1,
            content_snapshot="test",
            status_snapshot=ConclusionItemStatus.AI_SUGGESTED,
            change_source=ChangeSource.AI_EXTRACTION,
            proposed_by="ai",
        )
    )
    rev.resolution_status = ConclusionRevisionStatus.ADOPTED
    repo.update_resolution(rev)

    with pytest.raises(RevisionAlreadyResolvedError):
        repo.update_resolution(rev)
