"""Phase 6-I1 API Client 契约测试。"""

from __future__ import annotations

from uuid import UUID

import httpx
import pytest

from apps.web.api_client import (
    ApiError,
    ConnectionError,
    EvidenceInfo,
    ReqPilotApiClient,
    UnexpectedResponse,
    WorkflowStatusInfo,
)

_PID = UUID("00000000-0000-0000-0000-000000000001")
_DID = UUID("00000000-0000-0000-0000-000000000002")
_VID = UUID("00000000-0000-0000-0000-000000000003")


def _client(handler) -> ReqPilotApiClient:
    return ReqPilotApiClient(transport=httpx.MockTransport(handler), base_url="http://test")


def _json(status: int, body: object) -> httpx.Response:
    return httpx.Response(status, json=body, headers={"content-type": "application/json"})


def _pb(**kw):
    return {
        "id": kw.get("id", str(_PID)),
        "name": kw.get("name", "demo"),
        "description": kw.get("desc"),
        "goal": kw.get("goal"),
        "tags": kw.get("tags", []),
        "status": "active",
        "created_at": "t",
        "updated_at": "t",
    }


def _db(**kw):
    return {
        "id": kw.get("id", str(_DID)),
        "project_id": kw.get("pid", str(_PID)),
        "title": kw.get("title", "PRD"),
        "description": kw.get("desc"),
        "status": "active",
        "created_at": "t",
        "updated_at": "t",
    }


def _vb(**kw):
    return {
        "id": kw.get("id", str(_VID)),
        "project_id": kw.get("pid", str(_PID)),
        "document_id": kw.get("did", str(_DID)),
        "version_number": 1,
        "filename": "f.pdf",
        "document_type": "pdf",
        "source_kind": "file",
        "document_date": None,
        "content_hash": None,
        "storage_path": None,
        "parse_status": "ready",
        "created_at": "t",
    }


def _ib(**kw):
    b = _vb(**kw)
    b["index_status"] = "pending"
    return b


# ═══════════  success + route/method contract  ═══════════


class TestSuccessAndContract:
    def test_list_projects_route(self):
        def h(req):
            assert req.method == "GET"
            assert str(req.url).endswith("/projects")
            return _json(200, [_pb()])

        r = _client(h).list_projects()
        assert r[0].name == "demo"

    def test_create_project_route(self):
        import json

        def h(req):
            assert req.method == "POST"
            body = json.loads(req.content)
            assert body["name"] == "new"
            return _json(201, _pb(name="new"))

        r = _client(h).create_project("new")
        assert r.name == "new"

    def test_create_project_with_status(self):
        """create_project 传入 status 时，HTTP 请求体包含 status。"""
        import json

        def h(req):
            body = json.loads(req.content)
            assert body["status"] == "planning"
            return _json(201, _pb(name="p"))

        r = _client(h).create_project("p", status="planning")
        assert r.name == "p"

    def test_create_project_without_status(self):
        """create_project 不传 status 时，HTTP 请求体不含 status（向后兼容）。"""
        import json

        def h(req):
            body = json.loads(req.content)
            assert "status" not in body
            return _json(201, _pb(name="p"))

        r = _client(h).create_project("p")
        assert r.name == "p"

    def test_list_documents_route(self):
        def h(req):
            assert f"/projects/{_PID}/documents" in str(req.url)
            return _json(200, [_db()])

        r = _client(h).list_documents(_PID)
        assert r[0].title == "PRD"

    def test_create_document_route(self):
        import json

        def h(req):
            assert req.method == "POST"
            body = json.loads(req.content)
            assert body["title"] == "PRD"
            return _json(201, _db(title="PRD"))

        r = _client(h).create_document(_PID, "PRD")
        assert r.title == "PRD"

    def test_list_versions_route(self):
        def h(req):
            assert f"/projects/{_PID}/documents/{_DID}/versions" in str(req.url)
            return _json(200, [_vb()])

        r = _client(h).list_versions(_PID, _DID)
        assert r[0].parse_status == "ready"

    def test_upload_route(self):
        def h(req):
            assert req.method == "POST"
            assert "/versions/upload" in str(req.url)
            return _json(202, _ib())

        r = _client(h).upload_version(_PID, _DID, "f.pdf", b"data")
        assert r.index_status == "pending"

    def test_paste_route(self):
        import json

        def h(req):
            assert req.method == "POST"
            body = json.loads(req.content)
            assert body["text"] == "hello"
            return _json(202, _ib())

        r = _client(h).paste_version(_PID, _DID, "hello")
        assert r.index_status == "pending"


# ═══════════  error status codes  ═══════════


class TestErrorStatus:
    def test_404_safe(self):
        def h(req):
            return _json(404, {"detail": "secret"})

        with pytest.raises(ApiError) as e:
            _client(h).list_projects()
        assert e.value.http_status == 404
        assert "secret" not in e.value.safe_message

    def test_409_safe(self):
        def h(req):
            return _json(409, {"detail": "conflict"})

        with pytest.raises(ApiError) as e:
            _client(h).create_project("x")
        assert e.value.http_status == 409
        assert "conflict" not in e.value.safe_message

    def test_422_safe(self):
        def h(req):
            return _json(422, {"detail": "bad"})

        with pytest.raises(ApiError) as e:
            _client(h).create_project("")
        assert e.value.http_status == 422
        assert "bad" not in e.value.safe_message

    def test_500_no_traceback(self):
        def h(req):
            return _json(500, {"detail": "Traceback: boom\n  File x.py"})

        with pytest.raises(ApiError) as e:
            _client(h).list_projects()
        assert "Traceback" not in e.value.safe_message
        assert "File" not in e.value.safe_message

    def test_503_html(self):
        def h(req):
            return httpx.Response(
                503, content=b"<html>err</html>", headers={"content-type": "text/html"}
            )

        with pytest.raises(ApiError) as e:
            _client(h).list_projects()
        assert e.value.http_status == 503
        assert "<html" not in e.value.safe_message

    def test_connect_error(self):
        def h(req):
            raise httpx.ConnectError("refused")

        with pytest.raises(ConnectionError):
            _client(h).list_projects()

    def test_connect_timeout(self):
        def h(req):
            raise httpx.ConnectTimeout("timeout")

        with pytest.raises(ConnectionError):
            _client(h).list_projects()

    def test_read_timeout(self):
        def h(req):
            raise httpx.ReadTimeout("timeout")

        with pytest.raises(ConnectionError):
            _client(h).list_projects()


# ═══════════  strict type validation  ═══════════


class TestStrictTypes:
    def test_name_is_list(self):
        b = _pb()
        b["name"] = ["bad"]

        def h(req):
            return _json(200, [b])

        with pytest.raises(UnexpectedResponse):
            _client(h).list_projects()

    def test_title_is_int(self):
        b = _db()
        b["title"] = 42

        def h(req):
            return _json(201, b)

        with pytest.raises(UnexpectedResponse):
            _client(h).create_document(_PID, "x")

    def test_desc_is_dict(self):
        b = _db()
        b["description"] = {"k": "v"}

        def h(req):
            return _json(200, [b])

        with pytest.raises(UnexpectedResponse):
            _client(h).list_documents(_PID)

    def test_version_number_string(self):
        b = _vb()
        b["version_number"] = "one"

        def h(req):
            return _json(200, [b])

        with pytest.raises(UnexpectedResponse):
            _client(h).list_versions(_PID, _DID)

    def test_version_number_bool(self):
        b = _vb()
        b["version_number"] = True

        def h(req):
            return _json(200, [b])

        with pytest.raises(UnexpectedResponse):
            _client(h).list_versions(_PID, _DID)

    def test_parse_status_none(self):
        b = _vb()
        b["parse_status"] = None

        def h(req):
            return _json(200, [b])

        with pytest.raises(UnexpectedResponse):
            _client(h).list_versions(_PID, _DID)

    def test_index_status_list(self):
        b = _ib()
        b["index_status"] = [1, 2]

        def h(req):
            return _json(202, b)

        with pytest.raises(UnexpectedResponse):
            _client(h).upload_version(_PID, _DID, "f", b"d")

    def test_missing_field(self):
        b = _pb()
        del b["created_at"]

        def h(req):
            return _json(200, [b])

        with pytest.raises(UnexpectedResponse):
            _client(h).list_projects()

    def test_invalid_uuid(self):
        b = _db()
        b["project_id"] = "bad"

        def h(req):
            return _json(200, [b])

        with pytest.raises(UnexpectedResponse):
            _client(h).list_documents(_PID)

    def test_name_is_bool(self):
        b = _pb()
        b["name"] = False

        def h(req):
            return _json(200, [b])

        with pytest.raises(UnexpectedResponse):
            _client(h).list_projects()


# ═══════════  2xx invalid JSON  ═══════════


class TestInvalidJson:
    def test_200_not_json(self):
        def h(req):
            return httpx.Response(200, content=b"not json")

        with pytest.raises(UnexpectedResponse):
            _client(h).list_projects()

    def test_201_not_json(self):
        def h(req):
            return httpx.Response(201, content=b"not json")

        with pytest.raises(UnexpectedResponse):
            _client(h).create_project("x")

    def test_202_not_json(self):
        def h(req):
            return httpx.Response(202, content=b"not json")

        with pytest.raises(UnexpectedResponse):
            _client(h).upload_version(_PID, _DID, "f", b"d")

    def test_200_wrong_structure(self):
        def h(req):
            return _json(200, {"wrong": "type"})

        with pytest.raises(UnexpectedResponse):
            _client(h).list_projects()

    def test_201_wrong_structure(self):
        def h(req):
            return _json(201, ["list"])

        with pytest.raises(UnexpectedResponse):
            _client(h).create_project("x")


# ═══════════  DTO safety  ═══════════


class TestDtoSafety:
    def test_evidence_no_forbidden(self):
        forbidden = {
            "embedding",
            "prompt",
            "processing_token",
            "lease",
            "generation",
            "worker_id",
            "checkpoint",
        }
        assert set(EvidenceInfo.__dataclass_fields__).isdisjoint(forbidden)

    def test_wf_status_no_forbidden(self):
        forbidden = {"processing_token", "lease", "generation", "worker_id", "checkpoint"}
        assert set(WorkflowStatusInfo.__dataclass_fields__).isdisjoint(forbidden)
