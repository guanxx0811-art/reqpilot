"""ReqPilot API HTTP client。

只通过 HTTP 调用 apps/api，不直接访问数据库、Qdrant 或模型。
所有 project-scoped 请求必须携带实际 API 要求的 project_id。
"""

from __future__ import annotations

import json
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
    """UI 可安全展示的 API 错误。"""

    def __init__(
        self,
        http_status: int,
        safe_error_code: str | None = None,
        safe_message: str = "",
    ) -> None:
        self.http_status = http_status
        self.safe_error_code = safe_error_code
        self.safe_message = safe_message
        super().__init__(safe_message)


class ConnectionError(ApiError):
    """连接失败（DNS、refused、timeout 等）。"""

    def __init__(self, message: str = "无法连接到 API 服务") -> None:
        super().__init__(
            http_status=0,
            safe_error_code="CONNECTION_ERROR",
            safe_message=message,
        )


class UnexpectedResponse(ApiError):
    """响应结构不符合预期。"""

    def __init__(self, http_status: int = 0, detail: str = "API 返回了非预期的响应格式") -> None:
        super().__init__(
            http_status=http_status,
            safe_error_code="UNEXPECTED_RESPONSE",
            safe_message=detail,
        )


# ── UI DTO（与 API 响应结构一致）──


@dataclass(frozen=True, slots=True)
class ProjectInfo:
    id: UUID
    name: str
    description: str | None
    status: str
    created_at: str
    updated_at: str


@dataclass(frozen=True, slots=True)
class DocumentInfo:
    id: UUID
    project_id: UUID
    title: str
    description: str | None
    status: str
    created_at: str
    updated_at: str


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


@dataclass(frozen=True, slots=True)
class RetrievalResult:
    project_id: UUID
    original_query: str
    effective_query: str
    rewrite_applied: bool
    rerank_applied: bool
    degradations: tuple[str, ...]
    evidence: tuple[EvidenceInfo, ...]


@dataclass(frozen=True, slots=True)
class WorkflowStatusInfo:
    workflow_execution_id: UUID
    workflow_status: str
    review_run_status: str
    requires_human_review: bool
    decision_id: UUID | None = None
    safe_error_code: str | None = None


# ── API Client ──

_STATUS_ERROR_CODES: dict[int, str] = {
    404: "NOT_FOUND",
    409: "CONFLICT",
    422: "VALIDATION_ERROR",
    500: "INTERNAL_ERROR",
    503: "SERVICE_UNAVAILABLE",
}


class ReqPilotApiClient:
    """最小 HTTP API client，支持 transport 注入用于测试。"""

    def __init__(
        self,
        base_url: str | None = None,
        connect_timeout: float = DEFAULT_CONNECT_TIMEOUT,
        read_timeout: float = DEFAULT_READ_TIMEOUT,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        resolved = base_url or os.getenv("REQPILOT_API_BASE_URL", DEFAULT_API_BASE_URL)
        self._base_url = resolved.rstrip("/")  # type: ignore[union-attr]
        self._timeout = httpx.Timeout(connect_timeout, read=read_timeout)
        self._transport = transport

    def _client(self) -> httpx.Client:
        if self._transport is not None:
            return httpx.Client(transport=self._transport, timeout=self._timeout)
        return httpx.Client(timeout=self._timeout)

    # ── helpers ──

    @staticmethod
    def _parse_json(response: httpx.Response) -> Any:
        try:
            return response.json()
        except (json.JSONDecodeError, ValueError):
            raise UnexpectedResponse(
                http_status=response.status_code,
                detail="API 返回了非 JSON 响应",
            ) from None

    @staticmethod
    def _safe_error(response: httpx.Response, data: Any) -> ApiError:
        detail = ""
        if isinstance(data, dict):
            detail = str(data.get("detail", ""))
        return ApiError(
            http_status=response.status_code,
            safe_error_code=_STATUS_ERROR_CODES.get(response.status_code),
            safe_message=detail or f"请求失败（{response.status_code}）",
        )

    # ── Projects ──

    def list_projects(self) -> list[ProjectInfo]:
        """GET /projects"""
        try:
            with self._client() as client:
                response = client.get(f"{self._base_url}/projects")
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, OSError):
            raise ConnectionError() from None
        if response.status_code == 200:
            data = self._parse_json(response)
            if not isinstance(data, list):
                raise UnexpectedResponse(http_status=200)
            return [
                ProjectInfo(
                    id=UUID(item["id"]),
                    name=item["name"],
                    description=item.get("description"),
                    status=item["status"],
                    created_at=item["created_at"],
                    updated_at=item["updated_at"],
                )
                for item in data
            ]
        raise self._safe_error(response, self._parse_json(response))

    def create_project(self, name: str, description: str | None = None) -> ProjectInfo:
        """POST /projects"""
        body: dict[str, str] = {"name": name}
        if description:
            body["description"] = description
        try:
            with self._client() as client:
                response = client.post(f"{self._base_url}/projects", json=body)
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, OSError):
            raise ConnectionError() from None
        if response.status_code == 201:
            data = self._parse_json(response)
            if not isinstance(data, dict):
                raise UnexpectedResponse(http_status=201)
            return ProjectInfo(
                id=UUID(data["id"]),
                name=data["name"],
                description=data.get("description"),
                status=data["status"],
                created_at=data["created_at"],
                updated_at=data["updated_at"],
            )
        raise self._safe_error(response, self._parse_json(response))

    def get_project(self, project_id: UUID) -> ProjectInfo:
        """GET /projects/{project_id}"""
        try:
            with self._client() as client:
                response = client.get(f"{self._base_url}/projects/{project_id}")
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, OSError):
            raise ConnectionError() from None
        if response.status_code == 200:
            data = self._parse_json(response)
            if not isinstance(data, dict):
                raise UnexpectedResponse(http_status=200)
            return ProjectInfo(
                id=UUID(data["id"]),
                name=data["name"],
                description=data.get("description"),
                status=data["status"],
                created_at=data["created_at"],
                updated_at=data["updated_at"],
            )
        raise self._safe_error(response, self._parse_json(response))

    # ── Documents ──

    def list_documents(self, project_id: UUID) -> list[DocumentInfo]:
        """GET /projects/{project_id}/documents"""
        try:
            with self._client() as client:
                response = client.get(f"{self._base_url}/projects/{project_id}/documents")
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, OSError):
            raise ConnectionError() from None
        if response.status_code == 200:
            data = self._parse_json(response)
            if not isinstance(data, list):
                raise UnexpectedResponse(http_status=200)
            return [
                DocumentInfo(
                    id=UUID(item["id"]),
                    project_id=UUID(item["project_id"]),
                    title=item["title"],
                    description=item.get("description"),
                    status=item["status"],
                    created_at=item["created_at"],
                    updated_at=item["updated_at"],
                )
                for item in data
            ]
        raise self._safe_error(response, self._parse_json(response))

    def create_document(
        self, project_id: UUID, title: str, description: str | None = None
    ) -> DocumentInfo:
        """POST /projects/{project_id}/documents"""
        body: dict[str, str] = {"title": title}
        if description:
            body["description"] = description
        try:
            with self._client() as client:
                response = client.post(
                    f"{self._base_url}/projects/{project_id}/documents", json=body
                )
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, OSError):
            raise ConnectionError() from None
        if response.status_code == 201:
            data = self._parse_json(response)
            if not isinstance(data, dict):
                raise UnexpectedResponse(http_status=201)
            return DocumentInfo(
                id=UUID(data["id"]),
                project_id=UUID(data["project_id"]),
                title=data["title"],
                description=data.get("description"),
                status=data["status"],
                created_at=data["created_at"],
                updated_at=data["updated_at"],
            )
        raise self._safe_error(response, self._parse_json(response))

    def get_document(self, project_id: UUID, document_id: UUID) -> DocumentInfo:
        """GET /projects/{project_id}/documents/{document_id}"""
        try:
            with self._client() as client:
                response = client.get(
                    f"{self._base_url}/projects/{project_id}/documents/{document_id}"
                )
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, OSError):
            raise ConnectionError() from None
        if response.status_code == 200:
            data = self._parse_json(response)
            if not isinstance(data, dict):
                raise UnexpectedResponse(http_status=200)
            return DocumentInfo(
                id=UUID(data["id"]),
                project_id=UUID(data["project_id"]),
                title=data["title"],
                description=data.get("description"),
                status=data["status"],
                created_at=data["created_at"],
                updated_at=data["updated_at"],
            )
        raise self._safe_error(response, self._parse_json(response))

    def delete_document(self, project_id: UUID, document_id: UUID) -> None:
        """DELETE /projects/{project_id}/documents/{document_id}"""
        try:
            with self._client() as client:
                response = client.delete(
                    f"{self._base_url}/projects/{project_id}/documents/{document_id}"
                )
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, OSError):
            raise ConnectionError() from None
        if response.status_code == 204:
            return
        raise self._safe_error(response, self._parse_json(response))

    # ── Document Versions ──

    def list_versions(self, project_id: UUID, document_id: UUID) -> list[DocumentVersionInfo]:
        """GET /projects/{project_id}/documents/{document_id}/versions"""
        try:
            with self._client() as client:
                response = client.get(
                    f"{self._base_url}/projects/{project_id}/documents/{document_id}/versions"
                )
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, OSError):
            raise ConnectionError() from None
        if response.status_code == 200:
            data = self._parse_json(response)
            if not isinstance(data, list):
                raise UnexpectedResponse(http_status=200)
            return [
                DocumentVersionInfo(
                    id=UUID(item["id"]),
                    project_id=UUID(item["project_id"]),
                    document_id=UUID(item["document_id"]),
                    version_number=item["version_number"],
                    filename=item.get("filename"),
                    document_type=item["document_type"],
                    source_kind=item["source_kind"],
                    document_date=item.get("document_date"),
                    content_hash=item.get("content_hash"),
                    storage_path=item.get("storage_path"),
                    parse_status=item["parse_status"],
                    created_at=item["created_at"],
                )
                for item in data
            ]
        raise self._safe_error(response, self._parse_json(response))

    def create_version(
        self,
        project_id: UUID,
        document_id: UUID,
        document_type: str,
        source_kind: str,
        filename: str | None = None,
        document_date: str | None = None,
    ) -> DocumentVersionInfo:
        """POST /projects/{project_id}/documents/{document_id}/versions"""
        body: dict[str, str | None] = {
            "document_type": document_type,
            "source_kind": source_kind,
        }
        if filename:
            body["filename"] = filename
        if document_date:
            body["document_date"] = document_date
        try:
            with self._client() as client:
                response = client.post(
                    f"{self._base_url}/projects/{project_id}/documents/{document_id}/versions",
                    json=body,
                )
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, OSError):
            raise ConnectionError() from None
        if response.status_code == 201:
            data = self._parse_json(response)
            if not isinstance(data, dict):
                raise UnexpectedResponse(http_status=201)
            return DocumentVersionInfo(
                id=UUID(data["id"]),
                project_id=UUID(data["project_id"]),
                document_id=UUID(data["document_id"]),
                version_number=data["version_number"],
                filename=data.get("filename"),
                document_type=data["document_type"],
                source_kind=data["source_kind"],
                document_date=data.get("document_date"),
                content_hash=data.get("content_hash"),
                storage_path=data.get("storage_path"),
                parse_status=data["parse_status"],
                created_at=data["created_at"],
            )
        raise self._safe_error(response, self._parse_json(response))

    def get_version(
        self, project_id: UUID, document_id: UUID, version_id: UUID
    ) -> DocumentVersionInfo:
        """GET /projects/{project_id}/documents/{document_id}/versions/{version_id}"""
        try:
            with self._client() as client:
                response = client.get(
                    f"{self._base_url}/projects/{project_id}/documents/{document_id}/versions/{version_id}"
                )
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, OSError):
            raise ConnectionError() from None
        if response.status_code == 200:
            data = self._parse_json(response)
            if not isinstance(data, dict):
                raise UnexpectedResponse(http_status=200)
            return DocumentVersionInfo(
                id=UUID(data["id"]),
                project_id=UUID(data["project_id"]),
                document_id=UUID(data["document_id"]),
                version_number=data["version_number"],
                filename=data.get("filename"),
                document_type=data["document_type"],
                source_kind=data["source_kind"],
                document_date=data.get("document_date"),
                content_hash=data.get("content_hash"),
                storage_path=data.get("storage_path"),
                parse_status=data["parse_status"],
                created_at=data["created_at"],
            )
        raise self._safe_error(response, self._parse_json(response))

    # ── Upload / Paste / Retry ──

    def upload_version(
        self, project_id: UUID, document_id: UUID, filename: str, data: bytes
    ) -> IngestionVersionInfo:
        """POST .../versions/upload"""
        try:
            with self._client() as client:
                response = client.post(
                    f"{self._base_url}/projects/{project_id}/documents/{document_id}/versions/upload",
                    files={"file": (filename, data)},
                )
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, OSError):
            raise ConnectionError() from None
        if response.status_code == 202:
            resp_data = self._parse_json(response)
            if not isinstance(resp_data, dict):
                raise UnexpectedResponse(http_status=202)
            return IngestionVersionInfo(
                id=UUID(resp_data["id"]),
                project_id=UUID(resp_data["project_id"]),
                document_id=UUID(resp_data["document_id"]),
                version_number=resp_data["version_number"],
                filename=resp_data.get("filename"),
                document_type=resp_data["document_type"],
                source_kind=resp_data["source_kind"],
                content_hash=resp_data.get("content_hash"),
                storage_path=resp_data.get("storage_path"),
                parse_status=resp_data["parse_status"],
                index_status=resp_data["index_status"],
                created_at=resp_data["created_at"],
            )
        raise self._safe_error(response, self._parse_json(response))

    def paste_version(self, project_id: UUID, document_id: UUID, text: str) -> IngestionVersionInfo:
        """POST .../versions/paste"""
        try:
            with self._client() as client:
                response = client.post(
                    f"{self._base_url}/projects/{project_id}/documents/{document_id}/versions/paste",
                    json={"text": text},
                )
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, OSError):
            raise ConnectionError() from None
        if response.status_code == 202:
            resp_data = self._parse_json(response)
            if not isinstance(resp_data, dict):
                raise UnexpectedResponse(http_status=202)
            return IngestionVersionInfo(
                id=UUID(resp_data["id"]),
                project_id=UUID(resp_data["project_id"]),
                document_id=UUID(resp_data["document_id"]),
                version_number=resp_data["version_number"],
                filename=resp_data.get("filename"),
                document_type=resp_data["document_type"],
                source_kind=resp_data["source_kind"],
                content_hash=resp_data.get("content_hash"),
                storage_path=resp_data.get("storage_path"),
                parse_status=resp_data["parse_status"],
                index_status=resp_data["index_status"],
                created_at=resp_data["created_at"],
            )
        raise self._safe_error(response, self._parse_json(response))

    def retry_index(
        self, project_id: UUID, document_id: UUID, version_id: UUID
    ) -> IngestionVersionInfo:
        """POST .../versions/{version_id}/retry-index"""
        try:
            with self._client() as client:
                response = client.post(
                    f"{self._base_url}/projects/{project_id}/documents/{document_id}/versions/{version_id}/retry-index",
                )
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, OSError):
            raise ConnectionError() from None
        if response.status_code == 202:
            resp_data = self._parse_json(response)
            if not isinstance(resp_data, dict):
                raise UnexpectedResponse(http_status=202)
            return IngestionVersionInfo(
                id=UUID(resp_data["id"]),
                project_id=UUID(resp_data["project_id"]),
                document_id=UUID(resp_data["document_id"]),
                version_number=resp_data["version_number"],
                filename=resp_data.get("filename"),
                document_type=resp_data["document_type"],
                source_kind=resp_data["source_kind"],
                content_hash=resp_data.get("content_hash"),
                storage_path=resp_data.get("storage_path"),
                parse_status=resp_data["parse_status"],
                index_status=resp_data["index_status"],
                created_at=resp_data["created_at"],
            )
        raise self._safe_error(response, self._parse_json(response))

    # ── Retrieval ──

    def search_evidence(self, project_id: UUID, query: str, limit: int = 10) -> RetrievalResult:
        """POST /projects/{project_id}/retrieval/search"""
        try:
            with self._client() as client:
                response = client.post(
                    f"{self._base_url}/projects/{project_id}/retrieval/search",
                    json={"query": query, "limit": limit},
                )
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, OSError):
            raise ConnectionError() from None
        if response.status_code == 200:
            data = self._parse_json(response)
            if not isinstance(data, dict):
                raise UnexpectedResponse(http_status=200)
            evidence_items = data.get("evidence", [])
            return RetrievalResult(
                project_id=UUID(data["project_id"]),
                original_query=data["original_query"],
                effective_query=data["effective_query"],
                rewrite_applied=data["rewrite_applied"],
                rerank_applied=data["rerank_applied"],
                degradations=tuple(data.get("degradations", [])),
                evidence=tuple(
                    EvidenceInfo(
                        rank=item["rank"],
                        reference=item["reference"],
                        text=item["text"],
                        chunk_id=UUID(item["chunk_id"]),
                        document_id=UUID(item["document_id"]),
                        document_version_id=UUID(item["document_version_id"]),
                        source_type=item["source_type"],
                        chunk_index=item["chunk_index"],
                        page_number=item.get("page_number"),
                        slide_number=item.get("slide_number"),
                        sheet_name=item.get("sheet_name"),
                        cell_range=item.get("cell_range"),
                        heading_path=tuple(item.get("heading_path", [])),
                        score=item["score"],
                        score_type=item["score_type"],
                    )
                    for item in evidence_items
                ),
            )
        raise self._safe_error(response, self._parse_json(response))

    # ── Workflow Status ──

    def get_workflow_status(
        self, project_id: UUID, review_run_id: UUID, workflow_execution_id: UUID
    ) -> WorkflowStatusInfo:
        """GET /projects/{pid}/review-runs/{rid}/workflow-executions/{wid}"""
        try:
            with self._client() as client:
                response = client.get(
                    f"{self._base_url}/projects/{project_id}/review-runs/{review_run_id}"
                    f"/workflow-executions/{workflow_execution_id}"
                )
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, OSError):
            raise ConnectionError() from None
        if response.status_code == 200:
            data = self._parse_json(response)
            if not isinstance(data, dict):
                raise UnexpectedResponse(http_status=200)
            return WorkflowStatusInfo(
                workflow_execution_id=UUID(data["workflow_execution_id"]),
                workflow_status=data["workflow_status"],
                review_run_status=data["review_run_status"],
                requires_human_review=data["requires_human_review"],
                decision_id=UUID(data["decision_id"]) if data.get("decision_id") else None,
                safe_error_code=data.get("safe_error_code"),
            )
        raise self._safe_error(response, self._parse_json(response))
