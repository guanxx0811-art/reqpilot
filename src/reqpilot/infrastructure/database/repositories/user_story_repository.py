"""UserStoryRepository SQLAlchemy 实现。"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from reqpilot.domain.brainstorm.story_entity import UserStory
from reqpilot.domain.enums import StoryStatus
from reqpilot.domain.errors import StoryVersionRowConflictError
from reqpilot.infrastructure.database.models.user_story import UserStoryRecord


class SqlAlchemyUserStoryRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, story: UserStory) -> UserStory:
        record = UserStoryRecord(
            id=story.id,
            session_id=story.session_id,
            project_id=story.project_id,
            origin_batch_id=story.origin_batch_id,
            story_number=story.story_number,
            status=story.status.value,
            adopted_version_id=story.adopted_version_id,
            row_version=story.row_version,
            contains_assumptions=story.contains_assumptions,
        )
        self._session.add(record)
        self._session.flush()
        return _story_to_entity(record)

    def get_by_id(self, story_id: UUID, *, project_id: UUID | None = None) -> UserStory | None:
        stmt = select(UserStoryRecord).where(UserStoryRecord.id == story_id)
        if project_id is not None:
            stmt = stmt.where(UserStoryRecord.project_id == project_id)
        record = self._session.execute(stmt).scalar_one_or_none()
        return _story_to_entity(record) if record else None

    def list_by_session(
        self,
        session_id: UUID,
        *,
        include_discarded: bool = False,
        project_id: UUID | None = None,
    ) -> Sequence[UserStory]:
        stmt = select(UserStoryRecord).where(UserStoryRecord.session_id == session_id)
        if not include_discarded:
            stmt = stmt.where(UserStoryRecord.discarded_at.is_(None))
        if project_id is not None:
            stmt = stmt.where(UserStoryRecord.project_id == project_id)
        stmt = stmt.order_by(UserStoryRecord.story_number.asc())
        records = self._session.execute(stmt).scalars().all()
        return [_story_to_entity(r) for r in records]

    def update(self, story: UserStory, *, expected_row_version: int | None = None) -> UserStory:
        stmt = select(UserStoryRecord).where(UserStoryRecord.id == story.id)
        record = self._session.execute(stmt).scalar_one_or_none()
        if record is None:
            raise ValueError(f"UserStory {story.id} 不存在")

        if expected_row_version is not None and record.row_version != expected_row_version:
            raise StoryVersionRowConflictError(
                f"Story {story.id} row_version {record.row_version} "
                f"!= expected {expected_row_version}"
            )

        record.status = story.status.value
        record.adopted_version_id = story.adopted_version_id
        record.row_version = record.row_version + 1
        record.contains_assumptions = story.contains_assumptions
        record.discarded_at = story.discarded_at
        record.updated_at = datetime.now(UTC)
        self._session.flush()
        return _story_to_entity(record)

    def get_next_story_number(self, session_id: UUID) -> int:
        stmt = select(func.coalesce(func.max(UserStoryRecord.story_number), 0)).where(
            UserStoryRecord.session_id == session_id
        )
        result = self._session.execute(stmt).scalar_one()
        return int(result) + 1

    def count_by_session(self, session_id: UUID) -> int:
        stmt = select(func.count()).where(
            UserStoryRecord.session_id == session_id,
            UserStoryRecord.discarded_at.is_(None),
        )
        result = self._session.execute(stmt).scalar_one()
        return int(result)

    def update_project_id(self, session_id: UUID, project_id: UUID) -> int:
        stmt = (
            update(UserStoryRecord)
            .where(
                UserStoryRecord.session_id == session_id,
                UserStoryRecord.project_id.is_(None),
            )
            .values(project_id=project_id)
        )
        result = self._session.execute(stmt)
        return result.rowcount  # type: ignore[no-any-return,attr-defined]


def _story_to_entity(record: UserStoryRecord) -> UserStory:
    return UserStory(
        id=record.id,
        session_id=record.session_id,
        project_id=record.project_id,
        origin_batch_id=record.origin_batch_id,
        story_number=record.story_number,
        status=StoryStatus(record.status),
        adopted_version_id=record.adopted_version_id,
        row_version=record.row_version,
        contains_assumptions=record.contains_assumptions,
        created_at=record.created_at,
        updated_at=record.updated_at,
        discarded_at=record.discarded_at,
        created_by=record.created_by,
    )
