"""Phase 6-I1 API Client 测试 — 严格类型校验 + 错误处理。"""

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


# ═══════════════════════════  success paths  ═══════════════════════════


def _project_body(pid=None, name="demo"):
    return {
        "id": str(pid or _PID),
        "name": name,
        "description": None,
        "status": "active",
        "created_at": "t",
        "updated_at": "t",
    }


def _doc_body(did=None, pid=None, title="PRD"):
    return {
        "id": str(did or _DID),
        "project_id": str(pid or _PID),
        "title": title,
        "description": None,
        "status": "active",
        "created_at": "t",
        "updated_at": "t",
    }


def _version_body(vid=None, pid=None, did=None):
    return {
        "id": str(vid or _VID),
        "project_id": str(pid or _PID),
        "document_id": str(did or _DID),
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


def _ingestion_body(vid=None, pid=None, did=None):
    b = _version_body(vid, pid, did)
    b["index_status"] = "pending"
    return b


class TestSuccess:
    def test_list_projects(self):
        def h(req):
            return _json(200, [_project_body()])

        r = _client(h).list_projects()
        assert r[0].name == "demo"

    def test_create_project(self):
        def h(req):
            return _json(201, _project_body(name="new"))

        assert _client(h).create_project("new").name == "new"

    def test_list_documents(self):
        def h(req):
            return _json(200, [_doc_body()])

        assert _client(h).list_documents(_PID)[0].title == "PRD"

    def test_create_document(self):
        def h(req):
            return _json(201, _doc_body())

        assert _client(h).create_document(_PID, "PRD").title == "PRD"

    def test_list_versions(self):
        def h(req):
            return _json(200, [_version_body()])

        assert _client(h).list_versions(_PID, _DID)[0].parse_status == "ready"

    def test_upload(self):
        def h(req):
            return _json(202, _ingestion_body())

        r = _client(h).upload_version(_PID, _DID, "f.pdf", b"d")
        assert r.index_status == "pending"

    def test_paste(self):
        def h(req):
            return _json(202, _ingestion_body())

        r = _client(h).paste_version(_PID, _DID, "text")
        assert r.index_status == "pending"


# ═══════════════════════════  error handling  ═══════════════════════════


class TestErrorSafety:
    def test_404_safe(self):
        def h(req):
            return _json(404, {"detail": "secret"})

        with pytest.raises(ApiError) as e:
            _client(h).list_projects()
        assert "secret" not in e.value.safe_message
        assert e.value.http_status == 404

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
        assert "<html" not in e.value.safe_message

    def test_connection_refused(self):
        def h(req):
            raise httpx.ConnectError("refused")

        with pytest.raises(ConnectionError):
            _client(h).list_projects()

    def test_non_json_error(self):
        def h(req):
            return httpx.Response(500, content=b"boom")

        with pytest.raises(ApiError) as e:
            _client(h).list_projects()
        assert "boom" not in e.value.safe_message


# ═══════════════════════════  strict type validation  ═══════════════════════════


class TestStrictTypes:
    """验证 API client 对响应字段类型进行严格校验，不使用 str()/int() 兜底。"""

    def test_name_is_list(self):
        b = _project_body()
        b["name"] = ["not", "a", "string"]

        def h(req):
            return _json(200, [b])

        with pytest.raises(UnexpectedResponse):
            _client(h).list_projects()

    def test_title_is_int(self):
        b = _doc_body()
        b["title"] = 42

        def h(req):
            return _json(201, b)

        with pytest.raises(UnexpectedResponse):
            _client(h).create_document(_PID, "x")

    def test_description_is_dict(self):
        b = _doc_body()
        b["description"] = {"key": "val"}

        def h(req):
            return _json(200, [b])

        with pytest.raises(UnexpectedResponse):
            _client(h).list_documents(_PID)

    def test_version_number_is_string(self):
        b = _version_body()
        b["version_number"] = "one"

        def h(req):
            return _json(200, [b])

        with pytest.raises(UnexpectedResponse):
            _client(h).list_versions(_PID, _DID)

    def test_version_number_is_bool(self):
        b = _version_body()
        b["version_number"] = True

        def h(req):
            return _json(200, [b])

        with pytest.raises(UnexpectedResponse):
            _client(h).list_versions(_PID, _DID)

    def test_parse_status_is_none(self):
        b = _version_body()
        b["parse_status"] = None

        def h(req):
            return _json(200, [b])

        with pytest.raises(UnexpectedResponse):
            _client(h).list_versions(_PID, _DID)

    def test_index_status_is_list(self):
        b = _ingestion_body()
        b["index_status"] = [1, 2, 3]

        def h(req):
            return _json(202, b)

        with pytest.raises(UnexpectedResponse):
            _client(h).upload_version(_PID, _DID, "f", b"d")

    def test_created_at_missing(self):
        b = _project_body()
        del b["created_at"]

        def h(req):
            return _json(200, [b])

        with pytest.raises(UnexpectedResponse):
            _client(h).list_projects()

    def test_project_id_invalid_uuid(self):
        b = _doc_body()
        b["project_id"] = "not-a-uuid"

        def h(req):
            return _json(200, [b])

        with pytest.raises(UnexpectedResponse):
            _client(h).list_documents(_PID)

    def test_name_is_bool(self):
        b = _project_body()
        b["name"] = False

        def h(req):
            return _json(200, [b])

        with pytest.raises(UnexpectedResponse):
            _client(h).list_projects()

    def test_call_log_records(self):
        """call_log 记录每次调用的方法名。"""

        def h(req):
            return _json(200, [])

        c = _client(h)
        c.list_projects()
        assert c.call_log[0][0] == "list_projects"


# ═══════════════════════════  DTO safety  ═══════════════════════════


class TestDtoSafety:
    def test_evidence_no_forbidden_fields(self):
        forbidden = {
            "embedding",
            "chunk_payload",
            "prompt",
            "processing_token",
            "lease",
            "generation",
            "worker_id",
            "checkpoint",
        }
        assert set(EvidenceInfo.__dataclass_fields__).isdisjoint(forbidden)

    def test_workflow_status_no_forbidden_fields(self):
        forbidden = {
            "processing_token",
            "lease",
            "generation",
            "worker_id",
            "checkpoint",
            "processing_started_at",
        }
        assert set(WorkflowStatusInfo.__dataclass_fields__).isdisjoint(forbidden)

    def test_api_error_is_exception(self):
        assert isinstance(ApiError(500, "msg"), Exception)

    def test_connection_error_is_api_error(self):
        assert isinstance(ConnectionError(), ApiError)

    def test_unexpected_response_is_api_error(self):
        assert isinstance(UnexpectedResponse(), ApiError)
