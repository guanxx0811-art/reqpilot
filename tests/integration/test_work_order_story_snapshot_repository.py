"""WorkOrderStorySnapshotRepository 集成测试——真实 PostgreSQL。"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from reqpilot.domain.projects.entity import Project
from reqpilot.domain.work_orders.entity import WorkOrder
from reqpilot.domain.work_orders.snapshot_entity import (
    SourceRefsSnapshot,
    StorySnapshotPayload,
    WorkOrderStorySnapshot,
)
from reqpilot.infrastructure.database.models.brainstorm_session import (
    BrainstormSessionRecord,
)
from reqpilot.infrastructure.database.models.user_story import UserStoryRecord
from reqpilot.infrastructure.database.models.user_story_version import (
    UserStoryVersionRecord,
)
from reqpilot.infrastructure.database.repositories.project_repository import (
    SqlAlchemyProjectRepository,
)
from reqpilot.infrastructure.database.repositories.work_order_repository import (
    SqlAlchemyWorkOrderRepository,
)
from reqpilot.infrastructure.database.repositories.work_order_story_snapshot_repository import (
    SqlAlchemyWorkOrderStorySnapshotRepository,
)


def _create_story_and_version(db_session: object) -> tuple[object, object]:
    """在测试库中创建最小 brainstorm_session + user_story + user_story_version 行。"""
    session_id = uuid4()
    db_session.add(
        BrainstormSessionRecord(  # type: ignore[union-attr]
            id=session_id,
            mode="project_bound",
            title="test-session",
        )
    )
    db_session.flush()  # type: ignore[union-attr]

    story_id = uuid4()
    version_id = uuid4()
    # Insert story first (without FK to version), then version, then update story FK
    story = UserStoryRecord(
        id=story_id,
        session_id=session_id,
        story_number=1,
        status="confirmed",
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

    story.adopted_version_id = version_id
    db_session.flush()  # type: ignore[union-attr]
    return story_id, version_id


def _make_snapshot(
    work_order_id: object,
    story_id: object,
    story_version_id: object,
    story_number: int = 1,
    request_id: object | None = None,
) -> WorkOrderStorySnapshot:
    return WorkOrderStorySnapshot(
        work_order_id=work_order_id,  # type: ignore[arg-type]
        story_id=story_id,  # type: ignore[arg-type]
        story_version_id=story_version_id,  # type: ignore[arg-type]
        story_number=story_number,
        snapshot_payload=StorySnapshotPayload(
            title="测试故事",
            user_role="用户",
            goal="目标",
            business_value="价值",
            description="描述",
            acceptance_criteria=["AC1", "AC2"],
            business_rules=["BR1"],
            assumptions=[],
            dependencies=[],
            risks=[],
            priority=None,
            contains_assumptions=False,
            story_status="confirmed",
            version_number=1,
            change_source="ai_generation",
        ),
        source_refs_snapshot=SourceRefsSnapshot(
            items=[],
            snapshot_generated_at=datetime.now(UTC),
        ),
        request_id=request_id,  # type: ignore[arg-type]
    )


def test_create_and_get_by_work_order(db_session: object) -> None:
    proj_repo = SqlAlchemyProjectRepository(db_session)  # type: ignore[arg-type]
    wo_repo = SqlAlchemyWorkOrderRepository(db_session)  # type: ignore[arg-type]
    snap_repo = SqlAlchemyWorkOrderStorySnapshotRepository(db_session)  # type: ignore[arg-type]

    project = proj_repo.create(Project(name="test-snap"))
    wo = wo_repo.create(
        WorkOrder(
            id=uuid4(),
            project_id=project.id,
            family_id=uuid4(),
            workflow_version=1,
            name="测试",
            original_requirement="需求",
        )
    )

    sid, vid = _create_story_and_version(db_session)
    snap = _make_snapshot(wo.id, sid, vid, story_number=1)
    created = snap_repo.create(snap)
    assert created.id == snap.id
    assert created.snapshot_checksum == snap.snapshot_checksum

    results = snap_repo.list_by_work_order(wo.id)
    assert len(results) == 1
    assert results[0].story_id == sid


def test_list_by_work_order_sorted_by_story_number(db_session: object) -> None:
    proj_repo = SqlAlchemyProjectRepository(db_session)  # type: ignore[arg-type]
    wo_repo = SqlAlchemyWorkOrderRepository(db_session)  # type: ignore[arg-type]
    snap_repo = SqlAlchemyWorkOrderStorySnapshotRepository(db_session)  # type: ignore[arg-type]

    project = proj_repo.create(Project(name="test-snap2"))
    wo = wo_repo.create(
        WorkOrder(
            id=uuid4(),
            project_id=project.id,
            family_id=uuid4(),
            workflow_version=1,
            name="测试",
            original_requirement="需求",
        )
    )

    s1, v1 = _create_story_and_version(db_session)
    s2, v2 = _create_story_and_version(db_session)
    s3, v3 = _create_story_and_version(db_session)

    snap3 = _make_snapshot(wo.id, s3, v3, story_number=3)
    snap1 = _make_snapshot(wo.id, s1, v1, story_number=1)
    snap2 = _make_snapshot(wo.id, s2, v2, story_number=2)
    for s in (snap3, snap1, snap2):
        snap_repo.create(s)

    results = snap_repo.list_by_work_order(wo.id)
    assert [r.story_number for r in results] == [1, 2, 3]


def test_find_by_story_ids(db_session: object) -> None:
    proj_repo = SqlAlchemyProjectRepository(db_session)  # type: ignore[arg-type]
    wo_repo = SqlAlchemyWorkOrderRepository(db_session)  # type: ignore[arg-type]
    snap_repo = SqlAlchemyWorkOrderStorySnapshotRepository(db_session)  # type: ignore[arg-type]

    project = proj_repo.create(Project(name="test-snap3"))
    wo = wo_repo.create(
        WorkOrder(
            id=uuid4(),
            project_id=project.id,
            family_id=uuid4(),
            workflow_version=1,
            name="测试",
            original_requirement="需求",
        )
    )

    s1, v1 = _create_story_and_version(db_session)
    s2, v2 = _create_story_and_version(db_session)
    s3, v3 = _create_story_and_version(db_session)
    snap_repo.create(_make_snapshot(wo.id, s1, v1))
    snap_repo.create(_make_snapshot(wo.id, s2, v2))

    found = snap_repo.find_by_story_ids(frozenset([s1, s2]))
    assert len(found) == 2

    found_one = snap_repo.find_by_story_ids(frozenset([s1]))
    assert len(found_one) == 1

    found_none = snap_repo.find_by_story_ids(frozenset([s3]))
    assert len(found_none) == 0

    found_empty = snap_repo.find_by_story_ids(frozenset())
    assert len(found_empty) == 0


def test_unique_constraint_work_order_story(db_session: object) -> None:
    proj_repo = SqlAlchemyProjectRepository(db_session)  # type: ignore[arg-type]
    wo_repo = SqlAlchemyWorkOrderRepository(db_session)  # type: ignore[arg-type]
    snap_repo = SqlAlchemyWorkOrderStorySnapshotRepository(db_session)  # type: ignore[arg-type]

    project = proj_repo.create(Project(name="test-snap4"))
    wo = wo_repo.create(
        WorkOrder(
            id=uuid4(),
            project_id=project.id,
            family_id=uuid4(),
            workflow_version=1,
            name="测试",
            original_requirement="需求",
        )
    )

    sid, vid = _create_story_and_version(db_session)
    snap_repo.create(_make_snapshot(wo.id, sid, vid))

    from sqlalchemy.exc import IntegrityError

    with pytest.raises(IntegrityError):
        snap_repo.create(_make_snapshot(wo.id, sid, vid))
    db_session.rollback()  # type: ignore[union-attr]


def test_snapshot_checksum_reproducible(db_session: object) -> None:
    proj_repo = SqlAlchemyProjectRepository(db_session)  # type: ignore[arg-type]
    wo_repo = SqlAlchemyWorkOrderRepository(db_session)  # type: ignore[arg-type]
    snap_repo = SqlAlchemyWorkOrderStorySnapshotRepository(db_session)  # type: ignore[arg-type]

    project = proj_repo.create(Project(name="test-snap5"))
    wo1 = wo_repo.create(
        WorkOrder(
            id=uuid4(),
            project_id=project.id,
            family_id=uuid4(),
            workflow_version=1,
            name="w1",
            original_requirement="需求",
        )
    )
    wo2 = wo_repo.create(
        WorkOrder(
            id=uuid4(),
            project_id=project.id,
            family_id=uuid4(),
            workflow_version=1,
            name="w2",
            original_requirement="需求",
        )
    )

    sid, vid = _create_story_and_version(db_session)
    snap1 = _make_snapshot(wo1.id, sid, vid)
    snap2 = _make_snapshot(wo2.id, sid, vid)

    c1 = snap_repo.create(snap1)
    c2 = snap_repo.create(snap2)
    assert c1.snapshot_checksum == c2.snapshot_checksum


def test_request_id_persisted(db_session: object) -> None:
    proj_repo = SqlAlchemyProjectRepository(db_session)  # type: ignore[arg-type]
    wo_repo = SqlAlchemyWorkOrderRepository(db_session)  # type: ignore[arg-type]
    snap_repo = SqlAlchemyWorkOrderStorySnapshotRepository(db_session)  # type: ignore[arg-type]

    project = proj_repo.create(Project(name="test-snap6"))
    wo = wo_repo.create(
        WorkOrder(
            id=uuid4(),
            project_id=project.id,
            family_id=uuid4(),
            workflow_version=1,
            name="测试",
            original_requirement="需求",
        )
    )

    sid, vid = _create_story_and_version(db_session)
    req_id = uuid4()
    snap = _make_snapshot(wo.id, sid, vid, request_id=req_id)
    created = snap_repo.create(snap)
    assert created.request_id == req_id
