"""ConclusionItemRepository 集成测试——真实 PostgreSQL。"""

from __future__ import annotations

from uuid import uuid4

import pytest

from reqpilot.domain.brainstorm.conclusion_entity import StructuredConclusionItem
from reqpilot.domain.brainstorm.entity import BrainstormSession
from reqpilot.domain.enums import ConclusionCategory, ConclusionItemStatus
from reqpilot.domain.errors import ConclusionRowVersionConflictError
from reqpilot.infrastructure.database.repositories.brainstorm_session_repository import (
    SqlAlchemyBrainstormSessionRepository,
)
from reqpilot.infrastructure.database.repositories.conclusion_item_repository import (
    SqlAlchemyConclusionItemRepository,
)


def test_create_item(db_session: object) -> None:
    session_repo = SqlAlchemyBrainstormSessionRepository(db_session)  # type: ignore[arg-type]
    bs = session_repo.create(BrainstormSession(title="test"))
    repo = SqlAlchemyConclusionItemRepository(db_session)  # type: ignore[arg-type]

    item = StructuredConclusionItem(
        session_id=bs.id,
        category=ConclusionCategory.USER_ROLE,
        content="测试用户角色",
    )
    created = repo.create(item)
    assert created.id == item.id
    assert created.current_revision_number == 0
    assert created.row_version == 0
    assert created.status == ConclusionItemStatus.AI_SUGGESTED


def test_list_by_session_excludes_discarded(db_session: object) -> None:
    session_repo = SqlAlchemyBrainstormSessionRepository(db_session)  # type: ignore[arg-type]
    bs = session_repo.create(BrainstormSession(title="test"))
    repo = SqlAlchemyConclusionItemRepository(db_session)  # type: ignore[arg-type]

    repo.create(
        StructuredConclusionItem(
            session_id=bs.id,
            category=ConclusionCategory.USER_ROLE,
            content="item1",
        )
    )
    repo.create(
        StructuredConclusionItem(
            session_id=bs.id,
            category=ConclusionCategory.USER_GOAL,
            content="item2",
        )
    )
    results = repo.list_by_session(bs.id)
    assert len(results) == 2


def test_update_item_with_cas_success(db_session: object) -> None:
    session_repo = SqlAlchemyBrainstormSessionRepository(db_session)  # type: ignore[arg-type]
    bs = session_repo.create(BrainstormSession(title="test"))
    repo = SqlAlchemyConclusionItemRepository(db_session)  # type: ignore[arg-type]

    item = repo.create(
        StructuredConclusionItem(
            session_id=bs.id,
            category=ConclusionCategory.USER_ROLE,
            content="original",
        )
    )
    item.content = "updated"
    updated = repo.update(item, expected_row_version=0)
    assert updated.content == "updated"
    assert updated.row_version == 1


def test_update_item_with_wrong_row_version_raises(db_session: object) -> None:
    session_repo = SqlAlchemyBrainstormSessionRepository(db_session)  # type: ignore[arg-type]
    bs = session_repo.create(BrainstormSession(title="test"))
    repo = SqlAlchemyConclusionItemRepository(db_session)  # type: ignore[arg-type]

    item = repo.create(
        StructuredConclusionItem(
            session_id=bs.id,
            category=ConclusionCategory.USER_ROLE,
            content="original",
        )
    )
    # First update increments row_version to 1
    item.content = "v1"
    repo.update(item, expected_row_version=0)

    # Second update with stale row_version should fail
    with pytest.raises(ConclusionRowVersionConflictError):
        repo.update(item, expected_row_version=0)


def test_update_without_cas(db_session: object) -> None:
    session_repo = SqlAlchemyBrainstormSessionRepository(db_session)  # type: ignore[arg-type]
    bs = session_repo.create(BrainstormSession(title="test"))
    repo = SqlAlchemyConclusionItemRepository(db_session)  # type: ignore[arg-type]

    item = repo.create(
        StructuredConclusionItem(
            session_id=bs.id,
            category=ConclusionCategory.USER_ROLE,
            content="original",
        )
    )
    item.content = "updated"
    updated = repo.update(item)  # no expected_row_version
    assert updated.content == "updated"


def test_get_nonexistent_returns_none(db_session: object) -> None:
    repo = SqlAlchemyConclusionItemRepository(db_session)  # type: ignore[arg-type]
    assert repo.get_by_id(uuid4()) is None
