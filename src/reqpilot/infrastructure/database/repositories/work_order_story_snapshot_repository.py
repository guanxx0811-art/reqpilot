"""WorkOrderStorySnapshotRepository SQLAlchemy 实现。"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from reqpilot.domain.work_orders.snapshot_entity import (
    SourceRefsSnapshot,
    StorySnapshotPayload,
    WorkOrderStorySnapshot,
)
from reqpilot.infrastructure.database.models.work_order_story_snapshot import (
    WorkOrderStorySnapshotRecord,
)


class SqlAlchemyWorkOrderStorySnapshotRepository:
    """不可变 snapshot——只提供 create 和 read，无 update/delete。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, snapshot: WorkOrderStorySnapshot) -> WorkOrderStorySnapshot:
        record = WorkOrderStorySnapshotRecord(
            id=snapshot.id,
            work_order_id=snapshot.work_order_id,
            story_id=snapshot.story_id,
            story_version_id=snapshot.story_version_id,
            story_number=snapshot.story_number,
            snapshot_schema_version=snapshot.snapshot_schema_version,
            snapshot_payload=snapshot.snapshot_payload.model_dump(mode="json"),
            source_refs_snapshot=snapshot.source_refs_snapshot.model_dump(mode="json"),
            snapshot_checksum=snapshot.snapshot_checksum,
            request_id=snapshot.request_id,
            request_payload_fingerprint=snapshot.request_payload_fingerprint,
            created_by=snapshot.created_by,
        )
        self._session.add(record)
        self._session.flush()
        return _record_to_entity(record)

    def list_by_work_order(self, work_order_id: UUID) -> Sequence[WorkOrderStorySnapshot]:
        stmt = (
            select(WorkOrderStorySnapshotRecord)
            .where(WorkOrderStorySnapshotRecord.work_order_id == work_order_id)
            .order_by(WorkOrderStorySnapshotRecord.story_number.asc())
        )
        records = self._session.execute(stmt).scalars().all()
        return [_record_to_entity(r) for r in records]

    def find_by_story_ids(self, story_ids: frozenset[UUID]) -> Sequence[WorkOrderStorySnapshot]:
        if not story_ids:
            return []
        stmt = select(WorkOrderStorySnapshotRecord).where(
            WorkOrderStorySnapshotRecord.story_id.in_(story_ids)
        )
        records = self._session.execute(stmt).scalars().all()
        return [_record_to_entity(r) for r in records]

    def find_by_request_id(self, request_id: UUID) -> Sequence[WorkOrderStorySnapshot]:
        stmt = select(WorkOrderStorySnapshotRecord).where(
            WorkOrderStorySnapshotRecord.request_id == request_id
        )
        records = self._session.execute(stmt).scalars().all()
        return [_record_to_entity(r) for r in records]


def _record_to_entity(record: WorkOrderStorySnapshotRecord) -> WorkOrderStorySnapshot:
    payload_raw: Any = record.snapshot_payload
    payload_obj = StorySnapshotPayload.model_validate(payload_raw)

    refs_raw: Any = record.source_refs_snapshot
    refs_obj = SourceRefsSnapshot.model_validate(refs_raw)

    return WorkOrderStorySnapshot(
        id=record.id,
        work_order_id=record.work_order_id,
        story_id=record.story_id,
        story_version_id=record.story_version_id,
        story_number=record.story_number,
        snapshot_schema_version=record.snapshot_schema_version,
        snapshot_payload=payload_obj,
        source_refs_snapshot=refs_obj,
        request_id=record.request_id,
        request_payload_fingerprint=record.request_payload_fingerprint,
        created_at=record.created_at,
        created_by=record.created_by,
    )
