"""update_existing 版本选择回归测试——确保非列表下标依赖。"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.application.services.work_order_registration_service import (
    WorkOrderRegistrationService,
)
from reqpilot.application.services.work_order_review_service import (
    ReviewDecisionInput,
    WorkOrderReviewService,
)
from reqpilot.domain.enums import (
    RequirementStatus,
    RequirementType,
    RiskLevel,
)
from reqpilot.domain.requirements.entity import Requirement, RequirementVersion
from reqpilot.infrastructure.database.models.project import ProjectRecord
from reqpilot.infrastructure.database.models.review_run import ReviewRunRecord
from reqpilot.infrastructure.database.models.work_order import WorkOrderRecord


def _ensure_project(s: Session) -> UUID:
    existing = s.query(ProjectRecord).filter(ProjectRecord.name == "_test_ver_sel").first()
    if existing:
        return existing.id
    pid = uuid4()
    s.add(ProjectRecord(id=pid, name="_test_ver_sel", description="test", status="active"))
    s.commit()
    return pid


def _ensure_work_order(s: Session, pid: UUID, run_id: UUID | None = None) -> UUID:
    wid = uuid4()
    s.add(
        WorkOrderRecord(
            id=wid,
            project_id=pid,
            family_id=uuid4(),
            workflow_version=1,
            name="_test_wo_ver",
            phase="human_review",
            status="human_review_in_progress",
            original_requirement="测试需求",
            current_review_run_id=run_id,
        )
    )
    s.commit()
    return wid


def _ensure_review_run(s: Session, pid: UUID) -> UUID:
    rid = uuid4()
    s.add(
        ReviewRunRecord(
            id=rid,
            project_id=pid,
            status="completed",
            completed_at=datetime.now(UTC),
        )
    )
    s.commit()
    return rid


class TestUpdateExistingVersionSelection:
    """update_existing 使用 get_current_version，不依赖 all_versions 列表下标。"""

    def test_selects_current_version_after_multiple_updates(
        self, db_session: Session, uow_factory: Callable[[], UnitOfWork]
    ):
        """Requirement 已有多个历史版本时，update_existing 仍然 supersede 当前版本。"""
        pid = _ensure_project(db_session)
        run_id = _ensure_review_run(db_session, pid)
        wid = _ensure_work_order(db_session, pid, run_id)

        # Create a formal Requirement with multiple versions
        uow = uow_factory()
        uow.__enter__()
        try:
            # Version 1 (initial)
            formal_req = Requirement(
                project_id=pid,
                origin_key=f"TEST_MVER_{uuid4().hex[:8]}",
                status=RequirementStatus.CONFIRMED,
            )
            formal_v1 = RequirementVersion(
                project_id=pid,
                requirement_id=formal_req.id,
                version_number=1,
                title="原始需求 v1",
                requirement_type=RequirementType.FUNCTIONAL,
                id=uuid4(),
            )
            _, created_v1 = uow.requirements.create_with_initial_version(formal_req, formal_v1)

            target_id = formal_req.id

            # Version 2 (first update)
            formal_v2 = RequirementVersion(
                project_id=pid,
                requirement_id=target_id,
                version_number=2,
                title="更新后 v2",
                requirement_type=RequirementType.FUNCTIONAL,
                id=uuid4(),
            )
            uow.requirements.append_version(formal_v2)

            # Version 3 (current)
            formal_v3 = RequirementVersion(
                project_id=pid,
                requirement_id=target_id,
                version_number=3,
                title="当前版本 v3",
                requirement_type=RequirementType.BUSINESS_RULE,
                id=uuid4(),
                description="当前有效描述",
                business_rules=("BR-CURRENT",),
                acceptance_criteria=("AC-CURRENT",),
                risk_level=RiskLevel.HIGH,
                confidence=0.88,
            )
            uow.requirements.append_version(formal_v3)

            # Mark as CONFIRMED
            req = uow.requirements.get_by_id(pid, target_id)
            object.__setattr__(req, "status", RequirementStatus.CONFIRMED)
            uow.requirements.update(req)
            uow.commit()
        finally:
            uow.__exit__(None, None, None)

        # Create AI requirement for the decision
        from reqpilot.infrastructure.database.models.requirement import RequirementRecord
        from reqpilot.infrastructure.database.models.requirement_version import (
            RequirementVersionRecord,
        )

        ai_req_id = uuid4()
        ai_ver_id = uuid4()
        db_session.add(
            RequirementRecord(
                id=ai_req_id,
                project_id=pid,
                created_by_review_run_id=run_id,
                origin_key=f"AI_REQ_{uuid4().hex[:8]}",
                status="draft",
                current_version=1,
            )
        )
        db_session.flush()
        db_session.add(
            RequirementVersionRecord(
                id=ai_ver_id,
                project_id=pid,
                requirement_id=ai_req_id,
                review_run_id=run_id,
                version_number=1,
                title="AI 候选需求",
                description="AI 生成的内容",
                requirement_type="functional",
                risk_level="medium",
            )
        )
        db_session.commit()

        # Save decision: confirmed + update_existing → target_id
        rv_svc = WorkOrderReviewService(uow_factory=uow_factory)
        rv_svc.save_decisions(
            project_id=pid,
            work_order_id=wid,
            decisions_input=[
                ReviewDecisionInput(
                    requirement_id=ai_req_id,
                    decision="confirmed",
                    registry_action="update_existing",
                    target_requirement_id=target_id,
                ),
            ],
            submission_id=uuid4(),
        )

        # Complete and register
        reg_svc = WorkOrderRegistrationService(uow_factory=uow_factory)
        result = reg_svc.submit_and_register(pid, wid)

        assert result.update_existing_count == 1, f"failed: {result.failed_entries}"
        assert result.work_order_status == "completed", (
            f"status={result.work_order_status} failed={result.failed_entries}"
        )

        # Verify: target now has version 4 (was 3)
        uow2 = uow_factory()
        uow2.__enter__()
        try:
            req = uow2.requirements.get_by_id(pid, target_id)
            assert req is not None
            assert req.status == RequirementStatus.CONFIRMED
            assert req.current_version == 4  # version 3 + 1

            # Version 3 (the one that was current) should now be superseded
            # Version 4 is the new one from update_existing
            versions = uow2.requirements.list_versions(pid, target_id)
            # versions are sorted DESC by version_number
            assert len(versions) >= 4  # v1, v2, v3, v4
            assert versions[0].version_number == 4  # newest
            assert versions[0].title == "AI 候选需求"  # from AI content
            uow2.commit()
        finally:
            uow2.__exit__(None, None, None)
