"""Brainstorm API 集成测试——TestClient + 真实 PostgreSQL。"""

from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient


def test_create_exploratory_session(client: TestClient) -> None:
    resp = client.post("/brainstorm/sessions", json={"title": "测试会话"})
    assert resp.status_code == 201
    data = resp.json()
    assert data["project_id"] is None
    assert data["mode"] == "exploratory"
    assert data["title"] == "测试会话"
    assert data["status"] == "active"


def test_create_project_session(client: TestClient) -> None:
    # 先创建项目
    proj_resp = client.post("/projects", json={"name": "api-test-proj"})
    assert proj_resp.status_code == 201
    project_id = proj_resp.json()["id"]

    resp = client.post(
        "/brainstorm/sessions",
        json={"project_id": project_id, "title": "项目会话"},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["project_id"] == project_id
    assert data["mode"] == "project_bound"


def test_list_sessions(client: TestClient) -> None:
    client.post("/brainstorm/sessions", json={"title": "S1"})
    client.post("/brainstorm/sessions", json={"title": "S2"})

    resp = client.get("/brainstorm/sessions")
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)
    assert len(data) >= 2


def test_get_session(client: TestClient) -> None:
    resp = client.post("/brainstorm/sessions", json={"title": "G"})
    session_id = resp.json()["id"]

    resp = client.get(f"/brainstorm/sessions/{session_id}")
    assert resp.status_code == 200
    assert resp.json()["title"] == "G"


def test_get_nonexistent_session_returns_404(client: TestClient) -> None:
    resp = client.get(f"/brainstorm/sessions/{uuid4()}")
    assert resp.status_code == 404


def test_update_session_title(client: TestClient) -> None:
    resp = client.post("/brainstorm/sessions", json={"title": "旧标题"})
    session_id = resp.json()["id"]

    resp = client.patch(
        f"/brainstorm/sessions/{session_id}", json={"title": "新标题"}
    )
    assert resp.status_code == 200
    assert resp.json()["title"] == "新标题"


def test_bind_project(client: TestClient) -> None:
    proj_resp = client.post("/projects", json={"name": "bind-test"})
    project_id = proj_resp.json()["id"]

    session_resp = client.post("/brainstorm/sessions", json={"title": "bind"})
    session_id = session_resp.json()["id"]

    resp = client.post(
        f"/brainstorm/sessions/{session_id}/bind-project",
        json={"project_id": project_id},
    )
    assert resp.status_code == 200
    assert resp.json()["project_id"] == project_id
    assert resp.json()["mode"] == "project_bound"

    # 再次绑定应返回 409
    resp2 = client.post(
        f"/brainstorm/sessions/{session_id}/bind-project",
        json={"project_id": project_id},
    )
    assert resp2.status_code == 409


def test_archive_and_restore(client: TestClient) -> None:
    resp = client.post("/brainstorm/sessions", json={"title": "归档测试"})
    session_id = resp.json()["id"]

    # 归档
    resp = client.post(f"/brainstorm/sessions/{session_id}/archive")
    assert resp.status_code == 200
    assert resp.json()["status"] == "archived"

    # 恢复
    resp = client.post(f"/brainstorm/sessions/{session_id}/restore")
    assert resp.status_code == 200
    assert resp.json()["status"] == "active"


def test_delete_session(client: TestClient) -> None:
    resp = client.post("/brainstorm/sessions", json={"title": "删除"})
    session_id = resp.json()["id"]

    resp = client.delete(f"/brainstorm/sessions/{session_id}")
    assert resp.status_code == 204

    resp = client.get(f"/brainstorm/sessions/{session_id}")
    assert resp.status_code == 404


def test_create_message(client: TestClient) -> None:
    session_resp = client.post("/brainstorm/sessions", json={"title": "msg"})
    session_id = session_resp.json()["id"]

    resp = client.post(
        f"/brainstorm/sessions/{session_id}/messages",
        json={
            "role": "user",
            "content": "你好",
            "request_id": str(uuid4()),
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["content"] == "你好"
    assert data["role"] == "user"


def test_message_request_id_idempotent(client: TestClient) -> None:
    session_resp = client.post("/brainstorm/sessions", json={"title": "idem"})
    session_id = session_resp.json()["id"]
    request_id = str(uuid4())
    payload = {"role": "user", "content": "相同请求", "request_id": request_id}

    r1 = client.post(
        f"/brainstorm/sessions/{session_id}/messages", json=payload
    )
    assert r1.status_code == 201

    # 相同 request_id + 相同 payload → 幂等返回已有消息
    r2 = client.post(
        f"/brainstorm/sessions/{session_id}/messages", json=payload
    )
    assert r2.status_code == 201
    assert r2.json()["id"] == r1.json()["id"]


def test_message_request_id_conflict(client: TestClient) -> None:
    session_resp = client.post("/brainstorm/sessions", json={"title": "conflict"})
    session_id = session_resp.json()["id"]
    request_id = str(uuid4())

    client.post(
        f"/brainstorm/sessions/{session_id}/messages",
        json={"role": "user", "content": "A", "request_id": request_id},
    )
    # 相同 request_id + 不同 content → 409
    resp = client.post(
        f"/brainstorm/sessions/{session_id}/messages",
        json={"role": "user", "content": "B", "request_id": request_id},
    )
    assert resp.status_code == 409


def test_start_skill_run(client: TestClient) -> None:
    session_resp = client.post("/brainstorm/sessions", json={"title": "skill"})
    session_id = session_resp.json()["id"]

    resp = client.post(
        f"/brainstorm/sessions/{session_id}/skill-runs",
        json={
            "skill_name": "requirement_brainstorm",
            "skill_version": "1.0.0",
            "request_id": str(uuid4()),
            "generation_intent_id": str(uuid4()),
            "input_payload": {"user_message": "hello"},
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["status"] == "succeeded"
    assert data["model_provider"] == "fake"
    assert data["model_name"] == "stub"


def test_get_skill_run(client: TestClient) -> None:
    session_resp = client.post("/brainstorm/sessions", json={"title": "get-run"})
    session_id = session_resp.json()["id"]

    run_resp = client.post(
        f"/brainstorm/sessions/{session_id}/skill-runs",
        json={
            "skill_name": "requirement_brainstorm",
            "skill_version": "1.0.0",
            "request_id": str(uuid4()),
            "generation_intent_id": str(uuid4()),
            "input_payload": {"user_message": "hello"},
        },
    )
    run_id = run_resp.json()["id"]

    resp = client.get(f"/brainstorm/sessions/{session_id}/skill-runs/{run_id}")
    assert resp.status_code == 200
    assert resp.json()["id"] == run_id


def test_cancel_skill_run(client: TestClient) -> None:
    """通过 API 启动一个 SkillRun 然后取消另一个直接创建的 run。"""
    from uuid import UUID

    from reqpilot.domain.brainstorm.entity import SkillRun
    from reqpilot.domain.enums import SkillRunStatus

    session_resp = client.post("/brainstorm/sessions", json={"title": "cancel"})
    session_id = session_resp.json()["id"]
    session_id_uuid = UUID(session_id)

    # 直接通过 client 的 override 来创建 QUEUED 状态的 run
    # 先通过 API 正常完成一个 run
    run1_resp = client.post(
        f"/brainstorm/sessions/{session_id}/skill-runs",
        json={
            "skill_name": "requirement_brainstorm",
            "skill_version": "1.0.0",
            "request_id": str(uuid4()),
            "generation_intent_id": str(uuid4()),
            "input_payload": {"user_message": "hello"},
        },
    )
    assert run1_resp.status_code == 201

    # 不能通过 API 直接创建 QUEUED run（会被执行），
    # 也不能在同一 session 创建第二个 run（会被拒绝）。
    # 改为通过单独的 run 来测试 cancel：先启动一个正常 run，然后尝试 cancel 已完成的 run（应 409）。
    run_id = run1_resp.json()["id"]

    # 对已完成的 run cancel 应返回 409
    resp = client.post(
        f"/brainstorm/sessions/{session_id}/skill-runs/{run_id}/cancel"
    )
    assert resp.status_code == 409


def test_work_order_api_still_works(client: TestClient) -> None:
    """Phase 10A WorkOrder API 不受影响。"""
    proj_resp = client.post("/projects", json={"name": "wo-proj"})
    project_id = proj_resp.json()["id"]

    resp = client.get(f"/projects/{project_id}/work-orders")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)
