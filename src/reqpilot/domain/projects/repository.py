"""Project Repository 协议。"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from reqpilot.domain.projects.entity import Project


class ProjectRepository(Protocol):
    def create(self, project: Project) -> Project: ...
    def get_by_id(self, project_id: UUID) -> Project | None: ...
    def list(self, limit: int = 50, offset: int = 0) -> Sequence[Project]: ...
    def update(self, project: Project) -> Project | None: ...
    def soft_delete(self, project_id: UUID) -> bool: ...
