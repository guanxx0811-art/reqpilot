"""Phase 10A-4 CP1: 重新评审测试。"""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from sqlalchemy.orm import Session

from reqpilot.application.services.work_order_service import WorkOrderService
from reqpilot.domain.enums import WorkOrderPhase, WorkOrderStatus
from reqpilot.domain.errors import ConflictError, NotFoundError
from reqpilot.infrastructure.database.models.project import ProjectRecord
from reqpilot.infrastructure.database.repositories.project_repository import (
    SqlAlchemyProjectRepository,
)
from reqpilot.infrastructure.database.repositories.work_order_repository import (
    SqlAlchemyWorkOrderRepository,
)


def _ensure_project(s: Session) -> UUID:
    existing = s.query(ProjectRecord).filter(ProjectRecord.name == "_test_10a4_rr").first()
    if existing:
        return existing.id
    pid = uuid4()
    s.add(ProjectRecord(id=pid, name="_test_10a4_rr", description="test", status="active"))
    s.commit()
    return pid


def _make_service(s: Session) -> WorkOrderService:
    return WorkOrderService(
        SqlAlchemyWorkOrderRepository(s),
        SqlAlchemyProjectRepository(s),
    )


class TestReReview:
    def test_create_re_review_from_completed(self, db_session: Session):
        svc = _make_service(db_session)
        pid = _ensure_project(db_session)

        wo = svc.create_work_order(project_id=pid, name="Test", original_requirement="req")
        # Manually set completed
        from reqpilot.infrastructure.database.models.work_order import WorkOrderRecord

        rec = db_session.query(WorkOrderRecord).filter(WorkOrderRecord.id == wo.id).first()
        rec.status = "completed"
        rec.phase = "requirement_registration"
        db_session.commit()

        rr = svc.re_review(pid, wo.id)
        assert rr.workflow_version == 2
        assert rr.family_id == wo.family_id
        assert rr.source_work_order_id == wo.id
        assert rr.phase == WorkOrderPhase.DOCUMENT_PREPARATION
        assert rr.status == WorkOrderStatus.DRAFT
        assert rr.name == wo.name

    def test_non_completed_cannot_re_review(self, db_session: Session):
        svc = _make_service(db_session)
        pid = _ensure_project(db_session)

        wo = svc.create_work_order(project_id=pid, name="Test", original_requirement="req")
        with pytest.raises(ConflictError):
            svc.re_review(pid, wo.id)

    def test_duplicate_re_review_blocked_by_db(self, db_session: Session):
        """并发重复评审被 DB partial unique index 阻止。"""
        svc = _make_service(db_session)
        pid = _ensure_project(db_session)

        wo = svc.create_work_order(project_id=pid, name="Test", original_requirement="req")
        from reqpilot.infrastructure.database.models.work_order import WorkOrderRecord

        rec = db_session.query(WorkOrderRecord).filter(WorkOrderRecord.id == wo.id).first()
        rec.status = "completed"
        rec.phase = "requirement_registration"
        db_session.commit()

        # First re-review succeeds
        rr = svc.re_review(pid, wo.id)
        assert rr.workflow_version == 2

        # Second re-review should fail (unfinished V2 exists)
        with pytest.raises(Exception):  # noqa: B017
            # DB partial unique index prevents second unfinished version
            svc.re_review(pid, wo.id)

    def test_version_monotonic(self, db_session: Session):
        """版本号单调递增无复用。"""
        svc = _make_service(db_session)
        pid = _ensure_project(db_session)

        wo = svc.create_work_order(project_id=pid, name="Test", original_requirement="req")
        from reqpilot.infrastructure.database.models.work_order import WorkOrderRecord

        rec = db_session.query(WorkOrderRecord).filter(WorkOrderRecord.id == wo.id).first()
        rec.status = "completed"
        rec.phase = "requirement_registration"
        db_session.commit()

        rr = svc.re_review(pid, wo.id)
        assert rr.workflow_version == 2
        # Version 2 is now the highest; version 1 still exists
        assert rr.workflow_version > wo.workflow_version

    def test_previous_version_reference(self, db_session: Session):
        svc = _make_service(db_session)
        pid = _ensure_project(db_session)

        wo = svc.create_work_order(
            project_id=pid,
            name="Test",
            original_requirement="original",
            user_business_version="v1.0",
        )
        from reqpilot.infrastructure.database.models.work_order import WorkOrderRecord

        rec = db_session.query(WorkOrderRecord).filter(WorkOrderRecord.id == wo.id).first()
        rec.status = "completed"
        rec.phase = "requirement_registration"
        db_session.commit()

        rr = svc.re_review(pid, wo.id)
        ref = svc.get_previous_version_reference(pid, rr.id)
        assert ref["source_workflow_version"] == 1
        assert ref["source_name"] == "Test"
        doc = ref.get("document_preparation", {})
        assert doc.get("original_requirement") == "original"
        assert ref["source_user_business_version"] == "v1.0"

    def test_no_source_work_order_404(self, db_session: Session):
        svc = _make_service(db_session)
        pid = _ensure_project(db_session)

        wo = svc.create_work_order(project_id=pid, name="Test", original_requirement="req")
        with pytest.raises(NotFoundError):
            svc.get_previous_version_reference(pid, wo.id)

    def test_family_versions_list(self, db_session: Session):
        svc = _make_service(db_session)
        pid = _ensure_project(db_session)

        wo = svc.create_work_order(project_id=pid, name="Test", original_requirement="req")
        versions = svc.get_family_versions(pid, wo.family_id)
        assert len(versions) == 1
        assert versions[0].id == wo.id
