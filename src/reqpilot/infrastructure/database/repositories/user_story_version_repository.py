"""UserStoryVersionRepository SQLAlchemy 实现。"""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from reqpilot.domain.brainstorm.story_entity import UserStoryVersion
from reqpilot.domain.enums import StoryChangeSource
from reqpilot.infrastructure.database.models.user_story_version import UserStoryVersionRecord


class SqlAlchemyUserStoryVersionRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, version: UserStoryVersion) -> UserStoryVersion:
        record = UserStoryVersionRecord(
            id=version.id,
            story_id=version.story_id,
            version_number=version.version_number,
            title=version.title,
            user_role=version.user_role,
            goal=version.goal,
            business_value=version.business_value,
            description=version.description,
            acceptance_criteria=version.acceptance_criteria,
            business_rules=version.business_rules,
            assumptions=version.assumptions,
            dependencies=version.dependencies,
            risks=version.risks,
            priority=version.priority,
            change_source=version.change_source.value,
            change_reason=version.change_reason,
            source_batch_id=version.source_batch_id,
            source_skill_run_id=version.source_skill_run_id,
            source_story_ids=version.source_story_ids,
        )
        self._session.add(record)
        self._session.flush()
        return _version_to_entity(record)

    def get_by_id(self, version_id: UUID) -> UserStoryVersion | None:
        stmt = select(UserStoryVersionRecord).where(UserStoryVersionRecord.id == version_id)
        record = self._session.execute(stmt).scalar_one_or_none()
        return _version_to_entity(record) if record else None

    def list_by_story(self, story_id: UUID) -> Sequence[UserStoryVersion]:
        stmt = (
            select(UserStoryVersionRecord)
            .where(UserStoryVersionRecord.story_id == story_id)
            .order_by(UserStoryVersionRecord.version_number.desc())
        )
        records = self._session.execute(stmt).scalars().all()
        return [_version_to_entity(r) for r in records]

    def get_by_story_and_number(
        self, story_id: UUID, version_number: int
    ) -> UserStoryVersion | None:
        stmt = select(UserStoryVersionRecord).where(
            UserStoryVersionRecord.story_id == story_id,
            UserStoryVersionRecord.version_number == version_number,
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _version_to_entity(record) if record else None

    def get_next_version_number(self, story_id: UUID) -> int:
        stmt = select(func.coalesce(func.max(UserStoryVersionRecord.version_number), 0)).where(
            UserStoryVersionRecord.story_id == story_id
        )
        result = self._session.execute(stmt).scalar_one()
        return int(result) + 1

    def get_version_for_story(self, story_id: UUID, version_id: UUID) -> UserStoryVersion | None:
        stmt = select(UserStoryVersionRecord).where(
            UserStoryVersionRecord.story_id == story_id,
            UserStoryVersionRecord.id == version_id,
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _version_to_entity(record) if record else None


def _version_to_entity(record: UserStoryVersionRecord) -> UserStoryVersion:
    return UserStoryVersion(
        id=record.id,
        story_id=record.story_id,
        version_number=record.version_number,
        title=record.title,
        user_role=record.user_role,
        goal=record.goal,
        business_value=record.business_value,
        description=record.description,
        acceptance_criteria=(
            list(record.acceptance_criteria) if isinstance(record.acceptance_criteria, list) else []
        ),
        business_rules=(
            list(record.business_rules) if isinstance(record.business_rules, list) else []
        ),
        assumptions=(list(record.assumptions) if isinstance(record.assumptions, list) else []),
        dependencies=(list(record.dependencies) if isinstance(record.dependencies, list) else []),
        risks=list(record.risks) if isinstance(record.risks, list) else [],
        priority=record.priority,
        change_source=StoryChangeSource(record.change_source),
        change_reason=record.change_reason,
        source_batch_id=record.source_batch_id,
        source_skill_run_id=record.source_skill_run_id,
        source_story_ids=(
            list(record.source_story_ids) if isinstance(record.source_story_ids, list) else None
        ),
        created_at=record.created_at,
        created_by=record.created_by,
    )
