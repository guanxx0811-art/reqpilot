"""ConclusionRevisionRepository SQLAlchemy 实现。"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from reqpilot.domain.brainstorm.conclusion_entity import StructuredConclusionRevision
from reqpilot.domain.brainstorm.source_ref_schemas import validate_source_refs
from reqpilot.domain.enums import (
    ChangeSource,
    ConclusionItemStatus,
    ConclusionRevisionStatus,
)
from reqpilot.domain.errors import (
    NotFoundError,
    RevisionAlreadyResolvedError,
)
from reqpilot.infrastructure.database.models.structured_conclusion_revision import (
    StructuredConclusionRevisionRecord,
)


class SqlAlchemyConclusionRevisionRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, revision_id: UUID) -> StructuredConclusionRevision | None:
        stmt = select(StructuredConclusionRevisionRecord).where(
            StructuredConclusionRevisionRecord.id == revision_id,
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _revision_to_entity(record) if record else None

    def create(self, revision: StructuredConclusionRevision) -> StructuredConclusionRevision:
        record = StructuredConclusionRevisionRecord(
            id=revision.id,
            item_id=revision.item_id,
            revision_number=revision.revision_number,
            previous_revision_id=revision.previous_revision_id,
            content_snapshot=revision.content_snapshot,
            status_snapshot=revision.status_snapshot.value,
            source_refs_snapshot=[
                ref.model_dump() for ref in revision.source_refs_snapshot
            ],
            change_source=revision.change_source.value,
            change_reason=revision.change_reason,
            resolution_status=revision.resolution_status.value,
            proposed_by=revision.proposed_by,
        )
        self._session.add(record)
        self._session.flush()
        return _revision_to_entity(record)

    def list_by_item(self, item_id: UUID) -> Sequence[StructuredConclusionRevision]:
        stmt = (
            select(StructuredConclusionRevisionRecord)
            .where(StructuredConclusionRevisionRecord.item_id == item_id)
            .order_by(StructuredConclusionRevisionRecord.revision_number.asc())
        )
        records = self._session.execute(stmt).scalars().all()
        return [_revision_to_entity(r) for r in records]

    def get_by_item_and_number(
        self, item_id: UUID, revision_number: int
    ) -> StructuredConclusionRevision | None:
        stmt = select(StructuredConclusionRevisionRecord).where(
            StructuredConclusionRevisionRecord.item_id == item_id,
            StructuredConclusionRevisionRecord.revision_number == revision_number,
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _revision_to_entity(record) if record else None

    def update_resolution(
        self, revision: StructuredConclusionRevision
    ) -> StructuredConclusionRevision:
        stmt = select(StructuredConclusionRevisionRecord).where(
            StructuredConclusionRevisionRecord.id == revision.id,
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        if record is None:
            raise NotFoundError(f"StructuredConclusionRevision {revision.id} 不存在")

        if record.resolution_status != ConclusionRevisionStatus.PROPOSED.value:
            raise RevisionAlreadyResolvedError(
                f"Revision {revision.id} 已被 {record.resolution_status}，不可重复操作"
            )

        record.resolution_status = revision.resolution_status.value
        record.adopted_at = revision.adopted_at
        record.rejected_at = revision.rejected_at
        self._session.flush()
        return _revision_to_entity(record)


def _revision_to_entity(
    record: StructuredConclusionRevisionRecord,
) -> StructuredConclusionRevision:
    raw_refs: list[dict[str, object]] = (
        list(record.source_refs_snapshot)
        if isinstance(record.source_refs_snapshot, list)
        else []
    )
    return StructuredConclusionRevision(
        id=record.id,
        item_id=record.item_id,
        revision_number=record.revision_number,
        previous_revision_id=record.previous_revision_id,
        content_snapshot=record.content_snapshot,
        status_snapshot=ConclusionItemStatus(record.status_snapshot),
        source_refs_snapshot=validate_source_refs(raw_refs),
        change_source=ChangeSource(record.change_source),
        change_reason=record.change_reason or "",
        resolution_status=ConclusionRevisionStatus(record.resolution_status),
        proposed_by=record.proposed_by,
        created_at=record.created_at,
        adopted_at=record.adopted_at,
        rejected_at=record.rejected_at,
    )
