"""Phase 10A-4 最终补丁测试。"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy.orm import Session

from reqpilot.application.services.work_order_ai_service import (
    SaveDocumentPreparationInput,
    WorkOrderAIService,
)
from reqpilot.application.services.work_order_edit_lock_service import WorkOrderEditLockService
from reqpilot.application.services.work_order_review_service import WorkOrderReviewService
from reqpilot.application.services.work_order_service import WorkOrderService
from reqpilot.domain.enums import WorkOrderStatus
from reqpilot.domain.errors import ConflictError
from reqpilot.infrastructure.database.models.project import ProjectRecord
from reqpilot.infrastructure.database.models.work_order import WorkOrderRecord
from reqpilot.infrastructure.database.repositories.document_version_repository import (
    SqlAlchemyDocumentVersionRepository,
)
from reqpilot.infrastructure.database.repositories.project_repository import (
    SqlAlchemyProjectRepository,
)
from reqpilot.infrastructure.database.repositories.work_order_repository import (
    SqlAlchemyWorkOrderRepository,
)


def _ep(s: Session) -> UUID:
    e = s.query(ProjectRecord).filter(ProjectRecord.name == "_t10a4g").first()
    if e:
        return e.id
    p = uuid4()
    s.add(ProjectRecord(id=p, name="_t10a4g", description="t", status="active"))
    s.commit()
    return p


def _ws(s: Session) -> WorkOrderService:
    return WorkOrderService(SqlAlchemyWorkOrderRepository(s), SqlAlchemyProjectRepository(s))


def _wo(s: Session, p: UUID, phase: str = "document_preparation", status: str = "draft") -> UUID:
    svc = _ws(s)
    w = svc.create_work_order(project_id=p, name="T", original_requirement="R")
    r = s.query(WorkOrderRecord).filter(WorkOrderRecord.id == w.id).first()
    r.phase = phase
    r.status = status
    s.commit()
    return w.id


class TestEditLockExpiry:
    def test_expired_lock_new_acquisition(self, db_session, uow_factory):
        p = _ep(db_session)
        w = _wo(db_session, p)
        svc = WorkOrderEditLockService(uow_factory=uow_factory)
        svc.acquire(p, w, "session-a")
        from reqpilot.infrastructure.database.models.work_order_edit_lock import (
            WorkOrderEditLockRecord,
        )

        r = (
            db_session.query(WorkOrderEditLockRecord)
            .filter(
                WorkOrderEditLockRecord.work_order_id == w,
                WorkOrderEditLockRecord.released_at.is_(None),
            )
            .first()
        )
        r.expires_at = datetime.now(UTC) - timedelta(minutes=1)
        db_session.commit()
        r2 = svc.acquire(p, w, "session-b")
        assert r2.is_owner

    def test_heartbeat_extends(self, db_session, uow_factory):
        p = _ep(db_session)
        w = _wo(db_session, p)
        svc = WorkOrderEditLockService(uow_factory=uow_factory)
        r = svc.acquire(p, w, "session-a")
        hb = svc.heartbeat(p, w, "session-a", r.lock_token)
        assert hb.is_owner
        from reqpilot.infrastructure.database.models.work_order_edit_lock import (
            WorkOrderEditLockRecord,
        )

        rec = (
            db_session.query(WorkOrderEditLockRecord)
            .filter(
                WorkOrderEditLockRecord.work_order_id == w,
                WorkOrderEditLockRecord.released_at.is_(None),
            )
            .first()
        )
        assert rec.expires_at > datetime.now(UTC)


class TestAIResultsConcurrency:
    def test_stale_row_version_409(self, db_session, uow_factory):
        p = _ep(db_session)
        w = _wo(db_session, p, phase="ai_review", status="ai_review_pending_confirmation")
        svc = WorkOrderAIService(
            uow_factory=uow_factory, version_repo=SqlAlchemyDocumentVersionRepository(db_session)
        )
        with pytest.raises(ConflictError, match="row_version"):
            svc.update_ai_results(p, w, uuid4(), [], expected_row_version=99)


class TestReviewDecisionsConcurrency:
    def test_stale_row_version_409(self, db_session, uow_factory):
        p = _ep(db_session)
        w = _wo(db_session, p, phase="human_review", status="awaiting_human_review")
        svc = WorkOrderReviewService(uow_factory=uow_factory)
        with pytest.raises(ConflictError, match="row_version"):
            svc.save_decisions(p, w, [], uuid4(), expected_row_version=99)


class TestRequestIdConcurrent:
    def test_same_payload_once(self, db_session, uow_factory):
        p = _ep(db_session)
        w = _wo(db_session, p)
        svc = WorkOrderAIService(
            uow_factory=uow_factory, version_repo=SqlAlchemyDocumentVersionRepository(db_session)
        )
        rid = uuid4()
        a = svc.save_document_preparation(
            SaveDocumentPreparationInput(
                project_id=p,
                work_order_id=w,
                name="X",
                request_id=rid,
            )
        )
        b = svc.save_document_preparation(
            SaveDocumentPreparationInput(
                project_id=p,
                work_order_id=w,
                name="X",
                request_id=rid,
            )
        )
        assert b.row_version == a.row_version

    def test_different_payload_409(self, db_session, uow_factory):
        p = _ep(db_session)
        w = _wo(db_session, p)
        svc = WorkOrderAIService(
            uow_factory=uow_factory, version_repo=SqlAlchemyDocumentVersionRepository(db_session)
        )
        rid = uuid4()
        svc.save_document_preparation(
            SaveDocumentPreparationInput(
                project_id=p,
                work_order_id=w,
                name="A",
                request_id=rid,
            )
        )
        with pytest.raises(ConflictError, match="request_id"):
            svc.save_document_preparation(
                SaveDocumentPreparationInput(
                    project_id=p,
                    work_order_id=w,
                    name="B",
                    request_id=rid,
                )
            )


class TestWorkerCancellationConvergence:
    def test_running_to_cancelling(self, db_session, uow_factory):
        p = _ep(db_session)
        w = _wo(db_session, p, phase="ai_review", status="ai_review_running")
        vs = _ws(db_session)
        vd = vs.void_work_order(p, w)
        assert vd.status == WorkOrderStatus.CANCELLING
        assert vd.phase.value == "ai_review"

    def test_repeat_cancel_idempotent(self, db_session, uow_factory):
        p = _ep(db_session)
        w = _wo(db_session, p, phase="ai_review", status="ai_review_running")
        vs = _ws(db_session)
        vs.void_work_order(p, w)
        vs.void_work_order(p, w)


class TestPrevRefCompleteness:
    def test_has_registration_results(self, db_session):
        p = _ep(db_session)
        w = _wo(db_session, p)
        r = db_session.query(WorkOrderRecord).filter(WorkOrderRecord.id == w).first()
        r.status = "completed"
        r.phase = "requirement_registration"
        db_session.commit()
        vs = _ws(db_session)
        rr = vs.re_review(p, w)
        ref = vs.get_previous_version_reference(p, rr.id)
        assert "registration_results" in ref
        assert "evidence" in ref

    def test_has_evidence(self, db_session):
        p = _ep(db_session)
        w = _wo(db_session, p)
        r = db_session.query(WorkOrderRecord).filter(WorkOrderRecord.id == w).first()
        r.status = "completed"
        r.phase = "requirement_registration"
        db_session.commit()
        vs = _ws(db_session)
        rr = vs.re_review(p, w)
        ref = vs.get_previous_version_reference(p, rr.id)
        assert "evidence" in ref


class TestLifecycleDetail:
    def test_basic_fields(self, db_session, uow_factory):
        p = _ep(db_session)
        w = _wo(db_session, p)
        vs = _ws(db_session)
        wo = vs.get_work_order(p, w)
        assert wo.row_version == 1
        assert wo.phase.value == "document_preparation"
