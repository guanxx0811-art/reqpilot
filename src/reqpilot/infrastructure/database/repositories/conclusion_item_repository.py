"""ConclusionItemRepository SQLAlchemy 实现。"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from reqpilot.domain.brainstorm.conclusion_entity import StructuredConclusionItem
from reqpilot.domain.brainstorm.source_ref_schemas import validate_source_refs
from reqpilot.domain.enums import ConclusionCategory, ConclusionItemStatus
from reqpilot.domain.errors import ConclusionRowVersionConflictError, NotFoundError
from reqpilot.infrastructure.database.models.structured_conclusion_item import (
    StructuredConclusionItemRecord,
)


class SqlAlchemyConclusionItemRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, item: StructuredConclusionItem) -> StructuredConclusionItem:
        record = StructuredConclusionItemRecord(
            id=item.id,
            session_id=item.session_id,
            category=item.category.value,
            content=item.content,
            status=item.status.value,
            source_refs=[ref.model_dump() for ref in item.source_refs],
            assumptions_marker=item.assumptions_marker,
            current_revision_number=item.current_revision_number,
            row_version=item.row_version,
            sort_order=item.sort_order,
        )
        self._session.add(record)
        self._session.flush()
        return _item_to_entity(record)

    def get_by_id(self, item_id: UUID) -> StructuredConclusionItem | None:
        stmt = select(StructuredConclusionItemRecord).where(
            StructuredConclusionItemRecord.id == item_id,
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _item_to_entity(record) if record else None

    def list_by_session(
        self, session_id: UUID, *, include_discarded: bool = False
    ) -> Sequence[StructuredConclusionItem]:
        stmt = select(StructuredConclusionItemRecord).where(
            StructuredConclusionItemRecord.session_id == session_id,
        )
        if not include_discarded:
            stmt = stmt.where(StructuredConclusionItemRecord.discarded_at.is_(None))
        stmt = stmt.order_by(
            StructuredConclusionItemRecord.sort_order.asc(),
            StructuredConclusionItemRecord.created_at.asc(),
        )
        records = self._session.execute(stmt).scalars().all()
        return [_item_to_entity(r) for r in records]

    def update(
        self, item: StructuredConclusionItem, *, expected_row_version: int | None = None
    ) -> StructuredConclusionItem:
        stmt = select(StructuredConclusionItemRecord).where(
            StructuredConclusionItemRecord.id == item.id,
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        if record is None:
            raise NotFoundError(f"StructuredConclusionItem {item.id} 不存在")

        if expected_row_version is not None and record.row_version != expected_row_version:
            raise ConclusionRowVersionConflictError(
                f"Item {item.id} row_version {record.row_version} "
                f"!= expected {expected_row_version}"
            )

        record.category = item.category.value
        record.content = item.content
        record.status = item.status.value
        record.source_refs = [ref.model_dump() for ref in item.source_refs]
        record.assumptions_marker = item.assumptions_marker
        record.current_revision_number = item.current_revision_number
        record.row_version = record.row_version + 1
        record.sort_order = item.sort_order
        record.discarded_at = item.discarded_at
        record.updated_at = datetime.now(UTC)
        self._session.flush()
        return _item_to_entity(record)


def _item_to_entity(record: StructuredConclusionItemRecord) -> StructuredConclusionItem:
    raw_refs: list[dict[str, object]] = (
        list(record.source_refs) if isinstance(record.source_refs, list) else []
    )
    return StructuredConclusionItem(
        id=record.id,
        session_id=record.session_id,
        category=ConclusionCategory(record.category),
        content=record.content,
        status=ConclusionItemStatus(record.status),
        source_refs=validate_source_refs(raw_refs),
        assumptions_marker=record.assumptions_marker,
        current_revision_number=record.current_revision_number,
        row_version=record.row_version,
        sort_order=record.sort_order,
        created_at=record.created_at,
        updated_at=record.updated_at,
        discarded_at=record.discarded_at,
    )
