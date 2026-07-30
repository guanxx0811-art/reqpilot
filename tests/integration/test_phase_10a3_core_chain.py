"""Phase 10A-3 核心集成链路测试——人工审核 → 需求登记 → 完成。"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from sqlalchemy.orm import Session

from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.application.services.work_order_registration_service import (
    WorkOrderRegistrationService,
)
from reqpilot.application.services.work_order_review_service import (
    ReviewDecisionInput,
    WorkOrderReviewService,
)
from reqpilot.domain.errors import ValidationError
from reqpilot.infrastructure.database.models.project import ProjectRecord
from reqpilot.infrastructure.database.models.requirement import RequirementRecord
from reqpilot.infrastructure.database.models.requirement_version import (
    RequirementVersionRecord,
)
from reqpilot.infrastructure.database.models.review_run import ReviewRunRecord
from reqpilot.infrastructure.database.models.work_order import WorkOrderRecord


def _ensure_project(s: Session) -> UUID:
    existing = s.query(ProjectRecord).filter(ProjectRecord.name == "_test_10a3").first()
    if existing:
        return existing.id
    pid = uuid4()
    s.add(ProjectRecord(id=pid, name="_test_10a3", description="10A-3", status="active"))
    s.commit()
    return pid


def _create_work_order(
    s: Session,
    project_id: UUID,
    phase: str = "human_review",
    status: str = "awaiting_human_review",
) -> UUID:
    wid = uuid4()
    fid = uuid4()
    s.add(
        WorkOrderRecord(
            id=wid,
            project_id=project_id,
            family_id=fid,
            workflow_version=1,
            name="_test_wo_10a3",
            phase=phase,
            status=status,
            original_requirement="测试原始需求",
        )
    )
    s.commit()
    return wid


def _create_review_run(s: Session, project_id: UUID, work_order_id: UUID) -> UUID:
    rid = uuid4()
    s.add(
        ReviewRunRecord(
            id=rid,
            project_id=project_id,
            work_order_id=work_order_id,
            review_goal="测试评审",
            status="completed",
            completed_at=datetime.now(UTC),
        )
    )
    s.flush()
    return rid


def _create_ai_requirement(s: Session, project_id: UUID, review_run_id: UUID) -> UUID:
    """创建 AI 候选 Requirement + RequirementVersion，返回 requirement_id。"""
    req_id = uuid4()
    ver_id = uuid4()
    s.add(
        RequirementRecord(
            id=req_id,
            project_id=project_id,
            created_by_review_run_id=review_run_id,
            origin_key=f"TEST_REQ_{str(req_id)[:8]}",
            status="draft",
            current_version=1,
        )
    )
    s.flush()
    s.add(
        RequirementVersionRecord(
            id=ver_id,
            project_id=project_id,
            requirement_id=req_id,
            review_run_id=review_run_id,
            version_number=1,
            title=f"测试需求 {str(req_id)[:8]}",
            description="AI 自动生成的需求描述",
            requirement_type="functional",
            risk_level="medium",
        )
    )
    s.commit()
    return req_id


class TestSavePartialDecisions:
    """保存部分决定——不推进阶段。"""

    def test_save_one_of_two(self, db_session: Session, uow_factory: Callable[[], UnitOfWork]):
        pid = _ensure_project(db_session)
        wid = _create_work_order(db_session, pid)
        run_id = _create_review_run(db_session, pid, wid)
        req1_id = _create_ai_requirement(db_session, pid, run_id)
        # Create second AI candidate but don't decide on it (partial save test)
        _create_ai_requirement(db_session, pid, run_id)

        # Set current_review_run_id
        wo_rec = db_session.query(WorkOrderRecord).filter(WorkOrderRecord.id == wid).first()
        wo_rec.current_review_run_id = run_id
        db_session.commit()

        service = WorkOrderReviewService(uow_factory=uow_factory)
        result = service.save_decisions(
            project_id=pid,
            work_order_id=wid,
            decisions_input=[
                ReviewDecisionInput(
                    requirement_id=req1_id,
                    decision="confirmed",
                    registry_action="create_new",
                ),
            ],
            submission_id=uuid4(),
        )

        assert result.accepted_count == 1
        assert not result.idempotent
        assert result.work_order_status == "human_review_in_progress"
        assert result.work_order_phase == "human_review"


class TestCompleteReviewAndRegister:
    """完成审核并提交——全部决定 → 自动登记。"""

    def test_save_all_then_complete(
        self, db_session: Session, uow_factory: Callable[[], UnitOfWork]
    ):
        pid = _ensure_project(db_session)
        wid = _create_work_order(db_session, pid)
        run_id = _create_review_run(db_session, pid, wid)
        req1_id = _create_ai_requirement(db_session, pid, run_id)
        req2_id = _create_ai_requirement(db_session, pid, run_id)

        wo_rec = db_session.query(WorkOrderRecord).filter(WorkOrderRecord.id == wid).first()
        wo_rec.current_review_run_id = run_id
        db_session.commit()

        # Step 1: Save all
        rv = WorkOrderReviewService(uow_factory=uow_factory)
        rv.save_decisions(
            project_id=pid,
            work_order_id=wid,
            decisions_input=[
                ReviewDecisionInput(
                    requirement_id=req1_id,
                    decision="confirmed",
                    registry_action="create_new",
                ),
                ReviewDecisionInput(
                    requirement_id=req2_id,
                    decision="rejected",
                    rejection_reason="不适用",
                ),
            ],
            submission_id=uuid4(),
        )

        # Step 2: Complete
        reg = WorkOrderRegistrationService(uow_factory=uow_factory)
        result = reg.submit_and_register(pid, wid)

        assert result.confirmed_count == 1
        assert result.rejected_count == 1
        assert result.create_new_count == 1
        assert len(result.failed_entries) == 0
        assert result.work_order_status == "completed"

    def test_blocked_when_undecided(
        self, db_session: Session, uow_factory: Callable[[], UnitOfWork]
    ):
        pid = _ensure_project(db_session)
        wid = _create_work_order(db_session, pid)
        run_id = _create_review_run(db_session, pid, wid)
        req1_id = _create_ai_requirement(db_session, pid, run_id)
        _create_ai_requirement(db_session, pid, run_id)

        wo_rec = db_session.query(WorkOrderRecord).filter(WorkOrderRecord.id == wid).first()
        wo_rec.current_review_run_id = run_id
        db_session.commit()

        rv = WorkOrderReviewService(uow_factory=uow_factory)
        rv.save_decisions(
            project_id=pid,
            work_order_id=wid,
            decisions_input=[
                ReviewDecisionInput(
                    requirement_id=req1_id,
                    decision="confirmed",
                    registry_action="create_new",
                ),
            ],
            submission_id=uuid4(),
        )

        reg = WorkOrderRegistrationService(uow_factory=uow_factory)
        with pytest.raises(ValidationError, match="未决定"):
            reg.submit_and_register(pid, wid)


class TestIdempotency:
    """幂等测试。"""

    def test_repeat_same_submission_id(
        self, db_session: Session, uow_factory: Callable[[], UnitOfWork]
    ):
        pid = _ensure_project(db_session)
        wid = _create_work_order(db_session, pid)
        run_id = _create_review_run(db_session, pid, wid)
        req1_id = _create_ai_requirement(db_session, pid, run_id)

        wo_rec = db_session.query(WorkOrderRecord).filter(WorkOrderRecord.id == wid).first()
        wo_rec.current_review_run_id = run_id
        db_session.commit()

        sub_id = uuid4()
        service = WorkOrderReviewService(uow_factory=uow_factory)

        r1 = service.save_decisions(
            project_id=pid,
            work_order_id=wid,
            decisions_input=[
                ReviewDecisionInput(
                    requirement_id=req1_id,
                    decision="confirmed",
                    registry_action="create_new",
                ),
            ],
            submission_id=sub_id,
        )
        assert not r1.idempotent

        r2 = service.save_decisions(
            project_id=pid,
            work_order_id=wid,
            decisions_input=[
                ReviewDecisionInput(
                    requirement_id=req1_id,
                    decision="confirmed",
                    registry_action="create_new",
                ),
            ],
            submission_id=sub_id,
        )
        assert r2.idempotent
        assert r2.accepted_count == 1


class TestReviewDetail:
    """审核详情查询。"""

    def test_returns_candidates_and_decisions(
        self, db_session: Session, uow_factory: Callable[[], UnitOfWork]
    ):
        pid = _ensure_project(db_session)
        wid = _create_work_order(db_session, pid)
        run_id = _create_review_run(db_session, pid, wid)
        req_id = _create_ai_requirement(db_session, pid, run_id)

        wo_rec = db_session.query(WorkOrderRecord).filter(WorkOrderRecord.id == wid).first()
        wo_rec.current_review_run_id = run_id
        db_session.commit()

        service = WorkOrderReviewService(uow_factory=uow_factory)
        service.save_decisions(
            project_id=pid,
            work_order_id=wid,
            decisions_input=[
                ReviewDecisionInput(
                    requirement_id=req_id,
                    decision="confirmed",
                    registry_action="create_new",
                ),
            ],
            submission_id=uuid4(),
        )

        detail = service.get_review_detail(pid, wid)
        assert len(detail["ai_candidates"]) == 1
        assert len(detail["saved_decisions"]) == 1
        assert detail["saved_decisions"][0]["decision"] == "confirmed"


class TestRetryRegistration:
    """登记重试。"""

    def test_successful_registration_then_completed(
        self, db_session: Session, uow_factory: Callable[[], UnitOfWork]
    ):
        pid = _ensure_project(db_session)
        wid = _create_work_order(db_session, pid)
        run_id = _create_review_run(db_session, pid, wid)
        req_id = _create_ai_requirement(db_session, pid, run_id)

        wo_rec = db_session.query(WorkOrderRecord).filter(WorkOrderRecord.id == wid).first()
        wo_rec.current_review_run_id = run_id
        db_session.commit()

        rv = WorkOrderReviewService(uow_factory=uow_factory)
        rv.save_decisions(
            project_id=pid,
            work_order_id=wid,
            decisions_input=[
                ReviewDecisionInput(
                    requirement_id=req_id,
                    decision="confirmed",
                    registry_action="create_new",
                ),
            ],
            submission_id=uuid4(),
        )

        reg = WorkOrderRegistrationService(uow_factory=uow_factory)
        result = reg.submit_and_register(pid, wid)
        assert result.work_order_status == "completed"
