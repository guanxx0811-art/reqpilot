"""ProjectService。"""

from __future__ import annotations

from uuid import UUID, uuid4

from reqpilot.domain.enums import ProjectStatus
from reqpilot.domain.errors import NotFoundError
from reqpilot.domain.projects.entity import Project
from reqpilot.domain.projects.repository import ProjectOverview, ProjectRepository
from reqpilot.domain.sentinel import UNSET, Unset


class ProjectService:
    def __init__(self, project_repo: ProjectRepository) -> None:
        self._repo = project_repo

    def create_project(
        self,
        *,
        name: str,
        description: str | None = None,
        goal: str | None = None,
        tags: list[str] | None = None,
        status: str | None = None,
    ) -> Project:
        project_status = ProjectStatus(status) if status else ProjectStatus.ACTIVE
        project = Project(
            id=uuid4(),
            name=name,
            description=description,
            goal=goal,
            tags=tags or [],
            status=project_status,
        )
        return self._repo.create(project)

    def get_project(self, project_id: UUID) -> Project:
        project = self._repo.get_by_id(project_id)
        if project is None:
            raise NotFoundError(f"Project {project_id} 不存在")
        return project

    def list_projects(self, limit: int = 50, offset: int = 0) -> list[Project]:
        return list(self._repo.list(limit=limit, offset=offset))

    def update_project(
        self,
        project_id: UUID,
        *,
        name: str | Unset = UNSET,
        description: str | None | Unset = UNSET,
        goal: str | None | Unset = UNSET,
        tags: list[str] | Unset = UNSET,
        status: str | Unset = UNSET,
    ) -> Project:
        project = self._repo.get_by_id(project_id)
        if project is None:
            raise NotFoundError(f"Project {project_id} 不存在")
        status_enum = ProjectStatus(status) if not isinstance(status, Unset) else UNSET
        project.update(
            name=name,
            description=description,
            goal=goal,
            tags=tags,
            status=status_enum,
        )
        updated = self._repo.update(project)
        if updated is None:
            raise NotFoundError(f"Project {project_id} 不存在")
        return updated

    def delete_project(self, project_id: UUID) -> None:
        deleted = self._repo.soft_delete(project_id)
        if not deleted:
            raise NotFoundError(f"Project {project_id} 不存在")

    def list_project_overviews(self) -> list[ProjectOverview]:
        return list(self._repo.list_overviews())
