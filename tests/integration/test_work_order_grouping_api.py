"""WorkOrder Grouping API 集成测试——Preview、Confirm、Snapshots。"""

from __future__ import annotations

from collections.abc import Callable
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from reqpilot.infrastructure.database.models.brainstorm_session import (
    BrainstormSessionRecord,
)
from reqpilot.infrastructure.database.models.user_story import UserStoryRecord
from reqpilot.infrastructure.database.models.user_story_version import (
    UserStoryVersionRecord,
)
from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork


def _setup_session_and_story(
    db_session: object,
    client: TestClient,
) -> tuple[str, str, str]:
    """创建 session + story + version 并返回字符串 ID。"""
    from reqpilot.domain.projects.entity import Project
    from reqpilot.infrastructure.database.repositories.project_repository import (
        SqlAlchemyProjectRepository,
    )

    proj_repo = SqlAlchemyProjectRepository(db_session)  # type: ignore[arg-type]
    project = proj_repo.create(Project(name="api-test-proj"))

    session_id = uuid4()
    story_id = uuid4()
    version_id = uuid4()

    db_session.add(BrainstormSessionRecord(  # type: ignore[union-attr]
        id=session_id,
        project_id=project.id,
        mode="project_bound",
        title="api-test-session",
    ))
    db_session.flush()  # type: ignore[union-attr]

    story = UserStoryRecord(
        id=story_id,
        session_id=session_id,
        project_id=project.id,
        story_number=1,
        status="confirmed",
        adopted_version_id=None,
    )
    db_session.add(story)  # type: ignore[union-attr]
    db_session.flush()  # type: ignore[union-attr]

    db_session.add(UserStoryVersionRecord(  # type: ignore[union-attr]
        id=version_id,
        story_id=story_id,
        version_number=1,
        title="API 测试故事",
        user_role="用户",
        goal="目标",
        business_value="价值",
        change_source="ai_generation",
        acceptance_criteria=["AC1", "AC2"],
    ))
    db_session.flush()  # type: ignore[union-attr]
    story.adopted_version_id = version_id
    db_session.flush()  # type: ignore[union-attr]

    return str(session_id), str(story_id), str(version_id)


def test_preview_endpoint_returns_200(
    client: TestClient,
    db_session: object,
) -> None:
    session_id, story_id, _ = _setup_session_and_story(db_session, client)

    resp = client.post(
        f"/brainstorm/sessions/{session_id}/work-order-grouping/preview",
        json={"story_ids": [story_id]},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "source_fingerprint" in data
    assert len(data["groups"]) == 1
    assert data["groups"][0]["suggested_title"] == "API 测试故事"


def test_preview_temporary_session_returns_403(
    client: TestClient,
    db_session: object,
) -> None:
    from reqpilot.domain.projects.entity import Project
    from reqpilot.infrastructure.database.repositories.project_repository import (
        SqlAlchemyProjectRepository,
    )

    proj_repo = SqlAlchemyProjectRepository(db_session)  # type: ignore[arg-type]
    project = proj_repo.create(Project(name="tmp-proj"))

    session_id = uuid4()
    story_id = uuid4()
    version_id = uuid4()

    db_session.add(BrainstormSessionRecord(  # type: ignore[union-attr]
        id=session_id,
        project_id=None,
        mode="exploratory",
        title="tmp-session",
    ))
    db_session.flush()  # type: ignore[union-attr]

    story = UserStoryRecord(
        id=story_id,
        session_id=session_id,
        project_id=None,
        story_number=1,
        status="confirmed",
        adopted_version_id=None,
    )
    db_session.add(story)  # type: ignore[union-attr]
    db_session.flush()  # type: ignore[union-attr]

    db_session.add(UserStoryVersionRecord(  # type: ignore[union-attr]
        id=version_id,
        story_id=story_id,
        version_number=1,
        title="tmp story",
        user_role="user",
        goal="goal",
        business_value="value",
        change_source="ai_generation",
        acceptance_criteria=["AC"],
    ))
    db_session.flush()  # type: ignore[union-attr]
    story.adopted_version_id = version_id
    db_session.flush()  # type: ignore[union-attr]

    resp = client.post(
        f"/brainstorm/sessions/{session_id}/work-order-grouping/preview",
        json={"story_ids": [str(story_id)]},
    )
    assert resp.status_code == 403


def test_confirm_and_create_work_orders(
    client: TestClient,
    db_session: object,
) -> None:
    session_id, story_id, version_id = _setup_session_and_story(db_session, client)

    # First get preview to obtain fingerprint
    preview_resp = client.post(
        f"/brainstorm/sessions/{session_id}/work-order-grouping/preview",
        json={"story_ids": [story_id]},
    )
    assert preview_resp.status_code == 200
    preview_data = preview_resp.json()
    fingerprint = preview_data["source_fingerprint"]

    # Then confirm
    confirm_resp = client.post(
        f"/brainstorm/sessions/{session_id}/work-orders/from-stories",
        json={
            "request_id": str(uuid4()),
            "expected_source_fingerprint": fingerprint,
            "groups": [
                {
                    "group_key": "group-001",
                    "name": "测试 WorkOrder",
                    "original_requirement": "需求描述内容",
                    "story_ids": [story_id],
                }
            ],
        },
    )
    assert confirm_resp.status_code == 201
    confirm_data = confirm_resp.json()
    assert len(confirm_data["created_work_orders"]) == 1
    assert confirm_data["snapshot_count"] == 1
    assert confirm_data["is_replay"] is False

    # Verify snapshot via read endpoint
    wo_id = confirm_data["created_work_orders"][0]["work_order_id"]
    snap_resp = client.get(f"/work-orders/{wo_id}/story-snapshots")
    assert snap_resp.status_code == 200
    snap_data = snap_resp.json()
    assert len(snap_data) == 1
    assert snap_data[0]["story_number"] == 1
    assert snap_data[0]["title"] == "API 测试故事"


def test_confirm_stale_fingerprint_returns_409(
    client: TestClient,
    db_session: object,
) -> None:
    session_id, story_id, _ = _setup_session_and_story(db_session, client)

    confirm_resp = client.post(
        f"/brainstorm/sessions/{session_id}/work-orders/from-stories",
        json={
            "request_id": str(uuid4()),
            "expected_source_fingerprint": "0000000000000000000000000000000000000000000000000000000000000000",
            "groups": [
                {
                    "group_key": "group-001",
                    "name": "测试",
                    "original_requirement": "需求",
                    "story_ids": [story_id],
                }
            ],
        },
    )
    assert confirm_resp.status_code == 409
