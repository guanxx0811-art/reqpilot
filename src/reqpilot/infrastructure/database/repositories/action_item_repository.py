"""ActionItemRepository SQLAlchemy 实现。"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from reqpilot.domain.action_items.entity import ActionItem
from reqpilot.domain.enums import ActionItemStatus
from reqpilot.infrastructure.database.models.action_item import ActionItemRecord


class SqlAlchemyActionItemRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create_many(self, items: Sequence[ActionItem]) -> list[ActionItem]:
        if not items:
            return []
        now = datetime.now(UTC)
        records: list[ActionItemRecord] = []
        for item in items:
            records.append(
                ActionItemRecord(
                    id=item.id,
                    project_id=item.project_id,
                    review_run_id=item.review_run_id,
                    origin_key=item.origin_key,
                    description=item.description,
                    status=item.status.value,
                    source_issue_id=item.source_issue_id,
                    source_analysis_decision_id=item.source_analysis_decision_id,
                    created_at=item.created_at or now,
                    updated_at=item.updated_at or now,
                )
            )
        self._session.add_all(records)
        self._session.flush()
        return [_record_to_entity(r) for r in records]

    def get_by_origin_key(
        self, project_id: UUID, review_run_id: UUID, origin_key: str
    ) -> ActionItem | None:
        stmt = select(ActionItemRecord).where(
            ActionItemRecord.project_id == project_id,
            ActionItemRecord.review_run_id == review_run_id,
            ActionItemRecord.origin_key == origin_key,
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _record_to_entity(record) if record else None

    def list_by_review_run(self, project_id: UUID, review_run_id: UUID) -> list[ActionItem]:
        stmt = select(ActionItemRecord).where(
            ActionItemRecord.project_id == project_id,
            ActionItemRecord.review_run_id == review_run_id,
        )
        records = self._session.execute(stmt).scalars().all()
        return [_record_to_entity(r) for r in records]

    def list_by_source_issue_ids(
        self, project_id: UUID, issue_ids: frozenset[UUID]
    ) -> list[ActionItem]:
        if not issue_ids:
            return []
        stmt = (
            select(ActionItemRecord)
            .where(
                ActionItemRecord.project_id == project_id,
                ActionItemRecord.source_issue_id.in_(issue_ids),
            )
            .order_by(ActionItemRecord.created_at.desc())
        )
        records = self._session.execute(stmt).scalars().all()
        return [_record_to_entity(r) for r in records]


def _record_to_entity(record: ActionItemRecord) -> ActionItem:
    return ActionItem(
        id=record.id,
        project_id=record.project_id,
        review_run_id=record.review_run_id,
        origin_key=record.origin_key,
        description=record.description,
        status=ActionItemStatus(record.status),
        source_issue_id=record.source_issue_id,
        source_analysis_decision_id=record.source_analysis_decision_id,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )
