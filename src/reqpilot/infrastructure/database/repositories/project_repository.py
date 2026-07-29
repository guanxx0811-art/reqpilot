"""ProjectRepository SQLAlchemy 实现。"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from reqpilot.domain.enums import ProjectStatus
from reqpilot.domain.projects.entity import Project
from reqpilot.domain.projects.repository import ProjectOverview
from reqpilot.infrastructure.database.models.document import DocumentRecord
from reqpilot.infrastructure.database.models.project import ProjectRecord
from reqpilot.infrastructure.database.models.requirement import RequirementRecord
from reqpilot.infrastructure.database.models.review_run import ReviewRunRecord


class SqlAlchemyProjectRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, project: Project) -> Project:
        record = ProjectRecord(
            id=project.id,
            name=project.name,
            description=project.description,
            goal=project.goal,
            tags=project.tags,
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
        record.goal = project.goal
        record.tags = project.tags  # type: ignore[assignment]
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

    def list_overviews(self) -> Sequence[ProjectOverview]:
        """批量返回未软删除项目的聚合概览，单次查询完成。

        统计口径：
        - document_count：未软删除的文档数量
        - requirement_count：未软删除的需求数量
        - confirmed_requirement_count：status='confirmed' 且未软删除的需求数量
        - pending_review_count：处于 'awaiting_review' 状态的 ReviewRun 数量
          （ReviewRun 没有 deleted_at，因此只按 status 过滤）
        """
        doc_count = (
            select(func.count(DocumentRecord.id))
            .where(
                DocumentRecord.project_id == ProjectRecord.id,
                DocumentRecord.deleted_at.is_(None),
            )
            .correlate(ProjectRecord)
            .scalar_subquery()
        )

        req_count = (
            select(func.count(RequirementRecord.id))
            .where(
                RequirementRecord.project_id == ProjectRecord.id,
                RequirementRecord.deleted_at.is_(None),
            )
            .correlate(ProjectRecord)
            .scalar_subquery()
        )

        confirmed_req_count = (
            select(func.count(RequirementRecord.id))
            .where(
                RequirementRecord.project_id == ProjectRecord.id,
                RequirementRecord.status == "confirmed",
                RequirementRecord.deleted_at.is_(None),
            )
            .correlate(ProjectRecord)
            .scalar_subquery()
        )

        pending_review_count = (
            select(func.count(ReviewRunRecord.id))
            .where(
                ReviewRunRecord.project_id == ProjectRecord.id,
                ReviewRunRecord.status == "awaiting_review",
            )
            .correlate(ProjectRecord)
            .scalar_subquery()
        )

        stmt = (
            select(
                ProjectRecord,
                doc_count.label("document_count"),
                req_count.label("requirement_count"),
                pending_review_count.label("pending_review_count"),
                confirmed_req_count.label("confirmed_requirement_count"),
            )
            .where(ProjectRecord.deleted_at.is_(None))
            .order_by(ProjectRecord.updated_at.desc(), ProjectRecord.id)
        )

        rows = self._session.execute(stmt).all()
        return [
            ProjectOverview(
                project=_to_entity(row[0]),
                document_count=row.document_count,
                requirement_count=row.requirement_count,
                pending_review_count=row.pending_review_count,
                confirmed_requirement_count=row.confirmed_requirement_count,
            )
            for row in rows
        ]


def _to_entity(record: ProjectRecord) -> Project:
    tags: list[str] = [str(t) for t in record.tags] if record.tags else []
    return Project(
        id=record.id,
        name=record.name,
        description=record.description,
        goal=record.goal,
        tags=tags,
        status=ProjectStatus(record.status),
        created_at=record.created_at,
        updated_at=record.updated_at,
        deleted_at=record.deleted_at,
    )
