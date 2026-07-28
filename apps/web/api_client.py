"""ReqPilot API HTTP client。

只通过 HTTP 调用 apps/api，不直接访问数据库、Qdrant 或模型。
所有 project-scoped 请求必须携带实际 API 要求的 project_id。
"""

from __future__ import annotations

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
    """UI 可安全展示的 API 错误。

    不包含原始 response body、traceback 或内部异常信息。
    """

    def __init__(
        self,
        http_status: int,
        safe_message: str = "",
    ) -> None:
        self.http_status = http_status
        self.safe_message = safe_message
        super().__init__(safe_message)


class ConnectionError(ApiError):
    """连接失败（DNS、refused、timeout 等）。"""

    def __init__(self, message: str = "无法连接到 API 服务，请确认服务已启动") -> None:
        super().__init__(http_status=0, safe_message=message)


class UnexpectedResponse(ApiError):
    """响应结构不符合预期。"""

    def __init__(self, message: str = "API 返回了非预期的响应格式") -> None:
        super().__init__(http_status=0, safe_message=message)


# ── Safe error messages by HTTP status ──

_SAFE_STATUS_MESSAGES: dict[int, str] = {
    404: "未找到请求的资源",
    409: "操作冲突，请刷新后重试",
    422: "输入数据不合法",
    500: "服务内部错误，请稍后重试",
    503: "服务暂不可用，请稍后重试",
}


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
    """上传/粘贴即时响应 DTO——202 响应包含 index_status。"""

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


# ── Component DTO（仅用于 Evidence Card / Workflow Status 组件测试）──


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
class WorkflowStatusInfo:
    workflow_execution_id: UUID
    workflow_status: str
    review_run_status: str
    requires_human_review: bool
    decision_id: UUID | None = None
    safe_error_code: str | None = None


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
    def _safe_error(http_status: int) -> ApiError:
        msg = _SAFE_STATUS_MESSAGES.get(http_status, f"请求失败（{http_status}）")
        return ApiError(http_status=http_status, safe_message=msg)

    @staticmethod
    def _parse_json(response: httpx.Response) -> Any:
        ct = response.headers.get("content-type", "")
        if "application/json" not in ct and response.status_code >= 400:
            raise ApiError(
                http_status=response.status_code,
                safe_message=_SAFE_STATUS_MESSAGES.get(
                    response.status_code, f"请求失败（{response.status_code}）"
                ),
            )
        try:
            return response.json()
        except Exception:
            raise ApiError(
                http_status=response.status_code,
                safe_message=_SAFE_STATUS_MESSAGES.get(
                    response.status_code, "API 返回了非预期的响应格式"
                ),
            ) from None

    @staticmethod
    def _parse_uuid(value: object) -> UUID:
        if not isinstance(value, str):
            raise UnexpectedResponse("API 响应字段类型错误")
        try:
            return UUID(value)
        except (ValueError, AttributeError):
            raise UnexpectedResponse("API 响应字段类型错误") from None

    # ── Projects ──

    def list_projects(self) -> list[ProjectInfo]:
        """GET /projects"""
        try:
            with self._client() as c:
                response = c.get(f"{self._base_url}/projects")
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, OSError):
            raise ConnectionError() from None
        if response.status_code == 200:
            data = self._parse_json(response)
            if not isinstance(data, list):
                raise UnexpectedResponse()
            result: list[ProjectInfo] = []
            for item in data:
                if not isinstance(item, dict):
                    raise UnexpectedResponse()
                try:
                    result.append(
                        ProjectInfo(
                            id=self._parse_uuid(item.get("id")),
                            name=str(item.get("name", "")),
                            description=item.get("description"),
                            status=str(item.get("status", "")),
                            created_at=str(item.get("created_at", "")),
                            updated_at=str(item.get("updated_at", "")),
                        )
                    )
                except (KeyError, TypeError):
                    raise UnexpectedResponse() from None
            return result
        raise self._safe_error(response.status_code)

    def create_project(self, name: str, description: str | None = None) -> ProjectInfo:
        """POST /projects"""
        body: dict[str, str] = {"name": name}
        if description:
            body["description"] = description
        try:
            with self._client() as c:
                response = c.post(f"{self._base_url}/projects", json=body)
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, OSError):
            raise ConnectionError() from None
        if response.status_code == 201:
            data = self._parse_json(response)
            if not isinstance(data, dict):
                raise UnexpectedResponse()
            try:
                return ProjectInfo(
                    id=self._parse_uuid(data.get("id")),
                    name=str(data.get("name", "")),
                    description=data.get("description"),
                    status=str(data.get("status", "")),
                    created_at=str(data.get("created_at", "")),
                    updated_at=str(data.get("updated_at", "")),
                )
            except (KeyError, TypeError):
                raise UnexpectedResponse() from None
        raise self._safe_error(response.status_code)

    # ── Documents ──

    def list_documents(self, project_id: UUID) -> list[DocumentInfo]:
        """GET /projects/{project_id}/documents"""
        try:
            with self._client() as c:
                response = c.get(f"{self._base_url}/projects/{project_id}/documents")
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, OSError):
            raise ConnectionError() from None
        if response.status_code == 200:
            data = self._parse_json(response)
            if not isinstance(data, list):
                raise UnexpectedResponse()
            result: list[DocumentInfo] = []
            for item in data:
                if not isinstance(item, dict):
                    raise UnexpectedResponse()
                try:
                    result.append(
                        DocumentInfo(
                            id=self._parse_uuid(item.get("id")),
                            project_id=self._parse_uuid(item.get("project_id")),
                            title=str(item.get("title", "")),
                            description=item.get("description"),
                            status=str(item.get("status", "")),
                            created_at=str(item.get("created_at", "")),
                            updated_at=str(item.get("updated_at", "")),
                        )
                    )
                except (KeyError, TypeError):
                    raise UnexpectedResponse() from None
            return result
        raise self._safe_error(response.status_code)

    def create_document(
        self, project_id: UUID, title: str, description: str | None = None
    ) -> DocumentInfo:
        """POST /projects/{project_id}/documents"""
        body: dict[str, str] = {"title": title}
        if description:
            body["description"] = description
        try:
            with self._client() as c:
                response = c.post(f"{self._base_url}/projects/{project_id}/documents", json=body)
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, OSError):
            raise ConnectionError() from None
        if response.status_code == 201:
            data = self._parse_json(response)
            if not isinstance(data, dict):
                raise UnexpectedResponse()
            try:
                return DocumentInfo(
                    id=self._parse_uuid(data.get("id")),
                    project_id=self._parse_uuid(data.get("project_id")),
                    title=str(data.get("title", "")),
                    description=data.get("description"),
                    status=str(data.get("status", "")),
                    created_at=str(data.get("created_at", "")),
                    updated_at=str(data.get("updated_at", "")),
                )
            except (KeyError, TypeError):
                raise UnexpectedResponse() from None
        raise self._safe_error(response.status_code)

    # ── Document Versions ──

    def list_versions(self, project_id: UUID, document_id: UUID) -> list[DocumentVersionInfo]:
        """GET .../versions。注意：不包含 index_status。"""
        try:
            with self._client() as c:
                response = c.get(
                    f"{self._base_url}/projects/{project_id}/documents/{document_id}/versions"
                )
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, OSError):
            raise ConnectionError() from None
        if response.status_code == 200:
            data = self._parse_json(response)
            if not isinstance(data, list):
                raise UnexpectedResponse()
            result: list[DocumentVersionInfo] = []
            for item in data:
                if not isinstance(item, dict):
                    raise UnexpectedResponse()
                try:
                    result.append(
                        DocumentVersionInfo(
                            id=self._parse_uuid(item.get("id")),
                            project_id=self._parse_uuid(item.get("project_id")),
                            document_id=self._parse_uuid(item.get("document_id")),
                            version_number=int(item.get("version_number", 0)),
                            filename=item.get("filename"),
                            document_type=str(item.get("document_type", "")),
                            source_kind=str(item.get("source_kind", "")),
                            document_date=item.get("document_date"),
                            content_hash=item.get("content_hash"),
                            storage_path=item.get("storage_path"),
                            parse_status=str(item.get("parse_status", "")),
                            created_at=str(item.get("created_at", "")),
                        )
                    )
                except (KeyError, TypeError, ValueError):
                    raise UnexpectedResponse() from None
            return result
        raise self._safe_error(response.status_code)

    # ── Upload / Paste ──

    def upload_version(
        self, project_id: UUID, document_id: UUID, filename: str, data: bytes
    ) -> IngestionVersionInfo:
        """POST .../versions/upload → 202"""
        try:
            with self._client() as c:
                response = c.post(
                    f"{self._base_url}/projects/{project_id}/documents/{document_id}/versions/upload",
                    files={"file": (filename, data)},
                )
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, OSError):
            raise ConnectionError() from None
        if response.status_code == 202:
            data = self._parse_json(response)
            if not isinstance(data, dict):
                raise UnexpectedResponse()
            try:
                return IngestionVersionInfo(
                    id=self._parse_uuid(data.get("id")),
                    project_id=self._parse_uuid(data.get("project_id")),
                    document_id=self._parse_uuid(data.get("document_id")),
                    version_number=int(data.get("version_number", 0)),
                    filename=data.get("filename"),
                    document_type=str(data.get("document_type", "")),
                    source_kind=str(data.get("source_kind", "")),
                    content_hash=data.get("content_hash"),
                    storage_path=data.get("storage_path"),
                    parse_status=str(data.get("parse_status", "")),
                    index_status=str(data.get("index_status", "")),
                    created_at=str(data.get("created_at", "")),
                )
            except (KeyError, TypeError, ValueError):
                raise UnexpectedResponse() from None
        raise self._safe_error(response.status_code)

    def paste_version(self, project_id: UUID, document_id: UUID, text: str) -> IngestionVersionInfo:
        """POST .../versions/paste → 202"""
        try:
            with self._client() as c:
                response = c.post(
                    f"{self._base_url}/projects/{project_id}/documents/{document_id}/versions/paste",
                    json={"text": text},
                )
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, OSError):
            raise ConnectionError() from None
        if response.status_code == 202:
            data = self._parse_json(response)
            if not isinstance(data, dict):
                raise UnexpectedResponse()
            try:
                return IngestionVersionInfo(
                    id=self._parse_uuid(data.get("id")),
                    project_id=self._parse_uuid(data.get("project_id")),
                    document_id=self._parse_uuid(data.get("document_id")),
                    version_number=int(data.get("version_number", 0)),
                    filename=data.get("filename"),
                    document_type=str(data.get("document_type", "")),
                    source_kind=str(data.get("source_kind", "")),
                    content_hash=data.get("content_hash"),
                    storage_path=data.get("storage_path"),
                    parse_status=str(data.get("parse_status", "")),
                    index_status=str(data.get("index_status", "")),
                    created_at=str(data.get("created_at", "")),
                )
            except (KeyError, TypeError, ValueError):
                raise UnexpectedResponse() from None
        raise self._safe_error(response.status_code)
