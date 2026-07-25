"""API 回归测试：PATCH omitted/null 语义、extra 字段、父资源软删除隔离、跨项目隔离。

使用 TestClient + 事务回滚 db_session，不使用 reqpilot 开发库。
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

_DELETED_PROJECT_ID = "00000000-0000-0000-0000-000000000000"


def _create_project(client: TestClient, **fields: str) -> str:
    return client.post("/projects", json={"name": "p", **fields}).json()["id"]


def _create_document(client: TestClient, project_id: str, **fields: str) -> str:
    return client.post(f"/projects/{project_id}/documents", json={"title": "d", **fields}).json()[
        "id"
    ]


def _create_version(client: TestClient, project_id: str, document_id: str) -> str:
    return client.post(
        f"/projects/{project_id}/documents/{document_id}/versions",
        json={"document_type": "pdf", "source_kind": "file", "filename": "a.pdf"},
    ).json()["id"]


# ---------- Project PATCH ----------


def test_patch_project_description_omitted_keeps_value(client: TestClient) -> None:
    pid = _create_project(client, description="desc")
    resp = client.patch(f"/projects/{pid}", json={"name": "new"})
    assert resp.status_code == 200
    assert resp.json()["description"] == "desc"


def test_patch_project_description_null_clears(client: TestClient) -> None:
    pid = _create_project(client, description="desc")
    resp = client.patch(f"/projects/{pid}", json={"description": None})
    assert resp.status_code == 200
    assert resp.json()["description"] is None


def test_patch_project_description_blank_clears(client: TestClient) -> None:
    pid = _create_project(client, description="desc")
    resp = client.patch(f"/projects/{pid}", json={"description": "   "})
    assert resp.status_code == 200
    assert resp.json()["description"] is None


def test_patch_project_name_omitted_keeps_value(client: TestClient) -> None:
    pid = _create_project(client, name="orig")
    resp = client.patch(f"/projects/{pid}", json={"description": "x"})
    assert resp.status_code == 200
    assert resp.json()["name"] == "orig"


def test_patch_project_name_null_returns_422(client: TestClient) -> None:
    pid = _create_project(client)
    resp = client.patch(f"/projects/{pid}", json={"name": None})
    assert resp.status_code == 422


def test_patch_project_name_blank_returns_422(client: TestClient) -> None:
    pid = _create_project(client)
    resp = client.patch(f"/projects/{pid}", json={"name": "   "})
    assert resp.status_code == 422


@pytest.mark.parametrize("extra_field", ["id", "created_at", "updated_at", "deleted_at"])
def test_patch_project_rejects_extra_fields(client: TestClient, extra_field: str) -> None:
    pid = _create_project(client)
    resp = client.patch(f"/projects/{pid}", json={extra_field: _DELETED_PROJECT_ID})
    assert resp.status_code == 422


def test_create_project_rejects_extra_fields(client: TestClient) -> None:
    resp = client.post("/projects", json={"name": "p", "id": _DELETED_PROJECT_ID})
    assert resp.status_code == 422


# ---------- Document PATCH ----------


def test_patch_document_description_omitted_keeps_value(client: TestClient) -> None:
    pid = _create_project(client)
    did = _create_document(client, pid, description="desc")
    resp = client.patch(f"/projects/{pid}/documents/{did}", json={"title": "new"})
    assert resp.status_code == 200
    assert resp.json()["description"] == "desc"


def test_patch_document_description_null_clears(client: TestClient) -> None:
    pid = _create_project(client)
    did = _create_document(client, pid, description="desc")
    resp = client.patch(f"/projects/{pid}/documents/{did}", json={"description": None})
    assert resp.status_code == 200
    assert resp.json()["description"] is None


def test_patch_document_description_blank_clears(client: TestClient) -> None:
    pid = _create_project(client)
    did = _create_document(client, pid, description="desc")
    resp = client.patch(f"/projects/{pid}/documents/{did}", json={"description": "   "})
    assert resp.status_code == 200
    assert resp.json()["description"] is None


def test_patch_document_title_omitted_keeps_value(client: TestClient) -> None:
    pid = _create_project(client)
    did = _create_document(client, pid, title="orig")
    resp = client.patch(f"/projects/{pid}/documents/{did}", json={"description": "x"})
    assert resp.status_code == 200
    assert resp.json()["title"] == "orig"


def test_patch_document_title_null_returns_422(client: TestClient) -> None:
    pid = _create_project(client)
    did = _create_document(client, pid)
    resp = client.patch(f"/projects/{pid}/documents/{did}", json={"title": None})
    assert resp.status_code == 422


def test_patch_document_title_blank_returns_422(client: TestClient) -> None:
    pid = _create_project(client)
    did = _create_document(client, pid)
    resp = client.patch(f"/projects/{pid}/documents/{did}", json={"title": "   "})
    assert resp.status_code == 422


@pytest.mark.parametrize(
    "extra_field", ["project_id", "id", "created_at", "updated_at", "deleted_at"]
)
def test_patch_document_rejects_extra_fields(client: TestClient, extra_field: str) -> None:
    pid = _create_project(client)
    did = _create_document(client, pid)
    resp = client.patch(f"/projects/{pid}/documents/{did}", json={extra_field: _DELETED_PROJECT_ID})
    assert resp.status_code == 422


def test_create_document_rejects_extra_fields(client: TestClient) -> None:
    pid = _create_project(client)
    resp = client.post(f"/projects/{pid}/documents", json={"title": "d", "id": _DELETED_PROJECT_ID})
    assert resp.status_code == 422


def test_create_version_rejects_extra_fields(client: TestClient) -> None:
    pid = _create_project(client)
    did = _create_document(client, pid)
    resp = client.post(
        f"/projects/{pid}/documents/{did}/versions",
        json={
            "document_type": "pdf",
            "source_kind": "file",
            "filename": "a.pdf",
            "id": _DELETED_PROJECT_ID,
        },
    )
    assert resp.status_code == 422


# ---------- Project 软删除后子资源访问 ----------


def test_soft_deleted_project_child_access_returns_404(client: TestClient) -> None:
    pid = _create_project(client)
    did = _create_document(client, pid)
    vid = _create_version(client, pid, did)
    assert client.delete(f"/projects/{pid}").status_code == 204

    base = f"/projects/{pid}/documents"
    assert client.post(base, json={"title": "x"}).status_code == 404
    assert client.get(base).status_code == 404
    assert client.get(f"{base}/{did}").status_code == 404
    assert client.patch(f"{base}/{did}", json={"title": "x"}).status_code == 404
    assert client.delete(f"{base}/{did}").status_code == 404

    vbase = f"{base}/{did}/versions"
    assert (
        client.post(
            vbase,
            json={"document_type": "pdf", "source_kind": "file", "filename": "a.pdf"},
        ).status_code
        == 404
    )
    assert client.get(vbase).status_code == 404
    assert client.get(f"{vbase}/{vid}").status_code == 404


# ---------- Document 软删除后 Version 访问 ----------


def test_soft_deleted_document_version_access_returns_404(client: TestClient) -> None:
    pid = _create_project(client)
    did = _create_document(client, pid)
    vid = _create_version(client, pid, did)
    assert client.delete(f"/projects/{pid}/documents/{did}").status_code == 204

    vbase = f"/projects/{pid}/documents/{did}/versions"
    assert (
        client.post(
            vbase,
            json={"document_type": "pdf", "source_kind": "file", "filename": "a.pdf"},
        ).status_code
        == 404
    )
    assert client.get(vbase).status_code == 404
    assert client.get(f"{vbase}/{vid}").status_code == 404


# ---------- 跨项目隔离 ----------


def test_cross_project_document_detail_returns_404(client: TestClient) -> None:
    pa = _create_project(client, name="a")
    pb = _create_project(client, name="b")
    did = _create_document(client, pa)
    assert client.get(f"/projects/{pb}/documents/{did}").status_code == 404


def test_cross_project_version_list_returns_404(client: TestClient) -> None:
    pa = _create_project(client, name="a")
    pb = _create_project(client, name="b")
    did = _create_document(client, pa)
    _create_version(client, pa, did)
    assert client.get(f"/projects/{pb}/documents/{did}/versions").status_code == 404


def test_cross_project_version_detail_returns_404(client: TestClient) -> None:
    pa = _create_project(client, name="a")
    pb = _create_project(client, name="b")
    did = _create_document(client, pa)
    vid = _create_version(client, pa, did)
    assert client.get(f"/projects/{pb}/documents/{did}/versions/{vid}").status_code == 404
