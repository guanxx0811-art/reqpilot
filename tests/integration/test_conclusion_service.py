"""ConclusionService 集成测试——真实 PostgreSQL。"""

from __future__ import annotations

from collections.abc import Callable
from uuid import uuid4

import pytest

from reqpilot.application.services.conclusion_service import ConclusionService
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
from reqpilot.domain.errors import (
    ConclusionNotFoundError,
    ConclusionRowVersionConflictError,
    RevisionAlreadyResolvedError,
)
from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork


def _make_item(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
) -> StructuredConclusionItem:
    with uow_factory() as uow:
        session = BrainstormSession(title="test")
        bs = uow.brainstorm_sessions.create(session)
        item = StructuredConclusionItem(
            session_id=bs.id,
            category=ConclusionCategory.USER_ROLE,
            content="initial content",
            status=ConclusionItemStatus.AI_SUGGESTED,
        )
        created = uow.conclusion_items.create(item)
        uow.commit()
        return created


def _make_service(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
) -> ConclusionService:
    return ConclusionService(uow_factory)


def test_list_items(uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
    item = _make_item(uow_factory)
    svc = _make_service(uow_factory)
    items = svc.list_items(item.session_id)
    assert len(items) == 1
    assert items[0].id == item.id


def test_confirm_item(uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
    item = _make_item(uow_factory)
    svc = _make_service(uow_factory)

    confirmed = svc.confirm_item(item.id, expected_row_version=0)
    assert confirmed.status == ConclusionItemStatus.CONFIRMED
    assert confirmed.current_revision_number == 1

    revisions = svc.get_revisions(item.id)
    assert len(revisions) == 1
    assert revisions[0].change_source == ChangeSource.USER_CONFIRMATION


def test_confirm_already_confirmed_raises(uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
    item = _make_item(uow_factory)
    svc = _make_service(uow_factory)
    svc.confirm_item(item.id, expected_row_version=0)

    with pytest.raises(ConclusionNotFoundError):
        svc.confirm_item(item.id, expected_row_version=1)


def test_edit_item(uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
    item = _make_item(uow_factory)
    svc = _make_service(uow_factory)

    edited = svc.edit_item(
        item.id,
        content="updated content",
        expected_row_version=0,
        change_reason="test edit",
    )
    assert edited.content == "updated content"
    assert edited.current_revision_number == 1
    assert edited.row_version == 1

    revisions = svc.get_revisions(item.id)
    assert len(revisions) == 1
    assert revisions[0].change_source == ChangeSource.USER_EDIT


def test_edit_with_wrong_row_version_raises(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
) -> None:
    item = _make_item(uow_factory)
    svc = _make_service(uow_factory)

    with pytest.raises(ConclusionRowVersionConflictError):
        svc.edit_item(item.id, content="x", expected_row_version=99)


def test_discard_item(uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
    item = _make_item(uow_factory)
    svc = _make_service(uow_factory)

    discarded = svc.discard_item(item.id, expected_row_version=0)
    assert discarded.discarded_at is not None

    # 默认列表不包含已废弃
    items = svc.list_items(item.session_id)
    assert len(items) == 0

    # include_discarded 可查看
    items = svc.list_items(item.session_id, include_discarded=True)
    assert len(items) == 1


def test_adopt_and_reject_revision(uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
    item = _make_item(uow_factory)
    svc = _make_service(uow_factory)

    # 先确认 item，然后 AI 会产生一个 candidate revision
    svc.confirm_item(item.id, expected_row_version=0)

    # 模拟 AI 产生 proposal
    with uow_factory() as uow:
        rev = StructuredConclusionRevision(
            item_id=item.id,
            revision_number=2,
            content_snapshot="ai proposed update",
            status_snapshot=ConclusionItemStatus.CONFIRMED,
            change_source=ChangeSource.AI_EXTRACTION,
            proposed_by="ai",
            resolution_status=ConclusionRevisionStatus.PROPOSED,
        )
        created_rev = uow.conclusion_revisions.create(rev)
        uow.commit()

    # 测试拒绝
    rejected = svc.reject_revision(created_rev.id)
    assert rejected.resolution_status == ConclusionRevisionStatus.REJECTED

    # 不能重复拒绝
    with pytest.raises(RevisionAlreadyResolvedError):
        svc.reject_revision(created_rev.id)


def test_resolve_clarification(uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
    with uow_factory() as uow:
        session = BrainstormSession(title="test")
        bs = uow.brainstorm_sessions.create(session)
        item = StructuredConclusionItem(
            session_id=bs.id,
            category=ConclusionCategory.CLARIFICATION_QUESTION,
            content="需要澄清的事项",
            status=ConclusionItemStatus.NEEDS_CLARIFICATION,
        )
        created = uow.conclusion_items.create(item)
        uow.commit()

    svc = _make_service(uow_factory)
    resolved = svc.resolve_clarification(
        created.id,
        resolution_content="已解决：确认xxx",
        expected_row_version=0,
    )
    assert resolved.status == ConclusionItemStatus.CONFIRMED
    assert resolved.content == "已解决：确认xxx"

    revisions = svc.get_revisions(created.id)
    assert len(revisions) == 1
    assert revisions[0].change_source == ChangeSource.CLARIFICATION_RESOLUTION


def test_get_item_not_found(uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
    svc = _make_service(uow_factory)
    with pytest.raises(ConclusionNotFoundError):
        svc.get_item(uuid4())
