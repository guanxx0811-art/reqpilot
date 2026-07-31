"""Brainstorm Conclusion API 集成测试——TestClient + 真实 PostgreSQL + FakeModelGateway。"""

from __future__ import annotations

from uuid import uuid4


def test_brainstorm_turn_endpoint(client: object) -> None:
    """POST /brainstorm/sessions/{id}/brainstorm-turn → 201。"""
    # Create session first
    resp = client.post(
        "/brainstorm/sessions",
        json={"title": "api-test"},
    )
    assert resp.status_code == 201
    session_id = resp.json()["id"]

    # Execute turn
    resp2 = client.post(
        f"/brainstorm/sessions/{session_id}/brainstorm-turn",
        json={
            "content": "请分析项目需求",
            "request_id": str(uuid4()),
            "generation_intent_id": str(uuid4()),
        },
    )
    assert resp2.status_code == 201, resp2.text
    data = resp2.json()
    assert data["user_message"] is not None
    assert data["assistant_message"] is not None
    assert data["structured_update_status"] == "applied"
    assert len(data["conclusion_updates"]) == 2


def test_brainstorm_turn_idempotent(client: object) -> None:
    """Same request_id → 幂等返回。"""
    resp = client.post("/brainstorm/sessions", json={"title": "idempotent-test"})
    assert resp.status_code == 201
    session_id = resp.json()["id"]

    rid = str(uuid4())
    payload = {
        "content": "test",
        "request_id": rid,
        "generation_intent_id": str(uuid4()),
    }
    r1 = client.post(f"/brainstorm/sessions/{session_id}/brainstorm-turn", json=payload)
    r2 = client.post(f"/brainstorm/sessions/{session_id}/brainstorm-turn", json=payload)
    assert r1.status_code == 201
    assert r2.status_code == 201


def test_archived_session_rejected(client: object) -> None:
    """归档会话 → 409。"""
    resp = client.post("/brainstorm/sessions", json={"title": "archive-me"})
    session_id = resp.json()["id"]
    client.post(f"/brainstorm/sessions/{session_id}/archive")

    r = client.post(
        f"/brainstorm/sessions/{session_id}/brainstorm-turn",
        json={
            "content": "test",
            "request_id": str(uuid4()),
            "generation_intent_id": str(uuid4()),
        },
    )
    assert r.status_code == 409


def test_conclusions_list(client: object) -> None:
    """GET /brainstorm/sessions/{id}/conclusions → 200。"""
    resp = client.post("/brainstorm/sessions", json={"title": "conclusion-test"})
    session_id = resp.json()["id"]

    # First run a turn to create some conclusions
    client.post(
        f"/brainstorm/sessions/{session_id}/brainstorm-turn",
        json={
            "content": "test",
            "request_id": str(uuid4()),
            "generation_intent_id": str(uuid4()),
        },
    )

    r = client.get(f"/brainstorm/sessions/{session_id}/conclusions")
    assert r.status_code == 200
    items = r.json()
    assert len(items) == 2


def test_conclusion_confirm(client: object) -> None:
    """POST /brainstorm/sessions/{id}/conclusions/{item_id}/confirm → 200。"""
    resp = client.post("/brainstorm/sessions", json={"title": "confirm-test"})
    session_id = resp.json()["id"]
    client.post(
        f"/brainstorm/sessions/{session_id}/brainstorm-turn",
        json={
            "content": "test",
            "request_id": str(uuid4()),
            "generation_intent_id": str(uuid4()),
        },
    )
    items = client.get(f"/brainstorm/sessions/{session_id}/conclusions").json()
    item = items[0]
    item_id = item["id"]
    row_ver = item["row_version"]

    r = client.post(
        f"/brainstorm/sessions/{session_id}/conclusions/{item_id}/confirm",
        json={"expected_row_version": row_ver},
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "confirmed"


def test_conclusion_edit(client: object) -> None:
    """PATCH /brainstorm/sessions/{id}/conclusions/{item_id} → 200。"""
    resp = client.post("/brainstorm/sessions", json={"title": "edit-test"})
    session_id = resp.json()["id"]
    client.post(
        f"/brainstorm/sessions/{session_id}/brainstorm-turn",
        json={
            "content": "test",
            "request_id": str(uuid4()),
            "generation_intent_id": str(uuid4()),
        },
    )
    items = client.get(f"/brainstorm/sessions/{session_id}/conclusions").json()
    item = items[0]
    item_id = item["id"]
    row_ver = item["row_version"]

    r = client.patch(
        f"/brainstorm/sessions/{session_id}/conclusions/{item_id}",
        json={"content": "edited content", "expected_row_version": row_ver},
    )
    assert r.status_code == 200, r.text
    assert r.json()["content"] == "edited content"


def test_conclusion_discard(client: object) -> None:
    """DELETE /brainstorm/sessions/{id}/conclusions/{item_id} → 200。"""
    resp = client.post("/brainstorm/sessions", json={"title": "discard-test"})
    session_id = resp.json()["id"]
    client.post(
        f"/brainstorm/sessions/{session_id}/brainstorm-turn",
        json={
            "content": "test",
            "request_id": str(uuid4()),
            "generation_intent_id": str(uuid4()),
        },
    )
    items = client.get(f"/brainstorm/sessions/{session_id}/conclusions").json()
    item = items[0]
    item_id = item["id"]
    row_ver = item["row_version"]

    r = client.request(
        "DELETE",
        f"/brainstorm/sessions/{session_id}/conclusions/{item_id}",
        json={"expected_row_version": row_ver},
    )
    assert r.status_code == 200
    assert r.json()["discarded_at"] is not None


def test_context_selection_workflow(client: object) -> None:
    """上下文选择 CRUD + 临时会话阻断。"""
    # Create project session
    from reqpilot.domain.projects.entity import Project

    # Create a project first via API
    proj_resp = client.post(
        "/projects",
        json={"name": "ctx-test-proj", "description": "test"},
    )
    assert proj_resp.status_code == 201
    project_id = proj_resp.json()["id"]

    resp = client.post(
        "/brainstorm/sessions",
        json={"project_id": project_id, "title": "ctx-test"},
    )
    assert resp.status_code == 201
    session_id = resp.json()["id"]

    # List empty
    r = client.get(f"/brainstorm/sessions/{session_id}/context-selections")
    assert r.status_code == 200

    # Add context (will fail without real document)
    r = client.post(
        f"/brainstorm/sessions/{session_id}/context-selections",
        json={
            "resource_type": "project_document",
            "resource_id": str(uuid4()),
        },
    )
    # 404 — document doesn't exist, which is expected
    assert r.status_code == 404


def test_context_selection_temporary_blocked(client: object) -> None:
    """临时会话添加上下文 → 403。"""
    resp = client.post("/brainstorm/sessions", json={"title": "exploratory"})
    session_id = resp.json()["id"]

    r = client.post(
        f"/brainstorm/sessions/{session_id}/context-selections",
        json={
            "resource_type": "project_document",
            "resource_id": str(uuid4()),
        },
    )
    assert r.status_code == 403


def test_10b1a_endpoints_still_work(client: object) -> None:
    """Phase 10B1-A 端点保持正常。"""
    # Create session
    r1 = client.post("/brainstorm/sessions", json={"title": "smoke"})
    assert r1.status_code == 201

    # List sessions
    r2 = client.get("/brainstorm/sessions")
    assert r2.status_code == 200

    # Start skill run
    sid = r1.json()["id"]
    r3 = client.post(
        f"/brainstorm/sessions/{sid}/skill-runs",
        json={
            "skill_name": "requirement_brainstorm",
            "skill_version": "1.0.0",
            "request_id": str(uuid4()),
            "generation_intent_id": str(uuid4()),
            "input_payload": {"user_message": "test"},
        },
    )
    assert r3.status_code == 201
