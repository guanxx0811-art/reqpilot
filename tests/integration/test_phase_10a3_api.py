"""Phase 10A-3 API TestClient 集成测试。"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.infrastructure.database.models.project import ProjectRecord
from reqpilot.infrastructure.database.models.requirement import RequirementRecord
from reqpilot.infrastructure.database.models.requirement_version import (
    RequirementVersionRecord,
)
from reqpilot.infrastructure.database.models.review_run import ReviewRunRecord
from reqpilot.infrastructure.database.models.work_order import WorkOrderRecord


def _wo_url(pid: UUID, wid: UUID, suffix: str = "") -> str:
    base = f"/projects/{pid}/work-orders/{wid}"
    return f"{base}{suffix}"


class TestSaveDecisionsRoute:
    """POST /review-decisions 路由注册与错误响应。"""

    def test_404_nonexistent_work_order(self, client: TestClient, db_session: Session):
        pid = _ensure_project_via_session(db_session)
        body = {
            "submission_id": str(uuid4()),
            "decisions": [
                {
                    "requirement_id": str(uuid4()),
                    "decision": "confirmed",
                    "registry_action": "create_new",
                }
            ],
        }
        r = client.post(_wo_url(pid, uuid4(), "/review-decisions"), json=body)
        assert r.status_code == 404

    def test_404_cross_project(self, client: TestClient, db_session: Session):
        pid = _ensure_project_via_session(db_session)
        other_pid = _ensure_project_via_session(db_session, "_test_other_api")
        wid = _create_work_order_via_session(db_session, pid)

        body = {
            "submission_id": str(uuid4()),
            "decisions": [
                {
                    "requirement_id": str(uuid4()),
                    "decision": "confirmed",
                    "registry_action": "create_new",
                }
            ],
        }
        r = client.post(_wo_url(other_pid, wid, "/review-decisions"), json=body)
        assert r.status_code == 404

    def test_422_invalid_decision_type(self, client: TestClient, db_session: Session):
        pid = _ensure_project_via_session(db_session)
        wid = _create_work_order_via_session(db_session, pid)

        body = {
            "submission_id": str(uuid4()),
            "decisions": [
                {
                    "requirement_id": str(uuid4()),
                    "decision": "invalid_type",
                    "registry_action": "create_new",
                }
            ],
        }
        r = client.post(_wo_url(pid, wid, "/review-decisions"), json=body)
        assert r.status_code == 422

    def test_422_missing_decision_field(self, client: TestClient, db_session: Session):
        pid = _ensure_project_via_session(db_session)
        wid = _create_work_order_via_session(db_session, pid)

        body = {
            "submission_id": str(uuid4()),
            "decisions": [
                {
                    "requirement_id": str(uuid4()),
                    # missing decision field
                }
            ],
        }
        r = client.post(_wo_url(pid, wid, "/review-decisions"), json=body)
        assert r.status_code == 422

    def test_409_wrong_phase(self, client: TestClient, db_session: Session):
        pid = _ensure_project_via_session(db_session)
        # Create work order in wrong phase
        wid = _create_work_order_via_session(db_session, pid, phase="document_preparation")

        body = {
            "submission_id": str(uuid4()),
            "decisions": [
                {
                    "requirement_id": str(uuid4()),
                    "decision": "confirmed",
                    "registry_action": "create_new",
                }
            ],
        }
        r = client.post(_wo_url(pid, wid, "/review-decisions"), json=body)
        assert r.status_code == 409

    def test_get_detail_route_registered(self, client: TestClient, db_session: Session):
        pid = _ensure_project_via_session(db_session)
        wid = _create_work_order_via_session(db_session, pid)

        r = client.get(_wo_url(pid, wid, "/review-detail"))
        assert r.status_code == 200, r.text

    def test_complete_review_route_registered(self, client: TestClient, db_session: Session):
        pid = _ensure_project_via_session(db_session)
        wid = _create_work_order_via_session(db_session, pid)

        r = client.post(_wo_url(pid, wid, "/complete-review"))
        assert r.status_code in (200, 409, 422)

    def test_retry_registration_route_registered(self, client: TestClient, db_session: Session):
        pid = _ensure_project_via_session(db_session)
        wid = _create_work_order_via_session(db_session, pid)

        r = client.post(_wo_url(pid, wid, "/retry-registration"))
        assert r.status_code in (200, 409, 422)

    def test_registration_result_route_registered(self, client: TestClient, db_session: Session):
        pid = _ensure_project_via_session(db_session)
        wid = _create_work_order_via_session(db_session, pid)

        r = client.get(_wo_url(pid, wid, "/registration-result"))
        assert r.status_code == 200


class TestNormalFlowViaApi:
    """正常 API 流程：save → get detail → complete。"""

    def test_full_flow_via_api(
        self, client: TestClient, db_session: Session, uow_factory: Callable[[], UnitOfWork]
    ):
        """通过 API 完成完整审核流程。"""
        # Setup via uow pattern (same connection as client)
        pid = _ensure_project_via_session(db_session)
        run_id = _create_review_run_via_session(db_session, pid)
        wid = _create_work_order_via_session(
            db_session, pid, run_id=run_id, status="awaiting_human_review"
        )
        req_id = _create_ai_req_via_session(db_session, pid, run_id)

        # Step 1: Save decisions
        body = {
            "submission_id": str(uuid4()),
            "decisions": [
                {
                    "requirement_id": str(req_id),
                    "decision": "confirmed",
                    "registry_action": "create_new",
                }
            ],
        }
        r = client.post(_wo_url(pid, wid, "/review-decisions"), json=body)
        assert r.status_code == 201, r.text
        data = r.json()
        assert data["accepted_count"] == 1
        assert not data["idempotent"]

        # Step 2: Get detail
        r2 = client.get(_wo_url(pid, wid, "/review-detail"))
        assert r2.status_code == 200
        detail = r2.json()
        assert len(detail["ai_candidates"]) == 1
        assert len(detail["saved_decisions"]) == 1

        # Step 3: Complete review
        r3 = client.post(_wo_url(pid, wid, "/complete-review"))
        assert r3.status_code == 200, r3.text
        reg = r3.json()
        assert reg["confirmed_count"] == 1
        assert reg["create_new_count"] == 1
        assert reg["work_order_status"] == "completed"

    def test_idempotent_save(self, client: TestClient, db_session: Session):
        """相同 submission_id + 相同 payload → 幂等。"""
        pid = _ensure_project_via_session(db_session)
        run_id = _create_review_run_via_session(db_session, pid)
        wid = _create_work_order_via_session(
            db_session, pid, run_id=run_id, status="awaiting_human_review"
        )
        req_id = _create_ai_req_via_session(db_session, pid, run_id)

        sub_id = str(uuid4())
        body = {
            "submission_id": sub_id,
            "decisions": [
                {
                    "requirement_id": str(req_id),
                    "decision": "confirmed",
                    "registry_action": "create_new",
                }
            ],
        }
        r1 = client.post(_wo_url(pid, wid, "/review-decisions"), json=body)
        assert r1.status_code == 201
        r2 = client.post(_wo_url(pid, wid, "/review-decisions"), json=body)
        assert r2.status_code == 201
        assert r2.json()["idempotent"] is True

    def test_409_payload_mismatch(self, client: TestClient, db_session: Session):
        """相同 submission_id + 不同 payload → 409。"""
        pid = _ensure_project_via_session(db_session)
        run_id = _create_review_run_via_session(db_session, pid)
        wid = _create_work_order_via_session(
            db_session, pid, run_id=run_id, status="awaiting_human_review"
        )
        req1 = _create_ai_req_via_session(db_session, pid, run_id)
        req2 = _create_ai_req_via_session(db_session, pid, run_id)

        sub_id = str(uuid4())
        r1 = client.post(
            _wo_url(pid, wid, "/review-decisions"),
            json={
                "submission_id": sub_id,
                "decisions": [
                    {
                        "requirement_id": str(req1),
                        "decision": "confirmed",
                        "registry_action": "create_new",
                    }
                ],
            },
        )
        assert r1.status_code == 201

        # Same sub_id, different requirement
        r2 = client.post(
            _wo_url(pid, wid, "/review-decisions"),
            json={
                "submission_id": sub_id,
                "decisions": [
                    {
                        "requirement_id": str(req2),
                        "decision": "rejected",
                        "rejection_reason": "不同payload",
                    }
                ],
            },
        )
        assert r2.status_code == 409

    def test_422_missing_clarification_note(self, client: TestClient, db_session: Session):
        """clarification_required 缺少 note → 422。"""
        pid = _ensure_project_via_session(db_session)
        run_id = _create_review_run_via_session(db_session, pid)
        wid = _create_work_order_via_session(
            db_session, pid, run_id=run_id, status="awaiting_human_review"
        )
        req_id = _create_ai_req_via_session(db_session, pid, run_id)

        r = client.post(
            _wo_url(pid, wid, "/review-decisions"),
            json={
                "submission_id": str(uuid4()),
                "decisions": [
                    {
                        "requirement_id": str(req_id),
                        "decision": "clarification_required",
                        "registry_action": "create_new",
                        # missing clarification_note
                    }
                ],
            },
        )
        assert r.status_code == 422

    def test_422_undecided(self, client: TestClient, db_session: Session):
        """未保存决定直接完成审核 → 422。"""
        pid = _ensure_project_via_session(db_session)
        run_id = _create_review_run_via_session(db_session, pid)
        wid = _create_work_order_via_session(
            db_session, pid, run_id=run_id, status="awaiting_human_review"
        )
        _create_ai_req_via_session(db_session, pid, run_id)

        r = client.post(_wo_url(pid, wid, "/complete-review"))
        assert r.status_code == 422, r.text


class TestEditedContentRoundTrip:
    """edited_content JSON 序列化 round-trip。"""

    def test_confirmed_after_edit_serialization(self, client: TestClient, db_session: Session):
        pid = _ensure_project_via_session(db_session)
        run_id = _create_review_run_via_session(db_session, pid)
        wid = _create_work_order_via_session(
            db_session, pid, run_id=run_id, status="awaiting_human_review"
        )
        req_id = _create_ai_req_via_session(db_session, pid, run_id)

        edited = {
            "title": "修改后的标题",
            "description": "修改后的详细描述",
            "requirement_type": "business_rule",
            "risk_level": "high",
            "confidence": 0.95,
            "business_rules": ["BR-1", "BR-2"],
            "acceptance_criteria": ["AC-1", "AC-2"],
            "user_role": "系统管理员",
            "scenario": "用户执行批量操作",
            "expected_behavior": "系统在30秒内完成处理",
        }
        r = client.post(
            _wo_url(pid, wid, "/review-decisions"),
            json={
                "submission_id": str(uuid4()),
                "decisions": [
                    {
                        "requirement_id": str(req_id),
                        "decision": "confirmed_after_edit",
                        "registry_action": "create_new",
                        "edited_content": edited,
                    }
                ],
            },
        )
        assert r.status_code == 201, r.text

        # Verify round-trip via detail
        r2 = client.get(_wo_url(pid, wid, "/review-detail"))
        assert r2.status_code == 200
        saved = r2.json()["saved_decisions"][0]
        assert saved["decision"] == "confirmed_after_edit"
        ec = saved.get("edited_content")
        assert ec is not None, f"edited_content is None! Full saved: {saved}"
        ec = saved["edited_content"]
        assert ec["title"] == edited["title"]
        assert ec["description"] == edited["description"]
        assert ec["requirement_type"] == edited["requirement_type"]
        assert ec["business_rules"] == edited["business_rules"]
        assert ec["risk_level"] == edited["risk_level"]
        assert ec["confidence"] == edited["confidence"]

    def test_rejected_no_registry_action(self, client: TestClient, db_session: Session):
        """rejected 不需要 registry_action，必须提供 rejection_reason。"""
        pid = _ensure_project_via_session(db_session)
        run_id = _create_review_run_via_session(db_session, pid)
        wid = _create_work_order_via_session(
            db_session, pid, run_id=run_id, status="awaiting_human_review"
        )
        req_id = _create_ai_req_via_session(db_session, pid, run_id)

        r = client.post(
            _wo_url(pid, wid, "/review-decisions"),
            json={
                "submission_id": str(uuid4()),
                "decisions": [
                    {
                        "requirement_id": str(req_id),
                        "decision": "rejected",
                        "rejection_reason": "需求描述不充分",
                    }
                ],
            },
        )
        assert r.status_code == 201, r.text


# ── Setup helpers (use db_session directly — share connection with client) ──


def _ensure_project_via_session(s: Session, name: str = "_test_api_10a3") -> UUID:
    existing = s.query(ProjectRecord).filter(ProjectRecord.name == name).first()
    if existing:
        return existing.id
    pid = uuid4()
    s.add(ProjectRecord(id=pid, name=name, description="test", status="active"))
    s.flush()
    return pid


def _create_work_order_via_session(
    s: Session,
    pid: UUID,
    run_id: UUID | None = None,
    phase: str = "human_review",
    status: str = "awaiting_human_review",
) -> UUID:
    wid = uuid4()
    s.add(
        WorkOrderRecord(
            id=wid,
            project_id=pid,
            family_id=uuid4(),
            workflow_version=1,
            name="_test_wo_api",
            phase=phase,
            status=status,
            original_requirement="API 测试需求",
            current_review_run_id=run_id,
        )
    )
    s.flush()
    return wid


def _create_review_run_via_session(s: Session, pid: UUID) -> UUID:
    rid = uuid4()
    s.add(
        ReviewRunRecord(
            id=rid,
            project_id=pid,
            status="completed",
            completed_at=datetime.now(UTC),
        )
    )
    s.flush()
    return rid


def _create_ai_req_via_session(s: Session, pid: UUID, run_id: UUID) -> UUID:
    req_id = uuid4()
    ver_id = uuid4()
    s.add(
        RequirementRecord(
            id=req_id,
            project_id=pid,
            created_by_review_run_id=run_id,
            origin_key=f"API_{uuid4().hex[:8]}",
            status="draft",
            current_version=1,
        )
    )
    s.flush()
    s.add(
        RequirementVersionRecord(
            id=ver_id,
            project_id=pid,
            requirement_id=req_id,
            review_run_id=run_id,
            version_number=1,
            title="AI 候选",
            description="AI 生成",
            requirement_type="functional",
            risk_level="medium",
        )
    )
    s.flush()
    return req_id


def _create_registered_req_via_session(s: Session, pid: UUID, run_id: UUID) -> UUID:
    """Create a requirement with REG_* origin_key (simulating registration output)."""
    req_id = uuid4()
    ver_id = uuid4()
    s.add(
        RequirementRecord(
            id=req_id,
            project_id=pid,
            created_by_review_run_id=run_id,
            origin_key=f"REG_{uuid4().hex[:12]}",
            status="confirmed",
            current_version=1,
        )
    )
    s.flush()
    s.add(
        RequirementVersionRecord(
            id=ver_id,
            requirement_id=req_id,
            project_id=pid,
            version_number=1,
            title="正式需求",
            description="登记产生",
            requirement_type="functional",
            risk_level="medium",
        )
    )
    s.flush()
    return req_id


class TestReviewCandidatesExcludeRegistered:
    """评审候选查询不得包含已登记的正式需求（REG_* origin_key）。"""

    def test_review_detail_excludes_registered(self, client: TestClient, db_session: Session):
        pid = _ensure_project_via_session(db_session, name="_t_review_excl")
        run_id = _create_review_run_via_session(db_session, pid)
        wid = _create_work_order_via_session(
            db_session, pid, run_id=run_id, status="human_review_in_progress"
        )

        # 3 AI candidates
        for _ in range(3):
            _create_ai_req_via_session(db_session, pid, run_id)
        # 3 registered requirements
        for _ in range(3):
            _create_registered_req_via_session(db_session, pid, run_id)

        r = client.get(_wo_url(pid, wid, "/review-detail"))
        assert r.status_code == 200, r.text
        data = r.json()
        candidates = data.get("ai_candidates", [])
        assert len(candidates) == 3, f"Expected 3 candidates, got {len(candidates)}"
