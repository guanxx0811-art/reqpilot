"""Project Repository 协议。"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from reqpilot.domain.projects.entity import Project


class ProjectOverview:
    """Project 聚合概览——含统计计数字段，不包含最近活动。"""

    def __init__(
        self,
        project: Project,
        document_count: int,
        requirement_count: int,
        pending_review_count: int,
        confirmed_requirement_count: int,
    ) -> None:
        self.project = project
        self.document_count = document_count
        self.requirement_count = requirement_count
        self.pending_review_count = pending_review_count
        self.confirmed_requirement_count = confirmed_requirement_count


class ProjectRepository(Protocol):
    def create(self, project: Project) -> Project: ...
    def get_by_id(self, project_id: UUID) -> Project | None: ...
    def list(self, limit: int = 50, offset: int = 0) -> Sequence[Project]: ...
    def update(self, project: Project) -> Project | None: ...
    def soft_delete(self, project_id: UUID) -> bool: ...
    def list_overviews(self) -> Sequence[ProjectOverview]: ...
