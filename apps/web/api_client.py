"""ReqPilot API HTTP client。

只通过 HTTP 调用 apps/api，不直接访问数据库、Qdrant 或模型。
"""

from __future__ import annotations

import json as _json
import os
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import httpx

DEFAULT_API_BASE_URL = "http://localhost:8000"
DEFAULT_CONNECT_TIMEOUT = 5.0
DEFAULT_READ_TIMEOUT = 30.0


# ── UI-safe error types ──


class ApiError(Exception):
    def __init__(self, http_status: int, safe_message: str = "") -> None:
        self.http_status = http_status
        self.safe_message = safe_message
        super().__init__(safe_message)


class ConnectionError(ApiError):
    def __init__(self, message: str = "无法连接到 API 服务，请确认服务已启动") -> None:
        super().__init__(http_status=0, safe_message=message)


class UnexpectedResponse(ApiError):
    def __init__(self, message: str = "API 返回了非预期响应，请稍后重试") -> None:
        super().__init__(http_status=0, safe_message=message)


# ── Safe error messages ──

_SAFE_STATUS_MESSAGES: dict[int, str] = {
    404: "未找到请求的资源",
    409: "操作冲突，请刷新后重试",
    422: "输入数据不合法",
    500: "服务内部错误，请稍后重试",
    503: "服务暂不可用，请稍后重试",
}


# ── Strict field parsing ──


def _require_dict(data: object) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise UnexpectedResponse()
    return data


def _require_list(data: object) -> list[Any]:
    if not isinstance(data, list):
        raise UnexpectedResponse()
    return data


def _require_str(value: object) -> str:
    if isinstance(value, bool) or not isinstance(value, str):
        raise UnexpectedResponse()
    return value


def _require_opt_str(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, str):
        raise UnexpectedResponse()
    return value


def _require_int(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise UnexpectedResponse()
    return value


def _require_uuid(value: object) -> UUID:
    if isinstance(value, bool) or not isinstance(value, str):
        raise UnexpectedResponse()
    try:
        return UUID(value)
    except (ValueError, AttributeError):
        raise UnexpectedResponse() from None


# ── UI DTO ──


@dataclass(frozen=True, slots=True)
class ProjectInfo:
    id: UUID
    name: str
    description: str | None
    status: str
    created_at: str
    updated_at: str

    @classmethod
    def from_response(cls, item: object) -> ProjectInfo:
        d = _require_dict(item)
        return cls(
            id=_require_uuid(d.get("id")),
            name=_require_str(d.get("name")),
            description=_require_opt_str(d.get("description")),
            status=_require_str(d.get("status")),
            created_at=_require_str(d.get("created_at")),
            updated_at=_require_str(d.get("updated_at")),
        )


@dataclass(frozen=True, slots=True)
class DocumentInfo:
    id: UUID
    project_id: UUID
    title: str
    description: str | None
    status: str
    created_at: str
    updated_at: str

    @classmethod
    def from_response(cls, item: object) -> DocumentInfo:
        d = _require_dict(item)
        return cls(
            id=_require_uuid(d.get("id")),
            project_id=_require_uuid(d.get("project_id")),
            title=_require_str(d.get("title")),
            description=_require_opt_str(d.get("description")),
            status=_require_str(d.get("status")),
            created_at=_require_str(d.get("created_at")),
            updated_at=_require_str(d.get("updated_at")),
        )


@dataclass(frozen=True, slots=True)
class DocumentVersionInfo:
    id: UUID
    project_id: UUID
    document_id: UUID
    version_number: int
    filename: str | None
    document_type: str
    source_kind: str
    document_date: str | None
    content_hash: str | None
    storage_path: str | None
    parse_status: str
    created_at: str

    @classmethod
    def from_response(cls, item: object) -> DocumentVersionInfo:
        d = _require_dict(item)
        return cls(
            id=_require_uuid(d.get("id")),
            project_id=_require_uuid(d.get("project_id")),
            document_id=_require_uuid(d.get("document_id")),
            version_number=_require_int(d.get("version_number")),
            filename=_require_opt_str(d.get("filename")),
            document_type=_require_str(d.get("document_type")),
            source_kind=_require_str(d.get("source_kind")),
            document_date=_require_opt_str(d.get("document_date")),
            content_hash=_require_opt_str(d.get("content_hash")),
            storage_path=_require_opt_str(d.get("storage_path")),
            parse_status=_require_str(d.get("parse_status")),
            created_at=_require_str(d.get("created_at")),
        )


@dataclass(frozen=True, slots=True)
class IngestionVersionInfo:
    id: UUID
    project_id: UUID
    document_id: UUID
    version_number: int
    filename: str | None
    document_type: str
    source_kind: str
    content_hash: str | None
    storage_path: str | None
    parse_status: str
    index_status: str
    created_at: str

    @classmethod
    def from_response(cls, item: object) -> IngestionVersionInfo:
        d = _require_dict(item)
        return cls(
            id=_require_uuid(d.get("id")),
            project_id=_require_uuid(d.get("project_id")),
            document_id=_require_uuid(d.get("document_id")),
            version_number=_require_int(d.get("version_number")),
            filename=_require_opt_str(d.get("filename")),
            document_type=_require_str(d.get("document_type")),
            source_kind=_require_str(d.get("source_kind")),
            content_hash=_require_opt_str(d.get("content_hash")),
            storage_path=_require_opt_str(d.get("storage_path")),
            parse_status=_require_str(d.get("parse_status")),
            index_status=_require_str(d.get("index_status")),
            created_at=_require_str(d.get("created_at")),
        )


# ── Retrieval DTO ──


@dataclass(frozen=True, slots=True)
class RetrievalResult:
    project_id: UUID
    original_query: str
    effective_query: str
    rewrite_applied: bool
    rerank_applied: bool
    degradations: tuple[str, ...]
    evidence: tuple[EvidenceInfo, ...]

    @classmethod
    def from_response(cls, data: dict[str, object]) -> RetrievalResult:
        evidence_raw = data.get("evidence")
        if not isinstance(evidence_raw, list):
            raise UnexpectedResponse()
        evidence_items = tuple(EvidenceInfo.from_response(e) for e in evidence_raw)
        deg_raw = data.get("degradations")
        if not isinstance(deg_raw, list):
            raise UnexpectedResponse()
        degradations: tuple[str, ...] = tuple(_require_str(d) for d in deg_raw)
        return cls(
            project_id=_require_uuid(data.get("project_id")),
            original_query=_require_str(data.get("original_query")),
            effective_query=_require_str(data.get("effective_query")),
            rewrite_applied=_require_bool(data.get("rewrite_applied")),
            rerank_applied=_require_bool(data.get("rerank_applied")),
            degradations=degradations,
            evidence=evidence_items,
        )


# ── Component DTO ──


@dataclass(frozen=True, slots=True)
class EvidenceInfo:
    rank: int
    reference: str
    text: str
    chunk_id: UUID
    document_id: UUID
    document_version_id: UUID
    source_type: str
    chunk_index: int
    page_number: int | None = None
    slide_number: int | None = None
    sheet_name: str | None = None
    cell_range: str | None = None
    heading_path: tuple[str, ...] = ()
    score: float = 0.0
    score_type: str = "rrf"

    @classmethod
    def from_response(cls, item: object) -> EvidenceInfo:
        d = _require_dict(item)
        pn = d.get("page_number")
        sn = d.get("slide_number")
        score_val = d.get("score")
        if isinstance(score_val, bool) or not isinstance(score_val, (int, float)):
            raise UnexpectedResponse()
        hp_raw = d.get("heading_path")
        if not isinstance(hp_raw, list):
            raise UnexpectedResponse()
        heading_path: tuple[str, ...] = tuple(_require_str(h) for h in hp_raw)
        return cls(
            rank=_require_int(d.get("rank")),
            reference=_require_str(d.get("reference")),
            text=_require_str(d.get("text")),
            chunk_id=_require_uuid(d.get("chunk_id")),
            document_id=_require_uuid(d.get("document_id")),
            document_version_id=_require_uuid(d.get("document_version_id")),
            source_type=_require_str(d.get("source_type")),
            chunk_index=_require_int(d.get("chunk_index")),
            page_number=_require_int(pn) if pn is not None else None,
            slide_number=_require_int(sn) if sn is not None else None,
            sheet_name=_require_opt_str(d.get("sheet_name")),
            cell_range=_require_opt_str(d.get("cell_range")),
            heading_path=heading_path,
            score=float(score_val),
            score_type=_require_str(d.get("score_type")),
        )


@dataclass(frozen=True, slots=True)
class WorkflowStatusInfo:
    workflow_execution_id: UUID
    workflow_status: str
    review_run_status: str
    requires_human_review: bool
    decision_id: UUID | None = None
    safe_error_code: str | None = None

    @classmethod
    def from_response(cls, data: dict[str, object]) -> WorkflowStatusInfo:
        d = _require_dict(data)
        did = d.get("decision_id")
        err = d.get("safe_error_code")
        return cls(
            workflow_execution_id=_require_uuid(d.get("workflow_execution_id")),
            workflow_status=_require_str(d.get("workflow_status")),
            review_run_status=_require_str(d.get("review_run_status")),
            requires_human_review=_require_bool(d.get("requires_human_review")),
            decision_id=_require_uuid(did) if did is not None else None,
            safe_error_code=_require_str(err) if isinstance(err, str) else None,
        )


@dataclass(frozen=True, slots=True)
class WorkflowEnqueueInfo:
    workflow_execution_id: UUID
    status: str
    idempotent: bool

    @classmethod
    def from_response(cls, data: dict[str, object]) -> WorkflowEnqueueInfo:
        d = _require_dict(data)
        return cls(
            workflow_execution_id=_require_uuid(d.get("workflow_execution_id")),
            status=_require_str(d.get("status")),
            idempotent=_require_bool(d.get("idempotent")),
        )


@dataclass(frozen=True, slots=True)
class HumanDecisionInfo:
    decision_id: UUID
    submission_id: UUID
    decision: str
    idempotent: bool
    workflow_status: str

    @classmethod
    def from_response(cls, data: dict[str, object]) -> HumanDecisionInfo:
        d = _require_dict(data)
        return cls(
            decision_id=_require_uuid(d.get("decision_id")),
            submission_id=_require_uuid(d.get("submission_id")),
            decision=_require_str(d.get("decision")),
            idempotent=_require_bool(d.get("idempotent")),
            workflow_status=_require_str(d.get("workflow_status")),
        )


def _require_bool(value: object) -> bool:
    if isinstance(value, bool):
        return value
    raise UnexpectedResponse()


# ── API Client ──


class ReqPilotApiClient:
    """最小 HTTP API client，支持 transport 注入用于测试。"""

    def __init__(
        self,
        base_url: str | None = None,
        connect_timeout: float = DEFAULT_CONNECT_TIMEOUT,
        read_timeout: float = DEFAULT_READ_TIMEOUT,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        resolved: str = base_url or os.getenv("REQPILOT_API_BASE_URL", DEFAULT_API_BASE_URL) or ""
        self._base_url = resolved.rstrip("/")
        self._timeout = httpx.Timeout(connect_timeout, read=read_timeout)
        self._transport = transport

    def _client(self) -> httpx.Client:
        if self._transport is not None:
            return httpx.Client(transport=self._transport, timeout=self._timeout)
        return httpx.Client(timeout=self._timeout)

    @staticmethod
    def _safe_error(http_status: int) -> ApiError:
        msg = _SAFE_STATUS_MESSAGES.get(http_status, f"请求失败（{http_status}）")
        return ApiError(http_status=http_status, safe_message=msg)

    @staticmethod
    def _handle_response(response: httpx.Response, expected_status: int) -> dict[str, Any]:
        """处理 dict 响应：非预期状态码 → ApiError；2xx 非法 JSON → UnexpectedResponse。"""
        if response.status_code == expected_status:
            ct = response.headers.get("content-type", "")
            if "application/json" not in ct:
                raise UnexpectedResponse()
            try:
                data = response.json()
            except (_json.JSONDecodeError, ValueError, TypeError):
                raise UnexpectedResponse() from None
            if not isinstance(data, dict):
                raise UnexpectedResponse()
            return data
        if response.status_code >= 400:
            raise ReqPilotApiClient._safe_error(response.status_code)
        raise UnexpectedResponse()

    @staticmethod
    def _parse_list_response(response: httpx.Response, expected_status: int) -> list[Any]:
        """处理 list 响应。"""
        if response.status_code == expected_status:
            ct = response.headers.get("content-type", "")
            if "application/json" not in ct:
                raise UnexpectedResponse()
            try:
                data = response.json()
            except (_json.JSONDecodeError, ValueError, TypeError):
                raise UnexpectedResponse() from None
            if not isinstance(data, list):
                raise UnexpectedResponse()
            return data
        if response.status_code >= 400:
            raise ReqPilotApiClient._safe_error(response.status_code)
        raise UnexpectedResponse()

    def _get(self, path: str) -> httpx.Response:
        try:
            with self._client() as c:
                return c.get(f"{self._base_url}{path}")
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, OSError):
            raise ConnectionError() from None

    def _post(
        self, path: str, body: dict[str, object] | None = None, files: Any = None
    ) -> httpx.Response:
        try:
            with self._client() as c:
                if files is not None:
                    return c.post(f"{self._base_url}{path}", files=files)
                return c.post(f"{self._base_url}{path}", json=body)
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, OSError):
            raise ConnectionError() from None

    # ── Projects ──

    def list_projects(self) -> list[ProjectInfo]:
        response = self._get("/projects")
        items = self._parse_list_response(response, 200)
        return [ProjectInfo.from_response(item) for item in items]

    def create_project(self, name: str, description: str | None = None) -> ProjectInfo:
        body: dict[str, object] = {"name": name}
        if description:
            body["description"] = description
        response = self._post("/projects", body)
        data = self._handle_response(response, 201)
        return ProjectInfo.from_response(data)

    # ── Documents ──

    def list_documents(self, project_id: UUID) -> list[DocumentInfo]:
        response = self._get(f"/projects/{project_id}/documents")
        items = self._parse_list_response(response, 200)
        return [DocumentInfo.from_response(item) for item in items]

    def create_document(
        self, project_id: UUID, title: str, description: str | None = None
    ) -> DocumentInfo:
        body: dict[str, object] = {"title": title}
        if description:
            body["description"] = description
        response = self._post(f"/projects/{project_id}/documents", body)
        data = self._handle_response(response, 201)
        return DocumentInfo.from_response(data)

    # ── Document Versions ──

    def list_versions(self, project_id: UUID, document_id: UUID) -> list[DocumentVersionInfo]:
        response = self._get(f"/projects/{project_id}/documents/{document_id}/versions")
        items = self._parse_list_response(response, 200)
        return [DocumentVersionInfo.from_response(item) for item in items]

    # ── Upload / Paste ──

    def upload_version(
        self, project_id: UUID, document_id: UUID, filename: str, data: bytes
    ) -> IngestionVersionInfo:
        response = self._post(
            f"/projects/{project_id}/documents/{document_id}/versions/upload",
            files={"file": (filename, data)},
        )
        resp_data: dict[str, Any] = self._handle_response(response, 202)
        return IngestionVersionInfo.from_response(resp_data)

    def paste_version(self, project_id: UUID, document_id: UUID, text: str) -> IngestionVersionInfo:
        response = self._post(
            f"/projects/{project_id}/documents/{document_id}/versions/paste",
            body={"text": text},
        )
        data = self._handle_response(response, 202)
        return IngestionVersionInfo.from_response(data)

    # ── Retrieval ──

    def search_evidence(self, project_id: UUID, query: str, limit: int = 10) -> RetrievalResult:
        response = self._post(
            f"/projects/{project_id}/retrieval/search",
            body={"query": query, "limit": limit},
        )
        data = self._handle_response(response, 200)
        return RetrievalResult.from_response(data)

    # ── Review Workflow ──

    def enqueue_workflow(
        self,
        project_id: UUID,
        review_run_id: UUID,
        request_id: UUID,
    ) -> WorkflowEnqueueInfo:
        response = self._post(
            f"/projects/{project_id}/review-runs/{review_run_id}/workflow-executions",
            body={"request_id": str(request_id)},
        )
        data = self._handle_response(response, 202)
        return WorkflowEnqueueInfo.from_response(data)

    def get_workflow_status(
        self,
        project_id: UUID,
        review_run_id: UUID,
        workflow_execution_id: UUID,
    ) -> WorkflowStatusInfo:
        response = self._get(
            f"/projects/{project_id}/review-runs/{review_run_id}"
            f"/workflow-executions/{workflow_execution_id}"
        )
        data = self._handle_response(response, 200)
        return WorkflowStatusInfo.from_response(data)

    def submit_decision(
        self,
        project_id: UUID,
        review_run_id: UUID,
        workflow_execution_id: UUID,
        submission_id: UUID,
        decision: str,
        comment: str | None = None,
    ) -> HumanDecisionInfo:
        body: dict[str, object] = {
            "submission_id": str(submission_id),
            "decision": decision,
        }
        if comment:
            body["comment"] = comment
        response = self._post(
            f"/projects/{project_id}/review-runs/{review_run_id}"
            f"/workflow-executions/{workflow_execution_id}/decisions",
            body=body,
        )
        data = self._handle_response(response, 200)
        return HumanDecisionInfo.from_response(data)
