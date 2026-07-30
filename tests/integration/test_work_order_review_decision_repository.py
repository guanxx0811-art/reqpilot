"""WorkOrderReviewDecision Repository 集成测试。"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from sqlalchemy.orm import Session

from reqpilot.domain.errors import ConflictError
from reqpilot.domain.work_orders.review_decision import (
    RegistryAction,
    WorkOrderReviewDecision,
    WorkOrderReviewDecisionType,
)
from reqpilot.infrastructure.database.models.project import ProjectRecord
from reqpilot.infrastructure.database.models.requirement import RequirementRecord
from reqpilot.infrastructure.database.models.review_run import ReviewRunRecord
from reqpilot.infrastructure.database.models.work_order import WorkOrderRecord
from reqpilot.infrastructure.database.repositories.work_order_review_decision_repository import (
    SqlAlchemyWorkOrderReviewDecisionRepository,
)


def _ensure_project(s: Session) -> UUID:
    existing = s.query(ProjectRecord).filter(ProjectRecord.name == "_test_wo_review").first()
    if existing:
        return existing.id
    pid = uuid4()
    s.add(ProjectRecord(id=pid, name="_test_wo_review", description="test", status="active"))
    s.commit()
    return pid


def _ensure_work_order(s: Session, pid: UUID) -> UUID:
    wid = uuid4()
    s.add(
        WorkOrderRecord(
            id=wid,
            project_id=pid,
            family_id=uuid4(),
            workflow_version=1,
            name="_test_wo",
            phase="human_review",
            status="awaiting_human_review",
            original_requirement="测试需求",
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


def _ensure_requirement(s: Session, pid: UUID) -> UUID:
    rid = uuid4()
    s.add(
        RequirementRecord(
            id=rid,
            project_id=pid,
            origin_key=f"TEST_{str(rid)[:8]}",
            status="draft",
            current_version=1,
        )
    )
    s.commit()
    return rid


def _make_decision(pid, wid, run_id, req_id, **kw):
    decision = kw.get("decision", WorkOrderReviewDecisionType.CONFIRMED)
    registry_action = kw.get("registry_action")
    if decision is not WorkOrderReviewDecisionType.REJECTED and registry_action is None:
        registry_action = RegistryAction.CREATE_NEW

    return WorkOrderReviewDecision(
        project_id=pid,
        work_order_id=wid,
        review_run_id=run_id,
        requirement_id=req_id,
        decision=decision,
        registry_action=registry_action,
        edited_content=kw.get("edited_content"),
        clarification_note=kw.get("clarification_note"),
        rejection_reason=kw.get("rejection_reason"),
        target_requirement_id=kw.get("target_requirement_id"),
        submission_id=kw.get("submission_id", uuid4()),
        decided_at=kw.get("decided_at", datetime.now(UTC)),
    )


class TestCreateAndRetrieve:
    def test_create_and_get_by_id(self, db_session: Session):
        repo = SqlAlchemyWorkOrderReviewDecisionRepository(db_session)
        pid = _ensure_project(db_session)
        wid = _ensure_work_order(db_session, pid)
        run_id = _ensure_review_run(db_session, pid)
        req_id = _ensure_requirement(db_session, pid)

        dec = _make_decision(pid, wid, run_id, req_id)
        created = repo.create(dec)
        assert created.requirement_id == req_id

        found = repo.get_by_requirement(pid, wid, run_id, req_id)
        assert found is not None
        assert found.id == created.id

    def test_list_by_work_order(self, db_session: Session):
        repo = SqlAlchemyWorkOrderReviewDecisionRepository(db_session)
        pid = _ensure_project(db_session)
        wid = _ensure_work_order(db_session, pid)
        run_id = _ensure_review_run(db_session, pid)
        req_id = _ensure_requirement(db_session, pid)

        repo.create(_make_decision(pid, wid, run_id, req_id))
        all_decisions = repo.list_by_work_order(pid, wid)
        assert len(all_decisions) == 1

    def test_list_by_review_run(self, db_session: Session):
        repo = SqlAlchemyWorkOrderReviewDecisionRepository(db_session)
        pid = _ensure_project(db_session)
        wid = _ensure_work_order(db_session, pid)
        run_id = _ensure_review_run(db_session, pid)
        req_id = _ensure_requirement(db_session, pid)

        repo.create(_make_decision(pid, wid, run_id, req_id))
        found = repo.list_by_review_run(pid, run_id)
        assert len(found) == 1


class TestBatchCreate:
    def test_create_batch(self, db_session: Session):
        repo = SqlAlchemyWorkOrderReviewDecisionRepository(db_session)
        pid = _ensure_project(db_session)
        wid = _ensure_work_order(db_session, pid)
        run_id = _ensure_review_run(db_session, pid)
        req1 = _ensure_requirement(db_session, pid)
        req2 = _ensure_requirement(db_session, pid)

        created = repo.create_batch(
            [
                _make_decision(pid, wid, run_id, req1),
                _make_decision(pid, wid, run_id, req2),
            ]
        )
        assert len(created) == 2


class TestUniqueConstraints:
    def test_duplicate_candidate_raises_conflict(self, db_session: Session):
        repo = SqlAlchemyWorkOrderReviewDecisionRepository(db_session)
        pid = _ensure_project(db_session)
        wid = _ensure_work_order(db_session, pid)
        run_id = _ensure_review_run(db_session, pid)
        req_id = _ensure_requirement(db_session, pid)

        repo.create(_make_decision(pid, wid, run_id, req_id))

        with pytest.raises(ConflictError):
            repo.create(
                _make_decision(
                    pid,
                    wid,
                    run_id,
                    req_id,
                    decision=WorkOrderReviewDecisionType.REJECTED,
                    rejection_reason="重复",
                )
            )

    def test_same_submission_id_multiple_decisions_allowed(self, db_session: Session):
        repo = SqlAlchemyWorkOrderReviewDecisionRepository(db_session)
        pid = _ensure_project(db_session)
        wid = _ensure_work_order(db_session, pid)
        run_id = _ensure_review_run(db_session, pid)
        req1 = _ensure_requirement(db_session, pid)
        req2 = _ensure_requirement(db_session, pid)
        sub_id = uuid4()

        # 同一批次的多条决定共享同一 submission_id，应该可以创建
        created = repo.create_batch(
            [
                _make_decision(pid, wid, run_id, req1, submission_id=sub_id),
                _make_decision(pid, wid, run_id, req2, submission_id=sub_id),
            ]
        )
        assert len(created) == 2


class TestSubmissionIdLookup:
    def test_get_by_submission_id(self, db_session: Session):
        repo = SqlAlchemyWorkOrderReviewDecisionRepository(db_session)
        pid = _ensure_project(db_session)
        wid = _ensure_work_order(db_session, pid)
        run_id = _ensure_review_run(db_session, pid)
        req1 = _ensure_requirement(db_session, pid)
        req2 = _ensure_requirement(db_session, pid)
        sub_id = uuid4()

        repo.create_batch(
            [
                _make_decision(pid, wid, run_id, req1, submission_id=sub_id),
                _make_decision(pid, wid, run_id, req2, submission_id=sub_id),
            ]
        )
        found = repo.get_by_submission_id(pid, wid, sub_id)
        assert len(found) == 2

    def test_get_by_unknown_submission_id(self, db_session: Session):
        repo = SqlAlchemyWorkOrderReviewDecisionRepository(db_session)
        pid = _ensure_project(db_session)
        wid = _ensure_work_order(db_session, pid)

        found = repo.get_by_submission_id(pid, wid, uuid4())
        assert len(found) == 0


class TestDecisionTypes:
    def test_all_decision_types_stored(self, db_session: Session):
        from reqpilot.domain.enums import RequirementType
        from reqpilot.domain.requirements.entity import RequirementVersion

        repo = SqlAlchemyWorkOrderReviewDecisionRepository(db_session)
        pid = _ensure_project(db_session)
        wid = _ensure_work_order(db_session, pid)
        run_id = _ensure_review_run(db_session, pid)
        req1 = _ensure_requirement(db_session, pid)
        req2 = _ensure_requirement(db_session, pid)
        req3 = _ensure_requirement(db_session, pid)
        req4 = _ensure_requirement(db_session, pid)
        sub_id = uuid4()

        edited = RequirementVersion(
            project_id=pid,
            requirement_id=req2,
            version_number=1,
            title="修改后",
            requirement_type=RequirementType.FUNCTIONAL,
        )

        created = repo.create_batch(
            [
                _make_decision(
                    pid,
                    wid,
                    run_id,
                    req1,
                    submission_id=sub_id,
                    registry_action=RegistryAction.CREATE_NEW,
                ),
                _make_decision(
                    pid,
                    wid,
                    run_id,
                    req2,
                    submission_id=sub_id,
                    decision=WorkOrderReviewDecisionType.CONFIRMED_AFTER_EDIT,
                    edited_content=edited,
                    registry_action=RegistryAction.UPDATE_EXISTING,
                    target_requirement_id=req1,
                ),
                _make_decision(
                    pid,
                    wid,
                    run_id,
                    req3,
                    submission_id=sub_id,
                    decision=WorkOrderReviewDecisionType.CLARIFICATION_REQUIRED,
                    clarification_note="待确认",
                    registry_action=RegistryAction.CREATE_NEW,
                ),
                _make_decision(
                    pid,
                    wid,
                    run_id,
                    req4,
                    submission_id=sub_id,
                    decision=WorkOrderReviewDecisionType.REJECTED,
                    rejection_reason="不适用",
                ),
            ]
        )
        assert len(created) == 4

        found = repo.list_by_review_run(pid, run_id)
        types = {d.decision for d in found}
        assert types == set(WorkOrderReviewDecisionType)
