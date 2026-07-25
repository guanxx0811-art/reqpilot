"""DocumentVersion API 测试。"""

from __future__ import annotations


def _create_project_and_document(client) -> tuple[str, str]:  # type: ignore[no-untyped-def]
    project = client.post("/projects", json={"name": "p"}).json()
    document = client.post(f"/projects/{project['id']}/documents", json={"title": "d"}).json()
    return project["id"], document["id"]


def test_create_version(client) -> None:  # type: ignore[no-untyped-def]
    project_id, document_id = _create_project_and_document(client)
    resp = client.post(
        f"/projects/{project_id}/documents/{document_id}/versions",
        json={"document_type": "pdf", "source_kind": "file", "filename": "a.pdf"},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["version_number"] == 1
    assert data["parse_status"] == "pending"
    assert data["filename"] == "a.pdf"


def test_version_increments(client) -> None:  # type: ignore[no-untyped-def]
    project_id, document_id = _create_project_and_document(client)
    base = f"/projects/{project_id}/documents/{document_id}/versions"
    v1 = client.post(
        base, json={"document_type": "pdf", "source_kind": "file", "filename": "a.pdf"}
    ).json()
    v2 = client.post(
        base, json={"document_type": "pdf", "source_kind": "file", "filename": "b.pdf"}
    ).json()
    assert v1["version_number"] == 1
    assert v2["version_number"] == 2


def test_version_pasted_text(client) -> None:  # type: ignore[no-untyped-def]
    project_id, document_id = _create_project_and_document(client)
    resp = client.post(
        f"/projects/{project_id}/documents/{document_id}/versions",
        json={"document_type": "pasted", "source_kind": "pasted_text"},
    )
    assert resp.status_code == 201
    assert resp.json()["version_number"] == 1


def test_version_file_requires_filename(client) -> None:  # type: ignore[no-untyped-def]
    project_id, document_id = _create_project_and_document(client)
    resp = client.post(
        f"/projects/{project_id}/documents/{document_id}/versions",
        json={"document_type": "pdf", "source_kind": "file", "filename": None},
    )
    assert resp.status_code == 422


def test_version_cross_project_404(client) -> None:  # type: ignore[no-untyped-def]
    p1 = client.post("/projects", json={"name": "p1"}).json()
    p2 = client.post("/projects", json={"name": "p2"}).json()
    document = client.post(f"/projects/{p1['id']}/documents", json={"title": "d"}).json()
    resp = client.post(
        f"/projects/{p2['id']}/documents/{document['id']}/versions",
        json={"document_type": "pdf", "source_kind": "file", "filename": "a.pdf"},
    )
    assert resp.status_code == 404


def test_list_versions_ordered(client) -> None:  # type: ignore[no-untyped-def]
    project_id, document_id = _create_project_and_document(client)
    base = f"/projects/{project_id}/documents/{document_id}/versions"
    client.post(base, json={"document_type": "pdf", "source_kind": "file", "filename": "a.pdf"})
    client.post(base, json={"document_type": "pdf", "source_kind": "file", "filename": "b.pdf"})
    resp = client.get(base)
    assert resp.status_code == 200
    numbers = [v["version_number"] for v in resp.json()]
    assert numbers == [1, 2]


def test_get_version_not_found(client) -> None:  # type: ignore[no-untyped-def]
    project_id, document_id = _create_project_and_document(client)
    resp = client.get(
        f"/projects/{project_id}/documents/{document_id}/versions"
        "/00000000-0000-0000-0000-000000000000"
    )
    assert resp.status_code == 404
