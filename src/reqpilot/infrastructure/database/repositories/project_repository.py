"""ProjectRepository SQLAlchemy 实现。"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from reqpilot.domain.enums import ProjectStatus
from reqpilot.domain.projects.entity import Project
from reqpilot.infrastructure.database.models.project import ProjectRecord


class SqlAlchemyProjectRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, project: Project) -> Project:
        record = ProjectRecord(
            id=project.id,
            name=project.name,
            description=project.description,
            status=project.status.value,
        )
        self._session.add(record)
        self._session.flush()
        return _to_entity(record)

    def get_by_id(self, project_id: UUID) -> Project | None:
        stmt = select(ProjectRecord).where(
            ProjectRecord.id == project_id,
            ProjectRecord.deleted_at.is_(None),
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _to_entity(record) if record else None

    def list(self, limit: int = 50, offset: int = 0) -> Sequence[Project]:
        stmt = (
            select(ProjectRecord)
            .where(ProjectRecord.deleted_at.is_(None))
            .order_by(ProjectRecord.created_at.desc(), ProjectRecord.id)
            .limit(limit)
            .offset(offset)
        )
        records = self._session.execute(stmt).scalars().all()
        return [_to_entity(r) for r in records]

    def update(self, project: Project) -> Project | None:
        stmt = select(ProjectRecord).where(
            ProjectRecord.id == project.id,
            ProjectRecord.deleted_at.is_(None),
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        if record is None:
            return None
        record.name = project.name
        record.description = project.description
        record.status = project.status.value
        record.updated_at = datetime.now(UTC)
        self._session.flush()
        return _to_entity(record)

    def soft_delete(self, project_id: UUID) -> bool:
        stmt = select(ProjectRecord).where(
            ProjectRecord.id == project_id,
            ProjectRecord.deleted_at.is_(None),
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        if record is None:
            return False
        now = datetime.now(UTC)
        record.deleted_at = now
        record.updated_at = now
        self._session.flush()
        return True


def _to_entity(record: ProjectRecord) -> Project:
    return Project(
        id=record.id,
        name=record.name,
        description=record.description,
        status=ProjectStatus(record.status),
        created_at=record.created_at,
        updated_at=record.updated_at,
        deleted_at=record.deleted_at,
    )
