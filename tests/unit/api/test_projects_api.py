"""Project API 测试。"""

from __future__ import annotations


def test_create_project(client) -> None:  # type: ignore[no-untyped-def]
    resp = client.post("/projects", json={"name": "demo"})
    assert resp.status_code == 201
    data = resp.json()
    assert data["name"] == "demo"
    assert data["status"] == "active"
    assert data["id"]


def test_create_project_empty_name(client) -> None:  # type: ignore[no-untyped-def]
    resp = client.post("/projects", json={"name": "   "})
    assert resp.status_code == 422


def test_create_project_planning_status(client) -> None:  # type: ignore[no-untyped-def]
    """提供 status=planning → 持久化为 planning。"""
    resp = client.post("/projects", json={"name": "p", "status": "planning"})
    assert resp.status_code == 201
    assert resp.json()["status"] == "planning"


def test_create_project_completed_status(client) -> None:  # type: ignore[no-untyped-def]
    """提供 status=completed → 持久化为 completed。"""
    resp = client.post("/projects", json={"name": "c", "status": "completed"})
    assert resp.status_code == 201
    assert resp.json()["status"] == "completed"


def test_create_project_no_status_defaults_active(client) -> None:  # type: ignore[no-untyped-def]
    """未提供 status → 默认 active，向后兼容。"""
    resp = client.post("/projects", json={"name": "d"})
    assert resp.status_code == 201
    assert resp.json()["status"] == "active"


def test_create_project_rejects_archived(client) -> None:  # type: ignore[no-untyped-def]
    """创建时提供 archived → 422 校验错误。"""
    resp = client.post("/projects", json={"name": "a", "status": "archived"})
    assert resp.status_code == 422


def test_get_project_not_found(client) -> None:  # type: ignore[no-untyped-def]
    resp = client.get("/projects/00000000-0000-0000-0000-000000000000")
    assert resp.status_code == 404


def test_list_projects(client) -> None:  # type: ignore[no-untyped-def]
    client.post("/projects", json={"name": "a"})
    client.post("/projects", json={"name": "b"})
    resp = client.get("/projects")
    assert resp.status_code == 200
    names = {p["name"] for p in resp.json()}
    assert {"a", "b"} <= names


def test_update_project(client) -> None:  # type: ignore[no-untyped-def]
    create = client.post("/projects", json={"name": "demo"}).json()
    resp = client.patch(f"/projects/{create['id']}", json={"name": "updated"})
    assert resp.status_code == 200
    assert resp.json()["name"] == "updated"


def test_delete_project(client) -> None:  # type: ignore[no-untyped-def]
    create = client.post("/projects", json={"name": "demo"}).json()
    resp = client.delete(f"/projects/{create['id']}")
    assert resp.status_code == 204
    assert client.get(f"/projects/{create['id']}").status_code == 404
