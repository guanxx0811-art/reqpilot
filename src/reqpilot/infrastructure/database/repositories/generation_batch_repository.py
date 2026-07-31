"""GenerationBatchRepository SQLAlchemy 实现。"""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from reqpilot.domain.brainstorm.story_entity import GenerationBatch
from reqpilot.domain.enums import GenerationBatchStatus, GenerationKind
from reqpilot.infrastructure.database.models.generation_batch import GenerationBatchRecord


class SqlAlchemyGenerationBatchRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, batch: GenerationBatch) -> GenerationBatch:
        record = GenerationBatchRecord(
            id=batch.id,
            session_id=batch.session_id,
            project_id=batch.project_id,
            skill_run_id=batch.skill_run_id,
            request_id=batch.request_id,
            generation_intent_id=batch.generation_intent_id,
            batch_number=batch.batch_number,
            generation_kind=batch.generation_kind.value,
            source_conclusion_snapshot=batch.source_conclusion_snapshot,
            unresolved_summary=batch.unresolved_summary,
            assumptions_acknowledged=batch.assumptions_acknowledged,
            status=batch.status.value,
            story_count=batch.story_count,
            payload_fingerprint=batch.payload_fingerprint,
        )
        self._session.add(record)
        self._session.flush()
        return _batch_to_entity(record)

    def get_by_id(self, batch_id: UUID) -> GenerationBatch | None:
        stmt = select(GenerationBatchRecord).where(GenerationBatchRecord.id == batch_id)
        record = self._session.execute(stmt).scalar_one_or_none()
        return _batch_to_entity(record) if record else None

    def list_by_session(
        self, session_id: UUID, *, project_id: UUID | None = None
    ) -> Sequence[GenerationBatch]:
        stmt = select(GenerationBatchRecord).where(GenerationBatchRecord.session_id == session_id)
        if project_id is not None:
            stmt = stmt.where(GenerationBatchRecord.project_id == project_id)
        stmt = stmt.order_by(GenerationBatchRecord.batch_number.desc())
        records = self._session.execute(stmt).scalars().all()
        return [_batch_to_entity(r) for r in records]

    def find_by_request_id(self, session_id: UUID, request_id: UUID) -> GenerationBatch | None:
        stmt = select(GenerationBatchRecord).where(
            GenerationBatchRecord.session_id == session_id,
            GenerationBatchRecord.request_id == request_id,
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _batch_to_entity(record) if record else None

    def get_next_batch_number(self, session_id: UUID) -> int:
        stmt = select(func.coalesce(func.max(GenerationBatchRecord.batch_number), 0)).where(
            GenerationBatchRecord.session_id == session_id
        )
        result = self._session.execute(stmt).scalar_one()
        return int(result) + 1


def _batch_to_entity(record: GenerationBatchRecord) -> GenerationBatch:
    return GenerationBatch(
        id=record.id,
        session_id=record.session_id,
        project_id=record.project_id,
        skill_run_id=record.skill_run_id,
        request_id=record.request_id,
        generation_intent_id=record.generation_intent_id,
        batch_number=record.batch_number,
        generation_kind=GenerationKind(record.generation_kind),
        source_conclusion_snapshot=(
            list(record.source_conclusion_snapshot)
            if isinstance(record.source_conclusion_snapshot, list)
            else []
        ),
        unresolved_summary=(
            dict(record.unresolved_summary) if isinstance(record.unresolved_summary, dict) else {}
        ),
        assumptions_acknowledged=record.assumptions_acknowledged,
        status=GenerationBatchStatus(record.status),
        story_count=record.story_count,
        payload_fingerprint=record.payload_fingerprint,
        created_at=record.created_at,
        created_by=record.created_by,
    )
