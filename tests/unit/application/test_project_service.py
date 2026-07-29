"""ProjectService 单元测试：使用内存 Fake Repository，不连接数据库。"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID, uuid4

import pytest

from reqpilot.application.services.project_service import ProjectService
from reqpilot.domain.enums import ProjectStatus
from reqpilot.domain.errors import NotFoundError
from reqpilot.domain.projects.entity import Project
from reqpilot.domain.sentinel import UNSET


class FakeProjectRepository:
    def __init__(self) -> None:
        self._data: dict[UUID, Project] = {}

    def create(self, project: Project) -> Project:
        self._data[project.id] = project
        return project

    def get_by_id(self, project_id: UUID) -> Project | None:
        return self._data.get(project_id)

    def list(self, limit: int = 50, offset: int = 0) -> Sequence[Project]:
        items = list(self._data.values())
        return items[offset : offset + limit]

    def update(self, project: Project) -> Project | None:
        if project.id not in self._data:
            return None
        self._data[project.id] = project
        return project

    def soft_delete(self, project_id: UUID) -> bool:
        project = self._data.get(project_id)
        if project is None:
            return False
        project.deleted_at = datetime(2024, 1, 1)
        return True


@pytest.fixture()
def service() -> ProjectService:
    return ProjectService(FakeProjectRepository())


def test_create_project_planning_status(service: ProjectService) -> None:
    """创建时提供 planning → 持久化为 planning。"""
    project = service.create_project(name="p", status="planning")
    assert project.status is ProjectStatus.PLANNING


def test_create_project_completed_status(service: ProjectService) -> None:
    """创建时提供 completed → 持久化为 completed。"""
    project = service.create_project(name="p", status="completed")
    assert project.status is ProjectStatus.COMPLETED


def test_create_project_default_active(service: ProjectService) -> None:
    """不提供 status → 默认 active。"""
    project = service.create_project(name="p")
    assert project.status is ProjectStatus.ACTIVE


def test_update_project_name_and_description(service: ProjectService) -> None:
    project = service.create_project(name="demo", description="desc")
    updated = service.update_project(project.id, name="  new  ", description="  new desc  ")
    assert updated.name == "new"
    assert updated.description == "new desc"


def test_update_project_goal(service: ProjectService) -> None:
    project = service.create_project(name="demo")
    updated = service.update_project(project.id, goal="  achieve  ")
    assert updated.goal == "achieve"


def test_update_project_tags(service: ProjectService) -> None:
    project = service.create_project(name="demo")
    updated = service.update_project(project.id, tags=["  a  ", "b", "  a "])
    assert updated.tags == ["a", "b"]


def test_update_project_description_null_clears(service: ProjectService) -> None:
    project = service.create_project(name="demo", description="desc")
    updated = service.update_project(project.id, description=None)
    assert updated.description is None


def test_update_project_description_omitted_keeps_value(
    service: ProjectService,
) -> None:
    project = service.create_project(name="demo", description="desc")
    updated = service.update_project(project.id, name="new")
    assert updated.description == "desc"


def test_update_project_status(service: ProjectService) -> None:
    project = service.create_project(name="demo")
    updated = service.update_project(project.id, status="archived")
    assert updated.status is ProjectStatus.ARCHIVED


def test_update_project_all_omitted_keeps_values(service: ProjectService) -> None:
    project = service.create_project(name="demo", description="desc", goal="g", tags=["a"])
    updated = service.update_project(
        project.id,
        name=UNSET,
        description=UNSET,
        goal=UNSET,
        tags=UNSET,
        status=UNSET,
    )
    assert updated.name == "demo"
    assert updated.description == "desc"
    assert updated.goal == "g"
    assert updated.tags == ["a"]
    assert updated.status is ProjectStatus.ACTIVE


def test_update_project_missing_raises_not_found(service: ProjectService) -> None:
    with pytest.raises(NotFoundError):
        service.update_project(uuid4(), name="new")


def test_update_project_empty_name_raises_value_error(
    service: ProjectService,
) -> None:
    project = service.create_project(name="demo")
    with pytest.raises(ValueError):
        service.update_project(project.id, name="   ")
