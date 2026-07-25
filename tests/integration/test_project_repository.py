"""ProjectRepository 集成测试。"""

from __future__ import annotations

from reqpilot.domain.projects.entity import Project
from reqpilot.infrastructure.database.repositories.project_repository import (
    SqlAlchemyProjectRepository,
)


def test_create_and_get(db_session: object) -> None:
    repo = SqlAlchemyProjectRepository(db_session)  # type: ignore[arg-type]
    project = repo.create(Project(name="demo"))
    fetched = repo.get_by_id(project.id)
    assert fetched is not None
    assert fetched.name == "demo"


def test_soft_delete_excludes_from_get(db_session: object) -> None:
    repo = SqlAlchemyProjectRepository(db_session)  # type: ignore[arg-type]
    project = repo.create(Project(name="demo"))
    assert repo.soft_delete(project.id) is True
    assert repo.get_by_id(project.id) is None


def test_soft_delete_twice_returns_false(db_session: object) -> None:
    repo = SqlAlchemyProjectRepository(db_session)  # type: ignore[arg-type]
    project = repo.create(Project(name="demo"))
    assert repo.soft_delete(project.id) is True
    assert repo.soft_delete(project.id) is False


def test_list_returns_active_only(db_session: object) -> None:
    repo = SqlAlchemyProjectRepository(db_session)  # type: ignore[arg-type]
    a = repo.create(Project(name="a"))
    repo.create(Project(name="b"))
    repo.soft_delete(a.id)
    names = {p.name for p in repo.list()}
    assert names == {"b"}


def test_update_changes_fields(db_session: object) -> None:
    repo = SqlAlchemyProjectRepository(db_session)  # type: ignore[arg-type]
    project = repo.create(Project(name="demo"))
    project.name = "updated"
    updated = repo.update(project)
    assert updated is not None
    assert updated.name == "updated"
