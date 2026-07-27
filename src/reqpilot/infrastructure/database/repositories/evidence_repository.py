"""EvidenceRepository SQLAlchemy 实现。"""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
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
            # INSERT ... ON CONFLICT DO NOTHING
            stmt = (
                pg_insert(EvidenceRecord)
                .values(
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
                    heading_path=list(ev.heading_path) if ev.heading_path else None,
                )
                .on_conflict_do_nothing(
                    index_elements=["review_run_id", "chunk_id"],
                )
            )
            self._session.execute(stmt)

            # 读取正式记录（无论 insert 还是 conflict 都落库）
            record = self._session.execute(
                select(EvidenceRecord).where(
                    EvidenceRecord.review_run_id == ev.review_run_id,
                    EvidenceRecord.chunk_id == ev.chunk_id,
                )
            ).scalar_one_or_none()
            if record is None:
                raise RuntimeError(
                    f"Evidence insert 后无法读取: run={ev.review_run_id}, chunk={ev.chunk_id}"
                )

            # 完整快照比较
            _validate_identical(record, ev)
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
            .order_by(EvidenceRecord.chunk_index.asc(), EvidenceRecord.id.asc())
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
            # 参数一致性校验
            if link.project_id != project_id:
                raise ValueError(
                    f"link.project_id ({link.project_id}) 与 project_id ({project_id}) 不一致"
                )
            if link.requirement_version_id != requirement_version_id:
                raise ValueError(
                    f"link.requirement_version_id ({link.requirement_version_id}) "
                    f"与 requirement_version_id ({requirement_version_id}) 不一致"
                )

            # INSERT ... ON CONFLICT DO NOTHING on PK
            # RVE 有两个 unique 约束（PK + UNIQUE on (rv_id, ev_id)），
            # ON CONFLICT 只能绑定一个。对另一个约束可能的冲突用 savepoint 兜底。
            stmt = (
                pg_insert(RequirementVersionEvidenceRecord)
                .values(
                    project_id=project_id,
                    requirement_version_id=requirement_version_id,
                    evidence_id=link.evidence_id,
                    relation=link.relation.value,
                )
                .on_conflict_do_nothing(
                    index_elements=[
                        "project_id",
                        "requirement_version_id",
                        "evidence_id",
                    ],
                )
            )
            savepoint = self._session.begin_nested()
            try:
                self._session.execute(stmt)
                savepoint.commit()
            except IntegrityError:
                savepoint.rollback()
                # 冲突由 UNIQUE on (rv_id, ev_id) 引起，savepoint 回滚不丢外部数据
                # 继续到 post-read 验证

            # 读取正式记录并验证
            existing = self._session.execute(
                select(RequirementVersionEvidenceRecord).where(
                    RequirementVersionEvidenceRecord.requirement_version_id
                    == requirement_version_id,
                    RequirementVersionEvidenceRecord.evidence_id == link.evidence_id,
                )
            ).scalar_one_or_none()
            if existing is None:
                raise RuntimeError(
                    f"Evidence link insert 后无法读取: "
                    f"rv={requirement_version_id}, ev={link.evidence_id}"
                )

            if existing.project_id != project_id:
                raise ConflictError("跨项目 Evidence link 冲突")
            if existing.relation != link.relation.value:
                raise ConflictError(
                    f"Evidence link relation 冲突: "
                    f"existing={existing.relation}, new={link.relation.value}"
                )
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
            .order_by(EvidenceRecord.chunk_index.asc(), EvidenceRecord.id.asc())
        )
        rows = self._session.execute(stmt).all()
        result: list[tuple[Evidence, EvidenceRelation]] = []
        for row in rows:
            rve_record, ev_record = row
            result.append((_to_entity(ev_record), EvidenceRelation(rve_record.relation)))
        return result


def _validate_identical(existing: EvidenceRecord, new: Evidence) -> None:
    """校验新 Evidence 与已存在记录全部业务字段一致，否则抛 ConflictError。"""

    def _heading_path_equal(hp_db: list[str] | None, hp_new: tuple[str, ...]) -> bool:
        if hp_db is None and not hp_new:
            return True
        if hp_db is None or not hp_new:
            return False
        return tuple(hp_db) == tuple(hp_new)

    if (
        existing.project_id != new.project_id
        or existing.review_run_id != new.review_run_id
        or existing.document_id != new.document_id
        or existing.document_version_id != new.document_version_id
        or existing.chunk_id != new.chunk_id
        or existing.chunk_index != new.chunk_index
        or existing.text_snapshot != new.text_snapshot
        or existing.reference_snapshot != new.reference_snapshot
        or existing.source_type != new.source_type
        or existing.page_number != new.page_number
        or existing.slide_number != new.slide_number
        or existing.sheet_name != new.sheet_name
        or existing.cell_range != new.cell_range
        or not _heading_path_equal(existing.heading_path, new.heading_path)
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
