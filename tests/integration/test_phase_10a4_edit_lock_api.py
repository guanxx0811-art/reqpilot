"""Phase 10A-4 edit-lock API TestClient 测试。"""

from __future__ import annotations

from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from reqpilot.infrastructure.database.models.project import ProjectRecord
from reqpilot.infrastructure.database.models.work_order import WorkOrderRecord


def _wo_url(pid: UUID, wid: UUID, suffix: str = "") -> str:
    return f"/projects/{pid}/work-orders/{wid}{suffix}"


def _ensure_project(s: Session) -> UUID:
    return _ensure_project_other(s, "_t_editlock_api")


def _ensure_project_other(s: Session, name: str) -> UUID:
    e = s.query(ProjectRecord).filter(ProjectRecord.name == name).first()
    if e:
        return e.id
    p = uuid4()
    s.add(ProjectRecord(id=p, name=name, description="t", status="active"))
    s.flush()
    return p


def _ensure_draft_wo(s: Session, pid: UUID) -> UUID:
    wid = uuid4()
    s.add(
        WorkOrderRecord(
            id=wid,
            project_id=pid,
            family_id=uuid4(),
            workflow_version=1,
            name="T",
            phase="document_preparation",
            status="draft",
            original_requirement="R",
        )
    )
    s.flush()
    return wid


# ════════════════════════════════════════════════
# client_session_id validation
# ════════════════════════════════════════════════


class TestSessionIdValidation:
    def test_acquire_missing_session_id_422(self, client: TestClient, db_session: Session):
        pid = _ensure_project(db_session)
        wid = _ensure_draft_wo(db_session, pid)
        r = client.post(_wo_url(pid, wid, "/edit-lock"))
        assert r.status_code == 422, r.text

    def test_acquire_empty_session_id_422(self, client: TestClient, db_session: Session):
        pid = _ensure_project(db_session)
        wid = _ensure_draft_wo(db_session, pid)
        r = client.post(_wo_url(pid, wid, "/edit-lock?client_session_id="))
        assert r.status_code == 422, r.text

    def test_acquire_whitespace_session_id_422(self, client: TestClient, db_session: Session):
        pid = _ensure_project(db_session)
        wid = _ensure_draft_wo(db_session, pid)
        r = client.post(_wo_url(pid, wid, "/edit-lock?client_session_id=+++"))
        assert r.status_code == 422, r.text

    def test_heartbeat_empty_session_id_422(self, client: TestClient, db_session: Session):
        pid = _ensure_project(db_session)
        wid = _ensure_draft_wo(db_session, pid)
        fake_token = "00000000-0000-0000-0000-000000000000"
        url = _wo_url(pid, wid, f"/edit-lock/heartbeat?client_session_id=&lock_token={fake_token}")
        r = client.post(url)
        assert r.status_code == 422, r.text

    def test_release_empty_session_id_422(self, client: TestClient, db_session: Session):
        pid = _ensure_project(db_session)
        wid = _ensure_draft_wo(db_session, pid)
        fake_token = "00000000-0000-0000-0000-000000000000"
        url = _wo_url(pid, wid, f"/edit-lock?client_session_id=&lock_token={fake_token}")
        r = client.delete(url)
        assert r.status_code == 422, r.text

    def test_acquire_valid_session_id_200(self, client: TestClient, db_session: Session):
        pid = _ensure_project(db_session)
        wid = _ensure_draft_wo(db_session, pid)
        r = client.post(_wo_url(pid, wid, "/edit-lock?client_session_id=sess-a"))
        assert r.status_code == 200, r.text


# ════════════════════════════════════════════════
# POST /edit-lock
# ════════════════════════════════════════════════


class TestAcquireEditLock:
    def test_success(self, client: TestClient, db_session: Session):
        pid = _ensure_project(db_session)
        wid = _ensure_draft_wo(db_session, pid)
        r = client.post(_wo_url(pid, wid, "/edit-lock?client_session_id=sess-a"))
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["work_order_id"] == str(wid)
        assert d["client_session_id"] == "sess-a"
        assert d["lock_token"] is not None
        assert d["acquired_at"] is not None
        assert d["is_owner"] is True
        assert d["is_expired"] is False

    def test_same_session_reentry(self, client: TestClient, db_session: Session):
        pid = _ensure_project(db_session)
        wid = _ensure_draft_wo(db_session, pid)
        r1 = client.post(_wo_url(pid, wid, "/edit-lock?client_session_id=sess-a"))
        assert r1.status_code == 200
        t1 = r1.json()["lock_token"]
        r2 = client.post(_wo_url(pid, wid, "/edit-lock?client_session_id=sess-a"))
        assert r2.status_code == 200
        assert r2.json()["lock_token"] == t1

    def test_other_session_409(self, client: TestClient, db_session: Session):
        pid = _ensure_project(db_session)
        wid = _ensure_draft_wo(db_session, pid)
        client.post(_wo_url(pid, wid, "/edit-lock?client_session_id=sess-a"))
        r = client.post(_wo_url(pid, wid, "/edit-lock?client_session_id=sess-b"))
        assert r.status_code == 409

    def test_completed_409(self, client: TestClient, db_session: Session):
        pid = _ensure_project(db_session)
        wid = _ensure_draft_wo(db_session, pid)
        rec = db_session.query(WorkOrderRecord).filter(WorkOrderRecord.id == wid).first()
        rec.status = "completed"
        db_session.flush()
        r = client.post(_wo_url(pid, wid, "/edit-lock?client_session_id=sess-a"))
        assert r.status_code == 409

    def test_cancelled_409(self, client: TestClient, db_session: Session):
        pid = _ensure_project(db_session)
        wid = _ensure_draft_wo(db_session, pid)
        rec = db_session.query(WorkOrderRecord).filter(WorkOrderRecord.id == wid).first()
        rec.status = "cancelled"
        db_session.flush()
        r = client.post(_wo_url(pid, wid, "/edit-lock?client_session_id=sess-a"))
        assert r.status_code == 409

    def test_cross_project_404(self, client: TestClient, db_session: Session):
        pid = _ensure_project(db_session)
        wid = _ensure_draft_wo(db_session, pid)
        other_pid = _ensure_project_other(db_session, "_t_editlock_other")
        r = client.post(_wo_url(other_pid, wid, "/edit-lock?client_session_id=sess-a"))
        assert r.status_code == 404


# ════════════════════════════════════════════════
# GET /edit-lock
# ════════════════════════════════════════════════


class TestGetEditLock:
    def test_owner_query(self, client: TestClient, db_session: Session):
        pid = _ensure_project(db_session)
        wid = _ensure_draft_wo(db_session, pid)
        client.post(_wo_url(pid, wid, "/edit-lock?client_session_id=sess-a"))
        r = client.get(_wo_url(pid, wid, "/edit-lock?client_session_id=sess-a"))
        assert r.status_code == 200
        d = r.json()
        assert d["is_owner"] is True
        assert d["lock_token"] is not None

    def test_non_owner_no_token_leak(self, client: TestClient, db_session: Session):
        pid = _ensure_project(db_session)
        wid = _ensure_draft_wo(db_session, pid)
        client.post(_wo_url(pid, wid, "/edit-lock?client_session_id=sess-a"))
        r = client.get(_wo_url(pid, wid, "/edit-lock?client_session_id=sess-b"))
        assert r.status_code == 200
        d = r.json()
        assert d["lock_token"] is None
        assert d["is_owner"] is False

    def test_no_active_lock(self, client: TestClient, db_session: Session):
        pid = _ensure_project(db_session)
        wid = _ensure_draft_wo(db_session, pid)
        r = client.get(_wo_url(pid, wid, "/edit-lock?client_session_id=sess-a"))
        assert r.status_code == 200
        d = r.json()
        assert d["lock_token"] is None
        assert d["is_owner"] is False

    def test_cross_project_404(self, client: TestClient, db_session: Session):
        pid = _ensure_project(db_session)
        wid = _ensure_draft_wo(db_session, pid)
        other_pid = _ensure_project_other(db_session, "_t_editlock_other")
        r = client.get(_wo_url(other_pid, wid, "/edit-lock?client_session_id=sess-a"))
        assert r.status_code == 404


# ════════════════════════════════════════════════
# POST /edit-lock/heartbeat
# ════════════════════════════════════════════════


class TestHeartbeatEditLock:
    def test_success(self, client: TestClient, db_session: Session):
        pid = _ensure_project(db_session)
        wid = _ensure_draft_wo(db_session, pid)
        r1 = client.post(_wo_url(pid, wid, "/edit-lock?client_session_id=sess-a"))
        token = r1.json()["lock_token"]
        r = client.post(
            _wo_url(pid, wid, f"/edit-lock/heartbeat?client_session_id=sess-a&lock_token={token}")
        )
        assert r.status_code == 200
        assert r.json()["is_owner"] is True

    def test_wrong_token_409(self, client: TestClient, db_session: Session):
        pid = _ensure_project(db_session)
        wid = _ensure_draft_wo(db_session, pid)
        client.post(_wo_url(pid, wid, "/edit-lock?client_session_id=sess-a"))
        url = _wo_url(pid, wid, "/edit-lock/heartbeat")
        r = client.post(f"{url}?client_session_id=sess-a&lock_token={uuid4()}")
        assert r.status_code == 409

    def test_cross_project_404(self, client: TestClient, db_session: Session):
        pid = _ensure_project(db_session)
        wid = _ensure_draft_wo(db_session, pid)
        other_pid = _ensure_project_other(db_session, "_t_editlock_other")
        url = _wo_url(other_pid, wid, "/edit-lock/heartbeat")
        r = client.post(f"{url}?client_session_id=sess-a&lock_token={uuid4()}")
        assert r.status_code == 404


# ════════════════════════════════════════════════
# DELETE /edit-lock (idempotent 200)
# ════════════════════════════════════════════════


class TestReleaseEditLock:
    def test_first_delete_200(self, client: TestClient, db_session: Session):
        pid = _ensure_project(db_session)
        wid = _ensure_draft_wo(db_session, pid)
        r1 = client.post(_wo_url(pid, wid, "/edit-lock?client_session_id=sess-a"))
        token = r1.json()["lock_token"]
        url = _wo_url(pid, wid, "/edit-lock")
        r = client.delete(f"{url}?client_session_id=sess-a&lock_token={token}")
        assert r.status_code == 200, r.text

    def test_second_delete_200_idempotent(self, client: TestClient, db_session: Session):
        pid = _ensure_project(db_session)
        wid = _ensure_draft_wo(db_session, pid)
        r1 = client.post(_wo_url(pid, wid, "/edit-lock?client_session_id=sess-a"))
        token = r1.json()["lock_token"]
        url = _wo_url(pid, wid, "/edit-lock")
        client.delete(f"{url}?client_session_id=sess-a&lock_token={token}")
        r2 = client.delete(f"{url}?client_session_id=sess-a&lock_token={token}")
        assert r2.status_code == 200, r2.text

    def test_second_delete_no_lock_token(self, client: TestClient, db_session: Session):
        pid = _ensure_project(db_session)
        wid = _ensure_draft_wo(db_session, pid)
        r1 = client.post(_wo_url(pid, wid, "/edit-lock?client_session_id=sess-a"))
        token = r1.json()["lock_token"]
        url = _wo_url(pid, wid, "/edit-lock")
        client.delete(f"{url}?client_session_id=sess-a&lock_token={token}")
        r2 = client.delete(f"{url}?client_session_id=sess-a&lock_token={token}")
        d = r2.json()
        assert d.get("lock_token") is None, f"Expected null lock_token, got {d}"

    def test_delete_then_get_no_active_lock(self, client: TestClient, db_session: Session):
        pid = _ensure_project(db_session)
        wid = _ensure_draft_wo(db_session, pid)
        r1 = client.post(_wo_url(pid, wid, "/edit-lock?client_session_id=sess-a"))
        token = r1.json()["lock_token"]
        url = _wo_url(pid, wid, "/edit-lock")
        client.delete(f"{url}?client_session_id=sess-a&lock_token={token}")
        r = client.get(_wo_url(pid, wid, "/edit-lock?client_session_id=sess-a"))
        assert r.json()["lock_token"] is None

    def test_wrong_token_409(self, client: TestClient, db_session: Session):
        pid = _ensure_project(db_session)
        wid = _ensure_draft_wo(db_session, pid)
        client.post(_wo_url(pid, wid, "/edit-lock?client_session_id=sess-a"))
        url = _wo_url(pid, wid, "/edit-lock")
        r = client.delete(f"{url}?client_session_id=sess-a&lock_token={uuid4()}")
        assert r.status_code == 409

    def test_cross_project_404(self, client: TestClient, db_session: Session):
        pid = _ensure_project(db_session)
        wid = _ensure_draft_wo(db_session, pid)
        other_pid = _ensure_project_other(db_session, "_t_editlock_other")
        url = _wo_url(other_pid, wid, "/edit-lock")
        r = client.delete(f"{url}?client_session_id=sess-a&lock_token={uuid4()}")
        assert r.status_code == 404


# ════════════════════════════════════════════════
# OpenAPI
# ════════════════════════════════════════════════


class TestOpenAPIContract:
    def test_edit_lock_endpoints_registered(self, client: TestClient):
        r = client.get("/openapi.json")
        assert r.status_code == 200
        paths = r.json().get("paths", {})
        count = 0
        for path_key, methods in paths.items():
            if "edit-lock" in path_key:
                count += len([m for m in methods if m in ("get", "post", "put", "patch", "delete")])
        assert count >= 4, f"Expected >= 4 edit-lock endpoints, found {count}"
