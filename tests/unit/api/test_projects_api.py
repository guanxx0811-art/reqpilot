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
