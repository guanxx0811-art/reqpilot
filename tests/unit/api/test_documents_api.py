"""Document API 测试。"""

from __future__ import annotations


def _create_project(client) -> str:  # type: ignore[no-untyped-def]
    return client.post("/projects", json={"name": "p"}).json()["id"]


def test_create_document(client) -> None:  # type: ignore[no-untyped-def]
    project_id = _create_project(client)
    resp = client.post(f"/projects/{project_id}/documents", json={"title": "d"})
    assert resp.status_code == 201
    data = resp.json()
    assert data["title"] == "d"
    assert data["project_id"] == project_id


def test_create_document_project_not_found(client) -> None:  # type: ignore[no-untyped-def]
    resp = client.post(
        "/projects/00000000-0000-0000-0000-000000000000/documents", json={"title": "d"}
    )
    assert resp.status_code == 404


def test_create_document_empty_title(client) -> None:  # type: ignore[no-untyped-def]
    project_id = _create_project(client)
    resp = client.post(f"/projects/{project_id}/documents", json={"title": "   "})
    assert resp.status_code == 422


def test_list_documents(client) -> None:  # type: ignore[no-untyped-def]
    project_id = _create_project(client)
    client.post(f"/projects/{project_id}/documents", json={"title": "a"})
    client.post(f"/projects/{project_id}/documents", json={"title": "b"})
    resp = client.get(f"/projects/{project_id}/documents")
    assert resp.status_code == 200
    titles = {d["title"] for d in resp.json()}
    assert {"a", "b"} <= titles


def test_cross_project_get_returns_404(client) -> None:  # type: ignore[no-untyped-def]
    p1 = _create_project(client)
    p2 = _create_project(client)
    document = client.post(f"/projects/{p1}/documents", json={"title": "d"}).json()
    resp = client.get(f"/projects/{p2}/documents/{document['id']}")
    assert resp.status_code == 404


def test_delete_document(client) -> None:  # type: ignore[no-untyped-def]
    project_id = _create_project(client)
    document = client.post(f"/projects/{project_id}/documents", json={"title": "d"}).json()
    resp = client.delete(f"/projects/{project_id}/documents/{document['id']}")
    assert resp.status_code == 204
    assert client.get(f"/projects/{project_id}/documents/{document['id']}").status_code == 404
