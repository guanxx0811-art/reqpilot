"""WorkOrderGroupingService 集成测试。"""

from __future__ import annotations

from collections.abc import Callable
from uuid import UUID, uuid4

import pytest

from reqpilot.application.services.work_order_grouping_service import (
    WorkOrderGroupingService,
)
from reqpilot.domain.errors import (
    WorkOrderGroupingAdoptedVersionRequiredError,
    WorkOrderGroupingNoStoriesError,
    WorkOrderGroupingStoryDiscardedError,
    WorkOrderGroupingStoryNotConfirmedError,
    WorkOrderGroupingStoryNotFoundError,
    WorkOrderGroupingTemporarySessionError,
)
from reqpilot.infrastructure.database.models.brainstorm_session import (
    BrainstormSessionRecord,
)
from reqpilot.infrastructure.database.models.user_story import UserStoryRecord
from reqpilot.infrastructure.database.models.user_story_version import (
    UserStoryVersionRecord,
)
from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork


def _create_session_and_story(
    db_session: object,
    mode: str = "project_bound",
    project_id: object | None = None,
    status: str = "confirmed",
    adopted: bool = True,
    discarded: bool = False,
) -> tuple[object, object, object]:
    """创建 session + user_story + user_story_version 并返回 IDs。"""
    session_id = uuid4()
    if mode == "exploratory":
        session_project_id = None
    elif project_id is not None:
        session_project_id = project_id
    else:
        from reqpilot.domain.projects.entity import Project
        from reqpilot.infrastructure.database.repositories.project_repository import (
            SqlAlchemyProjectRepository,
        )

        proj_repo = SqlAlchemyProjectRepository(db_session)  # type: ignore[arg-type]
        project = proj_repo.create(Project(name="test-proj"))
        session_project_id = project.id

    db_session.add(
        BrainstormSessionRecord(  # type: ignore[union-attr]
            id=session_id,
            project_id=session_project_id,
            mode=mode,
            title="test-session",
        )
    )
    db_session.flush()  # type: ignore[union-attr]

    story_id = uuid4()
    version_id = uuid4()
    ver_status = status if status in ("draft", "confirmed") else "draft"

    story = UserStoryRecord(
        id=story_id,
        session_id=session_id,
        project_id=session_project_id,
        story_number=1,
        status=ver_status,
        adopted_version_id=None,
    )
    db_session.add(story)  # type: ignore[union-attr]
    db_session.flush()  # type: ignore[union-attr]

    db_session.add(
        UserStoryVersionRecord(  # type: ignore[union-attr]
            id=version_id,
            story_id=story_id,
            version_number=1,
            title="测试故事",
            user_role="用户",
            goal="目标",
            business_value="价值",
            change_source="ai_generation",
            acceptance_criteria=["AC1"],
        )
    )
    db_session.flush()  # type: ignore[union-attr]

    if adopted:
        story.adopted_version_id = version_id
        db_session.flush()  # type: ignore[union-attr]

    if discarded:
        from datetime import UTC, datetime

        story.discarded_at = datetime.now(UTC)
        db_session.flush()  # type: ignore[union-attr]

    return session_id, story_id, version_id


def test_preview_one_story_per_work_order(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork], db_session: object
) -> None:
    session_id, story_id, version_id = _create_session_and_story(db_session)

    svc = WorkOrderGroupingService(uow_factory)
    preview = svc.build_preview(session_id, [story_id])

    assert len(preview.groups) == 1
    assert preview.strategy == "one_story_per_work_order"
    assert preview.groups[0].suggested_title == "测试故事"
    assert len(preview.source_fingerprint) == 64


def test_preview_no_stories_raises(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork], db_session: object
) -> None:
    session_id, _, _ = _create_session_and_story(db_session)

    svc = WorkOrderGroupingService(uow_factory)
    with pytest.raises(WorkOrderGroupingNoStoriesError):
        svc.build_preview(session_id, [])


def test_preview_story_not_found_raises(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork], db_session: object
) -> None:
    session_id, _, _ = _create_session_and_story(db_session)

    svc = WorkOrderGroupingService(uow_factory)
    with pytest.raises(WorkOrderGroupingStoryNotFoundError):
        svc.build_preview(session_id, [uuid4()])


def test_temporary_session_blocked(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork], db_session: object
) -> None:
    session_id, story_id, _ = _create_session_and_story(db_session, mode="exploratory")

    svc = WorkOrderGroupingService(uow_factory)
    with pytest.raises(WorkOrderGroupingTemporarySessionError):
        svc.build_preview(session_id, [story_id])


def test_draft_story_blocked(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork], db_session: object
) -> None:
    session_id, story_id, _ = _create_session_and_story(db_session, status="draft")

    svc = WorkOrderGroupingService(uow_factory)
    with pytest.raises(WorkOrderGroupingStoryNotConfirmedError):
        svc.build_preview(session_id, [story_id])


def test_discarded_story_blocked(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork], db_session: object
) -> None:
    session_id, story_id, _ = _create_session_and_story(db_session, discarded=True)

    svc = WorkOrderGroupingService(uow_factory)
    with pytest.raises(WorkOrderGroupingStoryDiscardedError):
        svc.build_preview(session_id, [story_id])


def test_no_adopted_version_blocked(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork], db_session: object
) -> None:
    session_id, story_id, _ = _create_session_and_story(db_session, adopted=False)

    svc = WorkOrderGroupingService(uow_factory)
    with pytest.raises(WorkOrderGroupingAdoptedVersionRequiredError):
        svc.build_preview(session_id, [story_id])


def test_fingerprint_stable(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork], db_session: object
) -> None:
    session_id, story_id, _ = _create_session_and_story(db_session)

    svc = WorkOrderGroupingService(uow_factory)
    p1 = svc.build_preview(session_id, [story_id])
    p2 = svc.build_preview(session_id, [story_id])
    assert p1.source_fingerprint == p2.source_fingerprint


def test_preview_stable_ordering(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork], db_session: object
) -> None:
    """多个 Story 时按 story_number 排序。"""
    session_id = uuid4()
    from reqpilot.domain.projects.entity import Project
    from reqpilot.infrastructure.database.repositories.project_repository import (
        SqlAlchemyProjectRepository,
    )

    proj_repo = SqlAlchemyProjectRepository(db_session)  # type: ignore[arg-type]
    project = proj_repo.create(Project(name="test-order"))
    pid = project.id

    db_session.add(
        BrainstormSessionRecord(  # type: ignore[union-attr]
            id=session_id,
            project_id=pid,
            mode="project_bound",
            title="test-order-session",
        )
    )
    db_session.flush()  # type: ignore[union-attr]

    story_ids = []
    for sn in (3, 1, 2):
        sid = uuid4()
        vid = uuid4()
        story = UserStoryRecord(
            id=sid,
            session_id=session_id,
            project_id=pid,
            story_number=sn,
            status="confirmed",
            adopted_version_id=None,
        )
        db_session.add(story)  # type: ignore[union-attr]
        db_session.flush()  # type: ignore[union-attr]

        db_session.add(
            UserStoryVersionRecord(  # type: ignore[union-attr]
                id=vid,
                story_id=sid,
                version_number=1,
                title=f"Story {sn}",
                user_role="user",
                goal="goal",
                business_value="value",
                change_source="ai_generation",
                acceptance_criteria=["AC"],
            )
        )
        db_session.flush()  # type: ignore[union-attr]
        story.adopted_version_id = vid
        db_session.flush()  # type: ignore[union-attr]
        story_ids.append(sid)

    svc = WorkOrderGroupingService(uow_factory)
    preview = svc.build_preview(session_id, story_ids)
    assert len(preview.groups) == 3
    titles = [g.suggested_title for g in preview.groups]
    assert titles == ["Story 1", "Story 2", "Story 3"]


def test_confirm_request_id_persisted_on_snapshots(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
    db_session: object,
) -> None:
    session_id, story_id, _ = _create_session_and_story(db_session)

    svc = WorkOrderGroupingService(uow_factory)
    preview = svc.build_preview(session_id, [story_id])
    fingerprint = preview.source_fingerprint

    request_id = uuid4()
    result = svc.confirm_and_create(
        session_id=session_id,
        request_id=request_id,
        expected_source_fingerprint=fingerprint,
        groups=[
            {
                "group_key": "group-001",
                "name": "Test",
                "original_requirement": "Req",
                "story_ids": [story_id],
            }
        ],
    )
    assert result["is_replay"] is False

    # Verify snapshots have request_id
    uow = uow_factory()
    with uow:
        wo_id = UUID(result["created_work_orders"][0]["work_order_id"])
        snaps = uow.work_order_story_snapshots.list_by_work_order(wo_id)
        assert len(snaps) == 1
        assert snaps[0].request_id == request_id
        assert snaps[0].request_payload_fingerprint is not None

        # Verify find_by_request_id works
        found = uow.work_order_story_snapshots.find_by_request_id(request_id)
        assert len(found) == 1
        assert found[0].story_id == story_id

        uow.commit()
