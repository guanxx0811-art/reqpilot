"""BrainstormSessionService 集成测试——真实 PostgreSQL。"""

from __future__ import annotations

from collections.abc import Callable
from uuid import uuid4

import pytest

from reqpilot.application.services.brainstorm_session_service import (
    BrainstormSessionService,
)
from reqpilot.domain.enums import BrainstormSessionMode, BrainstormSessionStatus
from reqpilot.domain.errors import (
    NotFoundError,
    SessionAlreadyBoundError,
    SessionNotFoundError,
)
from reqpilot.domain.projects.entity import Project
from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork


def test_create_exploratory_session(uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
    service = BrainstormSessionService(uow_factory)
    session = service.create_session(title="临时探索")
    assert session.mode == BrainstormSessionMode.EXPLORATORY
    assert session.project_id is None
    assert session.title == "临时探索"


def test_create_project_session(uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
    # 先创建项目
    with uow_factory() as uow:
        project = uow.projects.create(Project(name="p"))
        uow.commit()

    service = BrainstormSessionService(uow_factory)
    session = service.create_session(project_id=project.id, title="项目会话")
    assert session.mode == BrainstormSessionMode.PROJECT_BOUND
    assert session.project_id == project.id


def test_create_session_with_nonexistent_project_raises(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
) -> None:
    service = BrainstormSessionService(uow_factory)
    with pytest.raises(NotFoundError):
        service.create_session(project_id=uuid4(), title="不存在项目")


def test_list_exploratory_isolation(uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
    service = BrainstormSessionService(uow_factory)
    service.create_session(title="S1")
    service.create_session(title="S2")

    results = service.list_sessions()
    assert len(results) == 2

    # project_id 传具体 UUID 时不会列出临时会话
    results_p = service.list_sessions(project_id=uuid4())
    assert len(results_p) == 0


def test_bind_project_once(uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
    with uow_factory() as uow:
        project = uow.projects.create(Project(name="p"))
        uow.commit()

    service = BrainstormSessionService(uow_factory)
    session = service.create_session(title="临时")
    assert session.project_id is None

    bound = service.bind_project(session.id, project.id)
    assert bound.project_id == project.id
    assert bound.mode == BrainstormSessionMode.PROJECT_BOUND

    # 再次绑定应抛错
    with pytest.raises(SessionAlreadyBoundError):
        service.bind_project(session.id, project.id)


def test_archive_and_restore_roundtrip(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
) -> None:
    service = BrainstormSessionService(uow_factory)
    session = service.create_session(title="test")

    archived = service.archive_session(session.id)
    assert archived.status == BrainstormSessionStatus.ARCHIVED

    restored = service.restore_session(session.id)
    assert restored.status == BrainstormSessionStatus.ACTIVE


def test_update_title(uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
    service = BrainstormSessionService(uow_factory)
    session = service.create_session(title="旧")

    updated = service.update_title(session.id, "新标题")
    assert updated.title == "新标题"


def test_delete_session(uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
    service = BrainstormSessionService(uow_factory)
    session = service.create_session(title="待删除")

    service.delete_session(session.id)
    with pytest.raises(SessionNotFoundError):
        service.get_session(session.id)


def test_get_nonexistent_session_raises(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
) -> None:
    service = BrainstormSessionService(uow_factory)
    with pytest.raises(SessionNotFoundError):
        service.get_session(uuid4())
