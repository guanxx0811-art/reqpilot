"""BrainstormSessionRepository 集成测试——真实 PostgreSQL。"""

from __future__ import annotations

from uuid import uuid4

import pytest

from reqpilot.domain.brainstorm.entity import BrainstormSession
from reqpilot.domain.enums import BrainstormSessionMode, BrainstormSessionStatus
from reqpilot.domain.projects.entity import Project
from reqpilot.infrastructure.database.repositories.brainstorm_session_repository import (
    SqlAlchemyBrainstormSessionRepository,
)
from reqpilot.infrastructure.database.repositories.project_repository import (
    SqlAlchemyProjectRepository,
)


def test_create_and_get_exploratory(db_session: object) -> None:
    repo = SqlAlchemyBrainstormSessionRepository(db_session)  # type: ignore[arg-type]
    session = BrainstormSession(title="临时探索")
    created = repo.create(session)
    assert created.id == session.id
    assert created.mode == BrainstormSessionMode.EXPLORATORY
    assert created.project_id is None

    fetched = repo.get_by_id(session.id)
    assert fetched is not None
    assert fetched.title == "临时探索"


def test_create_and_get_project_bound(db_session: object) -> None:
    proj_repo = SqlAlchemyProjectRepository(db_session)  # type: ignore[arg-type]
    project = proj_repo.create(Project(name="test-proj"))
    repo = SqlAlchemyBrainstormSessionRepository(db_session)  # type: ignore[arg-type]

    session = BrainstormSession(
        project_id=project.id,
        mode=BrainstormSessionMode.PROJECT_BOUND,
        title="项目会话",
    )
    created = repo.create(session)
    assert created.project_id == project.id
    assert created.mode == BrainstormSessionMode.PROJECT_BOUND

    fetched = repo.get_by_id(session.id, project_id=project.id)
    assert fetched is not None
    assert fetched.title == "项目会话"


def test_get_nonexistent_returns_none(db_session: object) -> None:
    repo = SqlAlchemyBrainstormSessionRepository(db_session)  # type: ignore[arg-type]
    assert repo.get_by_id(uuid4()) is None


def test_list_all_exploratory(db_session: object) -> None:
    repo = SqlAlchemyBrainstormSessionRepository(db_session)  # type: ignore[arg-type]
    repo.create(BrainstormSession(title="S1"))
    repo.create(BrainstormSession(title="S2"))
    results = repo.list_all()
    assert len(results) == 2


def test_list_all_project_sessions(db_session: object) -> None:
    proj_repo = SqlAlchemyProjectRepository(db_session)  # type: ignore[arg-type]
    project = proj_repo.create(Project(name="p"))
    repo = SqlAlchemyBrainstormSessionRepository(db_session)  # type: ignore[arg-type]

    repo.create(
        BrainstormSession(
            project_id=project.id,
            mode=BrainstormSessionMode.PROJECT_BOUND,
            title="P1",
        )
    )
    results = repo.list_all(project_id=project.id)
    assert len(results) == 1
    assert results[0].title == "P1"

    # 临时列表应为空
    exploratory_results = repo.list_all()
    assert len(exploratory_results) == 0


def test_update_title(db_session: object) -> None:
    repo = SqlAlchemyBrainstormSessionRepository(db_session)  # type: ignore[arg-type]
    session = repo.create(BrainstormSession(title="旧标题"))
    session.title = "新标题"
    updated = repo.update(session)
    assert updated.title == "新标题"


def test_archive_and_restore(db_session: object) -> None:
    repo = SqlAlchemyBrainstormSessionRepository(db_session)  # type: ignore[arg-type]
    session = repo.create(BrainstormSession(title="测试"))
    session.archive()
    updated = repo.update(session)
    assert updated.status == BrainstormSessionStatus.ARCHIVED

    updated.restore()
    restored = repo.update(updated)
    assert restored.status == BrainstormSessionStatus.ACTIVE


def test_delete(db_session: object) -> None:
    repo = SqlAlchemyBrainstormSessionRepository(db_session)  # type: ignore[arg-type]
    session = repo.create(BrainstormSession(title="待删除"))
    repo.delete(session.id)
    assert repo.get_by_id(session.id) is None


def test_cross_project_isolation(db_session: object) -> None:
    proj_repo = SqlAlchemyProjectRepository(db_session)  # type: ignore[arg-type]
    p1 = proj_repo.create(Project(name="p1"))
    p2 = proj_repo.create(Project(name="p2"))
    repo = SqlAlchemyBrainstormSessionRepository(db_session)  # type: ignore[arg-type]

    s = repo.create(
        BrainstormSession(
            project_id=p1.id,
            mode=BrainstormSessionMode.PROJECT_BOUND,
            title="P1 会话",
        )
    )

    # 用 p1 可读到
    assert repo.get_by_id(s.id, project_id=p1.id) is not None
    # 用 p2 不可读到
    assert repo.get_by_id(s.id, project_id=p2.id) is None
