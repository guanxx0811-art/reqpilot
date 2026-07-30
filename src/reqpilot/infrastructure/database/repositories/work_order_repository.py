"""WorkOrderRepository SQLAlchemy 实现。"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from reqpilot.domain.enums import WorkOrderPhase, WorkOrderStatus
from reqpilot.domain.work_orders.entity import WorkOrder
from reqpilot.infrastructure.database.models.work_order import WorkOrderRecord
from reqpilot.infrastructure.database.models.work_order_document_version import (
    WorkOrderDocumentVersionRecord,
)


class SqlAlchemyWorkOrderRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, work_order: WorkOrder) -> WorkOrder:
        record = WorkOrderRecord(
            id=work_order.id,
            project_id=work_order.project_id,
            family_id=work_order.family_id,
            workflow_version=work_order.workflow_version,
            name=work_order.name,
            user_business_version=work_order.user_business_version,
            phase=work_order.phase.value,
            status=work_order.status.value,
            original_requirement=work_order.original_requirement,
            background=work_order.background,
            ai_review_goal=work_order.ai_review_goal,
            source_work_order_id=work_order.source_work_order_id,
            current_review_run_id=work_order.current_review_run_id,
        )
        self._session.add(record)
        self._session.flush()
        return _to_entity(record)

    def get_by_id(self, project_id: UUID, work_order_id: UUID) -> WorkOrder | None:
        stmt = select(WorkOrderRecord).where(
            WorkOrderRecord.project_id == project_id,
            WorkOrderRecord.id == work_order_id,
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _to_entity(record) if record else None

    def list_by_project(self, project_id: UUID) -> Sequence[WorkOrder]:
        stmt = (
            select(WorkOrderRecord)
            .where(WorkOrderRecord.project_id == project_id)
            .order_by(WorkOrderRecord.family_id, WorkOrderRecord.workflow_version.desc())
        )
        records = self._session.execute(stmt).scalars().all()
        return [_to_entity(r) for r in records]

    def get_next_workflow_version(self, family_id: UUID) -> int:
        stmt = select(func.coalesce(func.max(WorkOrderRecord.workflow_version), 0)).where(
            WorkOrderRecord.family_id == family_id
        )
        max_val = self._session.execute(stmt).scalar_one()
        return int(max_val) + 1

    def update(self, work_order: WorkOrder) -> WorkOrder:
        stmt = select(WorkOrderRecord).where(
            WorkOrderRecord.project_id == work_order.project_id,
            WorkOrderRecord.id == work_order.id,
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        if record is None:
            from reqpilot.domain.errors import NotFoundError

            raise NotFoundError(f"WorkOrder {work_order.id} 不存在")

        record.name = work_order.name
        record.user_business_version = work_order.user_business_version
        record.phase = work_order.phase.value
        record.status = work_order.status.value
        record.original_requirement = work_order.original_requirement
        record.background = work_order.background
        record.ai_review_goal = work_order.ai_review_goal
        record.source_work_order_id = work_order.source_work_order_id
        record.current_review_run_id = work_order.current_review_run_id
        record.row_version = work_order.row_version + 1
        record.updated_at = datetime.now(UTC)
        self._session.flush()
        return _to_entity(record)

    def replace_document_versions(
        self,
        project_id: UUID,
        work_order_id: UUID,
        entries: list[tuple[UUID, UUID]],
    ) -> None:
        # 删除旧关联
        stmt = delete(WorkOrderDocumentVersionRecord).where(
            WorkOrderDocumentVersionRecord.work_order_id == work_order_id
        )
        self._session.execute(stmt)
        # 插入新关联
        for doc_id, dv_id in entries:
            self._session.add(
                WorkOrderDocumentVersionRecord(
                    work_order_id=work_order_id,
                    document_id=doc_id,
                    document_version_id=dv_id,
                )
            )
        self._session.flush()

    def get_document_version_ids(
        self, project_id: UUID, work_order_id: UUID
    ) -> list[tuple[UUID, UUID]]:
        stmt = select(
            WorkOrderDocumentVersionRecord.document_id,
            WorkOrderDocumentVersionRecord.document_version_id,
        ).where(WorkOrderDocumentVersionRecord.work_order_id == work_order_id)
        rows = self._session.execute(stmt).all()
        return [(row[0], row[1]) for row in rows]


def _to_entity(record: WorkOrderRecord) -> WorkOrder:
    return WorkOrder(
        id=record.id,
        project_id=record.project_id,
        family_id=record.family_id,
        workflow_version=record.workflow_version,
        name=record.name,
        user_business_version=record.user_business_version,
        phase=WorkOrderPhase(record.phase),
        status=WorkOrderStatus(record.status),
        original_requirement=record.original_requirement,
        background=record.background,
        ai_review_goal=record.ai_review_goal,
        source_work_order_id=record.source_work_order_id,
        current_review_run_id=record.current_review_run_id,
        row_version=record.row_version,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )
