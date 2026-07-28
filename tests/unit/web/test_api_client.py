"""Phase 6-I1 API Client 直接测试。

使用 httpx.MockTransport，不启动真实 API Server，不连接数据库或 Qdrant。
"""

from __future__ import annotations

import json
from uuid import UUID, uuid4

import httpx
import pytest

from apps.web.api_client import (
    ApiError,
    ConnectionError,
    ReqPilotApiClient,
    UnexpectedResponse,
)

_PROJECT_ID = UUID("00000000-0000-0000-0000-000000000001")
_DOC_ID = UUID("00000000-0000-0000-0000-000000000002")
_VERSION_ID = UUID("00000000-0000-0000-0000-000000000003")
_REVIEW_RUN_ID = UUID("00000000-0000-0000-0000-000000000004")
_WF_EXEC_ID = UUID("00000000-0000-0000-0000-000000000005")


def _client(handler) -> ReqPilotApiClient:
    return ReqPilotApiClient(transport=httpx.MockTransport(handler), base_url="http://test")


def _json_response(status: int, body: object) -> httpx.Response:
    return httpx.Response(status, json=body)


def _no_content() -> httpx.Response:
    return httpx.Response(204)


# ── list_projects ──


def test_list_projects_200() -> None:
    body = [
        {
            "id": str(_PROJECT_ID),
            "name": "demo",
            "description": None,
            "status": "active",
            "created_at": "2026-01-01T00:00:00",
            "updated_at": "2026-01-01T00:00:00",
        }
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        return _json_response(200, body)

    client = _client(handler)
    result = client.list_projects()
    assert len(result) == 1
    assert result[0].name == "demo"
    assert result[0].id == _PROJECT_ID


def test_list_projects_empty_200() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return _json_response(200, [])

    client = _client(handler)
    result = client.list_projects()
    assert result == []


def test_list_projects_404() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return _json_response(404, {"detail": "not found"})

    client = _client(handler)
    with pytest.raises(ApiError) as exc:
        client.list_projects()
    assert exc.value.http_status == 404


def test_list_projects_503() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return _json_response(503, {"detail": "unavailable"})

    client = _client(handler)
    with pytest.raises(ApiError) as exc:
        client.list_projects()
    assert exc.value.http_status == 503


def test_list_projects_invalid_json() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"not json")

    client = _client(handler)
    with pytest.raises(UnexpectedResponse):
        client.list_projects()


def test_list_projects_unexpected_structure() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return _json_response(200, {"items": []})

    client = _client(handler)
    with pytest.raises(UnexpectedResponse):
        client.list_projects()


# ── connection failure ──


def test_connection_refused() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    client = _client(handler)
    with pytest.raises(ConnectionError):
        client.list_projects()


def test_read_timeout() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("read timeout")

    client = _client(handler)
    with pytest.raises(ConnectionError):
        client.list_projects()


# ── create_project ──


def test_create_project_201() -> None:
    body = {
        "id": str(_PROJECT_ID),
        "name": "new",
        "description": None,
        "status": "active",
        "created_at": "2026-01-01T00:00:00",
        "updated_at": "2026-01-01T00:00:00",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        req_body = json.loads(request.content)
        assert req_body["name"] == "new"
        return _json_response(201, body)

    client = _client(handler)
    result = client.create_project("new")
    assert result.name == "new"
    assert result.status == "active"


def test_create_project_422() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return _json_response(422, {"detail": "name 不能为空"})

    client = _client(handler)
    with pytest.raises(ApiError) as exc:
        client.create_project("")
    assert exc.value.http_status == 422


# ── get_project ──


def test_get_project_200() -> None:
    body = {
        "id": str(_PROJECT_ID),
        "name": "demo",
        "description": None,
        "status": "active",
        "created_at": "2026-01-01T00:00:00",
        "updated_at": "2026-01-01T00:00:00",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return _json_response(200, body)

    client = _client(handler)
    result = client.get_project(_PROJECT_ID)
    assert result.name == "demo"


def test_get_project_404() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return _json_response(404, {"detail": "not found"})

    client = _client(handler)
    with pytest.raises(ApiError) as exc:
        client.get_project(_PROJECT_ID)
    assert exc.value.http_status == 404


# ── documents ──


def test_list_documents_200() -> None:
    body = [
        {
            "id": str(_DOC_ID),
            "project_id": str(_PROJECT_ID),
            "title": "PRD v1",
            "description": None,
            "status": "active",
            "created_at": "2026-01-01T00:00:00",
            "updated_at": "2026-01-01T00:00:00",
        }
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        return _json_response(200, body)

    client = _client(handler)
    result = client.list_documents(_PROJECT_ID)
    assert len(result) == 1
    assert result[0].title == "PRD v1"


def test_create_document_201() -> None:
    body = {
        "id": str(_DOC_ID),
        "project_id": str(_PROJECT_ID),
        "title": "PRD",
        "description": None,
        "status": "active",
        "created_at": "2026-01-01T00:00:00",
        "updated_at": "2026-01-01T00:00:00",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return _json_response(201, body)

    client = _client(handler)
    result = client.create_document(_PROJECT_ID, "PRD")
    assert result.title == "PRD"


def test_delete_document_204() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "DELETE"
        return _no_content()

    client = _client(handler)
    result = client.delete_document(_PROJECT_ID, _DOC_ID)
    assert result is None


def test_delete_document_404() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return _json_response(404, {"detail": "not found"})

    client = _client(handler)
    with pytest.raises(ApiError) as exc:
        client.delete_document(_PROJECT_ID, _DOC_ID)
    assert exc.value.http_status == 404


# ── versions ──


def test_list_versions_200() -> None:
    body = [
        {
            "id": str(_VERSION_ID),
            "project_id": str(_PROJECT_ID),
            "document_id": str(_DOC_ID),
            "version_number": 1,
            "filename": "prd.pdf",
            "document_type": "pdf",
            "source_kind": "file",
            "document_date": None,
            "content_hash": None,
            "storage_path": None,
            "parse_status": "ready",
            "created_at": "2026-01-01T00:00:00",
        }
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        return _json_response(200, body)

    client = _client(handler)
    result = client.list_versions(_PROJECT_ID, _DOC_ID)
    assert len(result) == 1
    assert result[0].version_number == 1
    assert result[0].parse_status == "ready"


def test_create_version_201() -> None:
    body = {
        "id": str(_VERSION_ID),
        "project_id": str(_PROJECT_ID),
        "document_id": str(_DOC_ID),
        "version_number": 1,
        "filename": "prd.pdf",
        "document_type": "pdf",
        "source_kind": "file",
        "document_date": None,
        "content_hash": None,
        "storage_path": None,
        "parse_status": "pending",
        "created_at": "2026-01-01T00:00:00",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return _json_response(201, body)

    client = _client(handler)
    result = client.create_version(_PROJECT_ID, _DOC_ID, "pdf", "file", "prd.pdf")
    assert result.document_type == "pdf"


# ── upload ──


def test_upload_version_202() -> None:
    body = {
        "id": str(_VERSION_ID),
        "project_id": str(_PROJECT_ID),
        "document_id": str(_DOC_ID),
        "version_number": 1,
        "filename": "upload.pdf",
        "document_type": "pdf",
        "source_kind": "file",
        "content_hash": None,
        "storage_path": None,
        "parse_status": "pending",
        "index_status": "pending",
        "created_at": "2026-01-01T00:00:00",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return _json_response(202, body)

    client = _client(handler)
    result = client.upload_version(_PROJECT_ID, _DOC_ID, "upload.pdf", b"data")
    assert result.parse_status == "pending"
    assert result.index_status == "pending"


# ── paste ──


def test_paste_version_202() -> None:
    body = {
        "id": str(_VERSION_ID),
        "project_id": str(_PROJECT_ID),
        "document_id": str(_DOC_ID),
        "version_number": 1,
        "filename": None,
        "document_type": "pasted",
        "source_kind": "pasted_text",
        "content_hash": None,
        "storage_path": None,
        "parse_status": "pending",
        "index_status": "pending",
        "created_at": "2026-01-01T00:00:00",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return _json_response(202, body)

    client = _client(handler)
    result = client.paste_version(_PROJECT_ID, _DOC_ID, "some text")
    assert result.source_kind == "pasted_text"


# ── retry_index ──


def test_retry_index_202() -> None:
    body = {
        "id": str(_VERSION_ID),
        "project_id": str(_PROJECT_ID),
        "document_id": str(_DOC_ID),
        "version_number": 1,
        "filename": None,
        "document_type": "pdf",
        "source_kind": "file",
        "content_hash": None,
        "storage_path": None,
        "parse_status": "ready",
        "index_status": "indexing",
        "created_at": "2026-01-01T00:00:00",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return _json_response(202, body)

    client = _client(handler)
    result = client.retry_index(_PROJECT_ID, _DOC_ID, _VERSION_ID)
    assert result.index_status == "indexing"


# ── search_evidence ──


def test_search_evidence_200() -> None:
    body = {
        "project_id": str(_PROJECT_ID),
        "original_query": "test",
        "effective_query": "test",
        "rewrite_applied": False,
        "rerank_applied": False,
        "degradations": [],
        "evidence": [
            {
                "rank": 1,
                "reference": "prd.pdf v1 p2",
                "text": "The system shall support login.",
                "chunk_id": str(uuid4()),
                "document_id": str(_DOC_ID),
                "document_version_id": str(_VERSION_ID),
                "source_type": "paragraph",
                "chunk_index": 0,
                "page_number": 2,
                "slide_number": None,
                "sheet_name": None,
                "cell_range": None,
                "heading_path": ["Auth"],
                "score": 0.95,
                "score_type": "rrf",
            }
        ],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return _json_response(200, body)

    client = _client(handler)
    result = client.search_evidence(_PROJECT_ID, "test")
    assert len(result.evidence) == 1
    assert result.evidence[0].rank == 1
    assert result.evidence[0].reference == "prd.pdf v1 p2"
    assert result.evidence[0].score_type == "rrf"


def test_search_evidence_empty() -> None:
    body = {
        "project_id": str(_PROJECT_ID),
        "original_query": "xyz",
        "effective_query": "xyz",
        "rewrite_applied": False,
        "rerank_applied": False,
        "degradations": [],
        "evidence": [],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return _json_response(200, body)

    client = _client(handler)
    result = client.search_evidence(_PROJECT_ID, "xyz")
    assert len(result.evidence) == 0


# ── workflow status ──


def test_get_workflow_status_200() -> None:
    body = {
        "workflow_execution_id": str(_WF_EXEC_ID),
        "workflow_status": "awaiting_human",
        "review_run_status": "awaiting_review",
        "requires_human_review": True,
        "decision_id": None,
        "safe_error_code": None,
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return _json_response(200, body)

    client = _client(handler)
    result = client.get_workflow_status(_PROJECT_ID, _REVIEW_RUN_ID, _WF_EXEC_ID)
    assert result.workflow_status == "awaiting_human"
    assert result.requires_human_review is True
    assert result.safe_error_code is None


def test_get_workflow_status_404() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return _json_response(404, {"detail": "not found"})

    client = _client(handler)
    with pytest.raises(ApiError) as exc:
        client.get_workflow_status(_PROJECT_ID, _REVIEW_RUN_ID, _WF_EXEC_ID)
    assert exc.value.http_status == 404


# ── 409 conflict ──


def test_conflict_raises_api_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return _json_response(409, {"detail": "冲突"})

    client = _client(handler)
    with pytest.raises(ApiError) as exc:
        client.create_project("name")
    assert exc.value.http_status == 409


# ── 500 internal error ──


def test_500_raises_api_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return _json_response(500, {"detail": "boom"})

    client = _client(handler)
    with pytest.raises(ApiError) as exc:
        client.list_projects()
    assert exc.value.http_status == 500


# ── Evidence DTO only allows safe fields ──


def test_evidence_dto_no_internal_fields() -> None:
    """EvidenceInfo 只包含安全展示字段，无 embedding/chunk payload/internal IDs。"""
    from apps.web.api_client import EvidenceInfo

    fields = set(EvidenceInfo.__dataclass_fields__)
    safe_fields = {
        "rank",
        "reference",
        "text",
        "chunk_id",
        "document_id",
        "document_version_id",
        "source_type",
        "chunk_index",
        "page_number",
        "slide_number",
        "sheet_name",
        "cell_range",
        "heading_path",
        "score",
        "score_type",
    }
    assert fields == safe_fields


# ── WorkflowStatus DTO no internal fields ──


def test_workflow_status_dto_no_internal_fields() -> None:
    """WorkflowStatusInfo 不含 token/lease/generation/worker_id/checkpoint。"""
    from apps.web.api_client import WorkflowStatusInfo

    fields = set(WorkflowStatusInfo.__dataclass_fields__)
    forbidden = {
        "processing_token",
        "lease",
        "generation",
        "worker_id",
        "checkpoint",
        "processing_started_at",
        "checkpoint_payload",
    }
    safe_fields = {
        "workflow_execution_id",
        "workflow_status",
        "review_run_status",
        "requires_human_review",
        "decision_id",
        "safe_error_code",
    }
    assert fields == safe_fields
    assert fields.isdisjoint(forbidden)


# ── ApiError types ──


def test_connection_error_is_api_error() -> None:
    err = ConnectionError()
    assert isinstance(err, ApiError)
    assert err.http_status == 0
    assert err.safe_error_code == "CONNECTION_ERROR"


def test_unexpected_response_is_api_error() -> None:
    err = UnexpectedResponse(http_status=200, detail="bad")
    assert isinstance(err, ApiError)
    assert err.safe_error_code == "UNEXPECTED_RESPONSE"
