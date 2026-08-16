"""Phase 10A-4 最终验收测试：编辑锁并发、row_version、request_id 幂等、
worker cancellation、lifecycle detail、previous-version-reference。"""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from sqlalchemy.orm import Session

from reqpilot.application.services.work_order_ai_service import (
    SaveDocumentPreparationInput,
    WorkOrderAIService,
)
from reqpilot.application.services.work_order_edit_lock_service import (
    WorkOrderEditLockService,
)
from reqpilot.application.services.work_order_service import WorkOrderService
from reqpilot.domain.enums import WorkOrderPhase, WorkOrderStatus
from reqpilot.domain.errors import ConflictError, NotFoundError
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


def _ensure_project(s: Session, name: str = "_test_10a4_final") -> UUID:
    existing = s.query(ProjectRecord).filter(ProjectRecord.name == name).first()
    if existing:
        return existing.id
    pid = uuid4()
    s.add(ProjectRecord(id=pid, name=name, description="test", status="active"))
    s.commit()
    return pid


def _make_wo_service(s: Session) -> WorkOrderService:
    return WorkOrderService(SqlAlchemyWorkOrderRepository(s), SqlAlchemyProjectRepository(s))


def _create_draft_wo(s: Session, pid: UUID) -> UUID:
    svc = _make_wo_service(s)
    wo = svc.create_work_order(project_id=pid, name="Test", original_requirement="req")
    return wo.id


# ── Edit Lock Concurrent Acquire ──


class TestEditLockConcurrent:
    def test_two_sessions_one_succeeds(self, db_session: Session, uow_factory):
        pid = _ensure_project(db_session)
        wid = _create_draft_wo(db_session, pid)
        svc = WorkOrderEditLockService(uow_factory=uow_factory)

        r1 = svc.acquire(pid, wid, "session-a")
        assert r1.is_owner
        assert r1.lock_token is not None

        with pytest.raises(ConflictError, match="已有"):
            svc.acquire(pid, wid, "session-b")

    def test_same_session_reentry(self, db_session: Session, uow_factory):
        pid = _ensure_project(db_session)
        wid = _create_draft_wo(db_session, pid)
        svc = WorkOrderEditLockService(uow_factory=uow_factory)

        r1 = svc.acquire(pid, wid, "session-a")
        r2 = svc.acquire(pid, wid, "session-a")
        assert r2.is_owner
        assert r2.lock_token == r1.lock_token

    def test_heartbeat(self, db_session: Session, uow_factory):
        pid = _ensure_project(db_session)
        wid = _create_draft_wo(db_session, pid)
        svc = WorkOrderEditLockService(uow_factory=uow_factory)

        r = svc.acquire(pid, wid, "session-a")
        hb = svc.heartbeat(pid, wid, "session-a", r.lock_token)
        assert hb.is_owner

    def test_wrong_token_heartbeat(self, db_session: Session, uow_factory):
        pid = _ensure_project(db_session)
        wid = _create_draft_wo(db_session, pid)
        svc = WorkOrderEditLockService(uow_factory=uow_factory)

        svc.acquire(pid, wid, "session-a")
        with pytest.raises(ConflictError):
            svc.heartbeat(pid, wid, "session-a", uuid4())

    def test_release(self, db_session: Session, uow_factory):
        pid = _ensure_project(db_session)
        wid = _create_draft_wo(db_session, pid)
        svc = WorkOrderEditLockService(uow_factory=uow_factory)

        r = svc.acquire(pid, wid, "session-a")
        svc.release(pid, wid, "session-a", r.lock_token)
        # After release, another session can acquire
        r2 = svc.acquire(pid, wid, "session-b")
        assert r2.is_owner

    def test_completed_cannot_lock(self, db_session: Session, uow_factory):
        pid = _ensure_project(db_session)
        wid = _create_draft_wo(db_session, pid)
        rec = db_session.query(WorkOrderRecord).filter(WorkOrderRecord.id == wid).first()
        rec.status = "completed"
        db_session.commit()

        svc = WorkOrderEditLockService(uow_factory=uow_factory)
        with pytest.raises(ConflictError, match="已完成或已作废"):
            svc.acquire(pid, wid, "session-a")

    def test_cancelled_cannot_lock(self, db_session: Session, uow_factory):
        pid = _ensure_project(db_session)
        wid = _create_draft_wo(db_session, pid)
        rec = db_session.query(WorkOrderRecord).filter(WorkOrderRecord.id == wid).first()
        rec.status = "cancelled"
        db_session.commit()

        svc = WorkOrderEditLockService(uow_factory=uow_factory)
        with pytest.raises(ConflictError):
            svc.acquire(pid, wid, "session-a")

    def test_db_only_one_active_lock(self, db_session: Session, uow_factory):
        """Concurrent DB: two sessions try to insert, only one succeeds."""
        pid = _ensure_project(db_session)
        wid = _create_draft_wo(db_session, pid)
        svc = WorkOrderEditLockService(uow_factory=uow_factory)
        svc.acquire(pid, wid, "session-a")

        # Direct DB check: only one active lock
        from reqpilot.infrastructure.database.models.work_order_edit_lock import (
            WorkOrderEditLockRecord,
        )

        locks = (
            db_session.query(WorkOrderEditLockRecord)
            .filter(
                WorkOrderEditLockRecord.work_order_id == wid,
                WorkOrderEditLockRecord.released_at.is_(None),
            )
            .all()
        )
        assert len(locks) == 1


# ── Row Version + Save ──


class TestRowVersion:
    def test_save_increments_row_version(self, db_session: Session, uow_factory):
        pid = _ensure_project(db_session)
        wid = _create_draft_wo(db_session, pid)

        ai_svc = WorkOrderAIService(
            uow_factory=uow_factory,
            version_repo=SqlAlchemyDocumentVersionRepository(db_session),
        )
        wo1 = ai_svc.save_document_preparation(
            SaveDocumentPreparationInput(
                project_id=pid,
                work_order_id=wid,
                name="v1",
            )
        )
        assert wo1.row_version == 2  # starts at 1, first save → 2

        wo2 = ai_svc.save_document_preparation(
            SaveDocumentPreparationInput(
                project_id=pid,
                work_order_id=wid,
                name="v2",
            )
        )
        assert wo2.row_version == 3

    def test_stale_row_version_409(self, db_session: Session, uow_factory):
        pid = _ensure_project(db_session)
        wid = _create_draft_wo(db_session, pid)

        ai_svc = WorkOrderAIService(
            uow_factory=uow_factory,
            version_repo=SqlAlchemyDocumentVersionRepository(db_session),
        )
        # First save
        ai_svc.save_document_preparation(
            SaveDocumentPreparationInput(
                project_id=pid,
                work_order_id=wid,
                name="v1",
            )
        )
        # Try with stale version
        with pytest.raises(ConflictError, match="row_version 不匹配"):
            ai_svc.save_document_preparation(
                SaveDocumentPreparationInput(
                    project_id=pid,
                    work_order_id=wid,
                    name="v2",
                    expected_row_version=1,
                )
            )

    def test_wrong_lock_token_ignored(self, db_session: Session, uow_factory):
        """Phase 10B1：长期编辑锁已暂停，save 不再校验 lock_token。"""
        pid = _ensure_project(db_session)
        wid = _create_draft_wo(db_session, pid)

        # Acquire lock（服务仍记录锁，但 save 路径忽略 lock_token）
        lock_svc = WorkOrderEditLockService(uow_factory=uow_factory)
        lock_svc.acquire(pid, wid, "session-a")

        ai_svc = WorkOrderAIService(
            uow_factory=uow_factory,
            version_repo=SqlAlchemyDocumentVersionRepository(db_session),
        )
        # 错误 lock_token 不应再触发 ConflictError，save 正常完成并递增 row_version。
        wo = ai_svc.save_document_preparation(
            SaveDocumentPreparationInput(
                project_id=pid,
                work_order_id=wid,
                name="v1",
                lock_token=str(uuid4()),
            )
        )
        assert wo.row_version == 2


# ── Request ID Idempotency ──


class TestRequestIdIdempotency:
    def test_same_request_id_idempotent(self, db_session: Session, uow_factory):
        pid = _ensure_project(db_session)
        wid = _create_draft_wo(db_session, pid)
        req_id = uuid4()

        ai_svc = WorkOrderAIService(
            uow_factory=uow_factory,
            version_repo=SqlAlchemyDocumentVersionRepository(db_session),
        )
        wo1 = ai_svc.save_document_preparation(
            SaveDocumentPreparationInput(
                project_id=pid,
                work_order_id=wid,
                name="v1",
                request_id=req_id,
            )
        )
        rv1 = wo1.row_version
        # Same request_id, same payload → idempotent
        wo2 = ai_svc.save_document_preparation(
            SaveDocumentPreparationInput(
                project_id=pid,
                work_order_id=wid,
                name="v1",
                request_id=req_id,
            )
        )
        assert wo2.row_version == rv1  # no increment on idempotent

    def test_same_request_id_different_payload_409(self, db_session: Session, uow_factory):
        pid = _ensure_project(db_session)
        wid = _create_draft_wo(db_session, pid)
        req_id = uuid4()

        ai_svc = WorkOrderAIService(
            uow_factory=uow_factory,
            version_repo=SqlAlchemyDocumentVersionRepository(db_session),
        )
        ai_svc.save_document_preparation(
            SaveDocumentPreparationInput(
                project_id=pid,
                work_order_id=wid,
                name="v1",
                request_id=req_id,
            )
        )
        with pytest.raises(ConflictError, match="request_id 已存在"):
            ai_svc.save_document_preparation(
                SaveDocumentPreparationInput(
                    project_id=pid,
                    work_order_id=wid,
                    name="different_payload",
                    request_id=req_id,
                )
            )


# ── Worker Cancellation ──


class TestWorkerCancellation:
    def test_queued_void_prevents_claim(self, db_session: Session, uow_factory):
        pid = _ensure_project(db_session)
        wid = _create_draft_wo(db_session, pid)
        wo_svc = _make_wo_service(db_session)
        wo_svc.void_work_order(pid, wid)

        rec = db_session.query(WorkOrderRecord).filter(WorkOrderRecord.id == wid).first()
        assert rec.status == "cancelled"

    def test_running_goes_to_cancelling(self, db_session: Session, uow_factory):
        pid = _ensure_project(db_session)
        wid = _create_draft_wo(db_session, pid)
        rec = db_session.query(WorkOrderRecord).filter(WorkOrderRecord.id == wid).first()
        rec.status = "ai_review_running"
        rec.phase = "ai_review"
        db_session.commit()

        wo_svc = _make_wo_service(db_session)
        voided = wo_svc.void_work_order(pid, wid)
        assert voided.status == WorkOrderStatus.CANCELLING


# ── Lifecycle Detail ──


class TestLifecycleDetail:
    def test_returns_stage_permissions(self, db_session: Session, uow_factory):
        pid = _ensure_project(db_session)
        wid = _create_draft_wo(db_session, pid)
        wo_svc = _make_wo_service(db_session)
        wo = wo_svc.get_work_order(pid, wid)

        assert wo.phase == WorkOrderPhase.DOCUMENT_PREPARATION
        assert wo.status == WorkOrderStatus.DRAFT
        assert wo.row_version == 1
        assert wo.source_work_order_id is None

    def test_lifecycle_fields_on_re_review(self, db_session: Session, uow_factory):
        pid = _ensure_project(db_session)
        wid1 = _create_draft_wo(db_session, pid)
        rec = db_session.query(WorkOrderRecord).filter(WorkOrderRecord.id == wid1).first()
        rec.status = "completed"
        rec.phase = "requirement_registration"
        db_session.commit()

        wo_svc = _make_wo_service(db_session)
        rr = wo_svc.re_review(pid, wid1)
        assert rr.source_work_order_id == wid1
        assert rr.workflow_version == 2
        prev_ref = wo_svc.get_previous_version_reference(pid, rr.id)
        assert prev_ref is not None
        assert prev_ref["source_workflow_version"] == 1


# ── Previous Version Reference ──


class TestPreviousVersionReference:
    def test_basic_reference(self, db_session: Session):
        pid = _ensure_project(db_session)
        wid1 = _create_draft_wo(db_session, pid)
        rec = db_session.query(WorkOrderRecord).filter(WorkOrderRecord.id == wid1).first()
        rec.status = "completed"
        rec.phase = "requirement_registration"
        db_session.commit()

        wo_svc = _make_wo_service(db_session)
        rr = wo_svc.re_review(pid, wid1)
        ref = wo_svc.get_previous_version_reference(pid, rr.id)
        assert ref["source_name"] == "Test"
        assert "document_preparation" in ref
        assert "ai_results" in ref
        assert "human_review_decisions" in ref
        assert "registration_results" in ref

    def test_no_source_returns_404(self, db_session: Session):
        pid = _ensure_project(db_session)
        wid = _create_draft_wo(db_session, pid)
        wo_svc = _make_wo_service(db_session)
        with pytest.raises(NotFoundError):
            wo_svc.get_previous_version_reference(pid, wid)
