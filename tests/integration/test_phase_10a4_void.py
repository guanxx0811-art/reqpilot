"""Phase 10A-4 CP2: 作废测试。"""

from uuid import UUID, uuid4

import pytest
from sqlalchemy.orm import Session

from reqpilot.application.services.work_order_service import WorkOrderService
from reqpilot.domain.enums import WorkOrderStatus
from reqpilot.domain.errors import ConflictError
from reqpilot.infrastructure.database.models.project import ProjectRecord
from reqpilot.infrastructure.database.repositories.project_repository import (
    SqlAlchemyProjectRepository,
)
from reqpilot.infrastructure.database.repositories.work_order_repository import (
    SqlAlchemyWorkOrderRepository,
)


def _make_service(s: Session) -> WorkOrderService:
    return WorkOrderService(SqlAlchemyWorkOrderRepository(s), SqlAlchemyProjectRepository(s))


def _ensure_project(s: Session) -> UUID:
    existing = s.query(ProjectRecord).filter(ProjectRecord.name == "_test_10a4_void").first()
    if existing:
        return existing.id
    pid = uuid4()
    s.add(ProjectRecord(id=pid, name="_test_10a4_void", description="test", status="active"))
    s.commit()
    return pid


class TestVoid:
    def test_void_draft(self, db_session: Session):
        svc = _make_service(db_session)
        pid = _ensure_project(db_session)
        wo = svc.create_work_order(project_id=pid, name="Test", original_requirement="req")
        assert wo.status is WorkOrderStatus.DRAFT

        voided = svc.void_work_order(pid, wo.id)
        assert voided.status is WorkOrderStatus.CANCELLED

    def test_void_human_review_in_progress(self, db_session: Session):
        svc = _make_service(db_session)
        pid = _ensure_project(db_session)
        wo = svc.create_work_order(project_id=pid, name="Test", original_requirement="req")
        from reqpilot.infrastructure.database.models.work_order import WorkOrderRecord

        rec = db_session.query(WorkOrderRecord).filter(WorkOrderRecord.id == wo.id).first()
        rec.status = "human_review_in_progress"
        rec.phase = "human_review"
        db_session.commit()

        voided = svc.void_work_order(pid, wo.id)
        assert voided.status is WorkOrderStatus.CANCELLED

    def test_cannot_void_completed(self, db_session: Session):
        svc = _make_service(db_session)
        pid = _ensure_project(db_session)
        wo = svc.create_work_order(project_id=pid, name="Test", original_requirement="req")
        from reqpilot.infrastructure.database.models.work_order import WorkOrderRecord

        rec = db_session.query(WorkOrderRecord).filter(WorkOrderRecord.id == wo.id).first()
        rec.status = "completed"
        db_session.commit()

        with pytest.raises(ConflictError):
            svc.void_work_order(pid, wo.id)

    def test_running_goes_to_cancelling(self, db_session: Session):
        svc = _make_service(db_session)
        pid = _ensure_project(db_session)
        wo = svc.create_work_order(project_id=pid, name="Test", original_requirement="req")
        from reqpilot.infrastructure.database.models.work_order import WorkOrderRecord

        rec = db_session.query(WorkOrderRecord).filter(WorkOrderRecord.id == wo.id).first()
        rec.status = "ai_review_running"
        rec.phase = "ai_review"
        db_session.commit()

        voided = svc.void_work_order(pid, wo.id)
        assert voided.status is WorkOrderStatus.CANCELLING

    def test_cannot_void_cancelled(self, db_session: Session):
        svc = _make_service(db_session)
        pid = _ensure_project(db_session)
        wo = svc.create_work_order(project_id=pid, name="Test", original_requirement="req")
        from reqpilot.infrastructure.database.models.work_order import WorkOrderRecord

        rec = db_session.query(WorkOrderRecord).filter(WorkOrderRecord.id == wo.id).first()
        rec.status = "cancelled"
        db_session.commit()

        with pytest.raises(ConflictError):
            svc.void_work_order(pid, wo.id)

    def test_cancellation_status(self, db_session: Session):
        svc = _make_service(db_session)
        pid = _ensure_project(db_session)
        wo = svc.create_work_order(project_id=pid, name="Test", original_requirement="req")
        svc.void_work_order(pid, wo.id)

        status = svc.get_cancellation_status(pid, wo.id)
        assert status["is_cancelled"] is True
