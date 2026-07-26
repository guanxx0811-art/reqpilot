"""EvidenceRepository SQLAlchemy 实现。"""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from reqpilot.domain.enums import EvidenceRelation
from reqpilot.domain.errors import ConflictError
from reqpilot.domain.evidence.entity import Evidence, RequirementVersionEvidence
from reqpilot.infrastructure.database.models.evidence import EvidenceRecord
from reqpilot.infrastructure.database.models.requirement_version_evidence import (
    RequirementVersionEvidenceRecord,
)


class SqlAlchemyEvidenceRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create_many(self, evidence_list: Sequence[Evidence]) -> list[Evidence]:
        result: list[Evidence] = []
        for ev in evidence_list:
            # 检查幂等
            existing = self._session.execute(
                select(EvidenceRecord)
                .where(
                    EvidenceRecord.review_run_id == ev.review_run_id,
                    EvidenceRecord.chunk_id == ev.chunk_id,
                )
                .with_for_update()
            ).scalar_one_or_none()
            if existing is not None:
                _validate_identical(existing, ev)
                result.append(_to_entity(existing))
                continue
            record = _to_record(ev)
            self._session.add(record)
            self._session.flush()
            result.append(_to_entity(record))
        return result

    def get_by_id(self, project_id: UUID, evidence_id: UUID) -> Evidence | None:
        stmt = select(EvidenceRecord).where(
            EvidenceRecord.project_id == project_id,
            EvidenceRecord.id == evidence_id,
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _to_entity(record) if record else None

    def list_by_review_run(self, project_id: UUID, review_run_id: UUID) -> list[Evidence]:
        stmt = (
            select(EvidenceRecord)
            .where(
                EvidenceRecord.project_id == project_id,
                EvidenceRecord.review_run_id == review_run_id,
            )
            .order_by(EvidenceRecord.chunk_index.asc())
        )
        records = self._session.execute(stmt).scalars().all()
        return [_to_entity(r) for r in records]

    def link_to_requirement_version(
        self,
        project_id: UUID,
        requirement_version_id: UUID,
        links: Sequence[RequirementVersionEvidence],
    ) -> None:
        for link in links:
            existing = self._session.execute(
                select(RequirementVersionEvidenceRecord)
                .where(
                    RequirementVersionEvidenceRecord.requirement_version_id
                    == requirement_version_id,
                    RequirementVersionEvidenceRecord.evidence_id == link.evidence_id,
                )
                .with_for_update()
            ).scalar_one_or_none()
            if existing is not None:
                if existing.project_id != project_id:
                    raise ConflictError("跨项目 Evidence link 冲突")
                if existing.relation != link.relation.value:
                    raise ConflictError(
                        f"Evidence link relation 冲突: "
                        f"existing={existing.relation}, new={link.relation.value}"
                    )
                continue
            record = RequirementVersionEvidenceRecord(
                project_id=project_id,
                requirement_version_id=requirement_version_id,
                evidence_id=link.evidence_id,
                relation=link.relation.value,
            )
            self._session.add(record)
        self._session.flush()

    def list_for_requirement_version(
        self,
        project_id: UUID,
        requirement_version_id: UUID,
    ) -> list[tuple[Evidence, EvidenceRelation]]:
        stmt = (
            select(RequirementVersionEvidenceRecord, EvidenceRecord)
            .join(
                EvidenceRecord,
                RequirementVersionEvidenceRecord.evidence_id == EvidenceRecord.id,
            )
            .where(
                RequirementVersionEvidenceRecord.project_id == project_id,
                RequirementVersionEvidenceRecord.requirement_version_id == requirement_version_id,
                EvidenceRecord.project_id == project_id,
            )
        )
        rows = self._session.execute(stmt).all()
        result: list[tuple[Evidence, EvidenceRelation]] = []
        for row in rows:
            rve_record, ev_record = row
            result.append((_to_entity(ev_record), EvidenceRelation(rve_record.relation)))
        return result


def _validate_identical(existing: EvidenceRecord, new: Evidence) -> None:
    """校验新 Evidence 与已存在记录内容一致，否则抛 ConflictError。"""
    if (
        existing.text_snapshot != new.text_snapshot
        or existing.reference_snapshot != new.reference_snapshot
        or existing.project_id != new.project_id
        or existing.document_id != new.document_id
        or existing.document_version_id != new.document_version_id
        or existing.chunk_index != new.chunk_index
    ):
        raise ConflictError(
            f"Evidence 已存在但内容不一致: "
            f"review_run_id={new.review_run_id}, chunk_id={new.chunk_id}"
        )


def _to_entity(record: EvidenceRecord) -> Evidence:
    hp = record.heading_path
    return Evidence(
        id=record.id,
        project_id=record.project_id,
        review_run_id=record.review_run_id,
        document_id=record.document_id,
        document_version_id=record.document_version_id,
        chunk_id=record.chunk_id,
        chunk_index=record.chunk_index,
        text_snapshot=record.text_snapshot,
        reference_snapshot=record.reference_snapshot,
        source_type=record.source_type,
        page_number=record.page_number,
        slide_number=record.slide_number,
        sheet_name=record.sheet_name,
        cell_range=record.cell_range,
        heading_path=tuple(hp) if hp else (),
        created_at=record.created_at,
    )


def _to_record(ev: Evidence) -> EvidenceRecord:
    hp = list(ev.heading_path) if ev.heading_path else None
    return EvidenceRecord(
        id=ev.id,
        project_id=ev.project_id,
        review_run_id=ev.review_run_id,
        document_id=ev.document_id,
        document_version_id=ev.document_version_id,
        chunk_id=ev.chunk_id,
        chunk_index=ev.chunk_index,
        text_snapshot=ev.text_snapshot,
        reference_snapshot=ev.reference_snapshot,
        source_type=ev.source_type,
        page_number=ev.page_number,
        slide_number=ev.slide_number,
        sheet_name=ev.sheet_name,
        cell_range=ev.cell_range,
        heading_path=hp,
    )
