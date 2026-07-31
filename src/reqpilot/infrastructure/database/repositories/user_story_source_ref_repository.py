"""UserStorySourceRefRepository SQLAlchemy 实现。"""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from reqpilot.domain.brainstorm.story_entity import UserStorySourceRef
from reqpilot.infrastructure.database.models.user_story_source_ref import (
    UserStorySourceRefRecord,
)


class SqlAlchemyUserStorySourceRefRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create_batch(self, refs: Sequence[UserStorySourceRef]) -> Sequence[UserStorySourceRef]:
        records = [
            UserStorySourceRefRecord(
                id=ref.id,
                story_version_id=ref.story_version_id,
                field_name=ref.field_name,
                source_type=ref.source_type,
                source_id=ref.source_id,
                source_version_id=ref.source_version_id,
                message_id=ref.message_id,
                conclusion_item_id=ref.conclusion_item_id,
                conclusion_revision_id=ref.conclusion_revision_id,
                display_label=ref.display_label,
                locator=ref.locator,
                is_inference=ref.is_inference,
                unavailable_snapshot=ref.unavailable_snapshot,
            )
            for ref in refs
        ]
        self._session.add_all(records)
        self._session.flush()
        return [_ref_to_entity(r) for r in records]

    def list_by_version(self, story_version_id: UUID) -> Sequence[UserStorySourceRef]:
        stmt = select(UserStorySourceRefRecord).where(
            UserStorySourceRefRecord.story_version_id == story_version_id
        )
        records = self._session.execute(stmt).scalars().all()
        return [_ref_to_entity(r) for r in records]


def _ref_to_entity(record: UserStorySourceRefRecord) -> UserStorySourceRef:
    return UserStorySourceRef(
        id=record.id,
        story_version_id=record.story_version_id,
        field_name=record.field_name,
        source_type=record.source_type,
        source_id=record.source_id,
        source_version_id=record.source_version_id,
        message_id=record.message_id,
        conclusion_item_id=record.conclusion_item_id,
        conclusion_revision_id=record.conclusion_revision_id,
        display_label=record.display_label,
        locator=record.locator,
        is_inference=record.is_inference,
        unavailable_snapshot=(
            dict(record.unavailable_snapshot)
            if isinstance(record.unavailable_snapshot, dict)
            else None
        ),
        created_at=record.created_at,
    )
