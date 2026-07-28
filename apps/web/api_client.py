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


# ── Safe error messages by HTTP status ──

_SAFE_STATUS_MESSAGES: dict[int, str] = {
    404: "未找到请求的资源",
    409: "操作冲突，请刷新后重试",
    422: "输入数据不合法",
    500: "服务内部错误，请稍后重试",
    503: "服务暂不可用，请稍后重试",
}


# ── Strict field parsing helpers ──


def _require_dict(data: object) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise UnexpectedResponse()
    return data


def _require_list(data: object) -> list[Any]:
    if not isinstance(data, list):
        raise UnexpectedResponse()
    return data


def _require_str(value: object, field: str) -> str:
    if not isinstance(value, str) or isinstance(value, bool):
        raise UnexpectedResponse()
    return value


def _require_opt_str(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise UnexpectedResponse()
    if isinstance(value, str):
        return value
    raise UnexpectedResponse()


def _require_int(value: object, field: str) -> int:
    if isinstance(value, bool):
        raise UnexpectedResponse()
    if isinstance(value, int):
        return value
    raise UnexpectedResponse()


def _require_uuid(value: object) -> UUID:
    if not isinstance(value, str) or isinstance(value, bool):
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
            name=_require_str(d.get("name"), "name"),
            description=_require_opt_str(d.get("description")),
            status=_require_str(d.get("status"), "status"),
            created_at=_require_str(d.get("created_at"), "created_at"),
            updated_at=_require_str(d.get("updated_at"), "updated_at"),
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
            title=_require_str(d.get("title"), "title"),
            description=_require_opt_str(d.get("description")),
            status=_require_str(d.get("status"), "status"),
            created_at=_require_str(d.get("created_at"), "created_at"),
            updated_at=_require_str(d.get("updated_at"), "updated_at"),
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
            version_number=_require_int(d.get("version_number"), "version_number"),
            filename=_require_opt_str(d.get("filename")),
            document_type=_require_str(d.get("document_type"), "document_type"),
            source_kind=_require_str(d.get("source_kind"), "source_kind"),
            document_date=_require_opt_str(d.get("document_date")),
            content_hash=_require_opt_str(d.get("content_hash")),
            storage_path=_require_opt_str(d.get("storage_path")),
            parse_status=_require_str(d.get("parse_status"), "parse_status"),
            created_at=_require_str(d.get("created_at"), "created_at"),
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
            version_number=_require_int(d.get("version_number"), "version_number"),
            filename=_require_opt_str(d.get("filename")),
            document_type=_require_str(d.get("document_type"), "document_type"),
            source_kind=_require_str(d.get("source_kind"), "source_kind"),
            content_hash=_require_opt_str(d.get("content_hash")),
            storage_path=_require_opt_str(d.get("storage_path")),
            parse_status=_require_str(d.get("parse_status"), "parse_status"),
            index_status=_require_str(d.get("index_status"), "index_status"),
            created_at=_require_str(d.get("created_at"), "created_at"),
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
        # 可记录调用用于测试
        self.call_log: list[tuple[str, dict[str, object]]] = []

    def _client(self) -> httpx.Client:
        if self._transport is not None:
            return httpx.Client(transport=self._transport, timeout=self._timeout)
        return httpx.Client(timeout=self._timeout)

    def _log_call(self, method: str, **kwargs: object) -> None:
        self.call_log.append((method, kwargs))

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
                    response.status_code, "API 返回了非预期响应，请稍后重试"
                ),
            ) from None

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
        self._log_call("list_projects")
        response = self._get("/projects")
        if response.status_code == 200:
            items = _require_list(self._parse_json(response))
            return [ProjectInfo.from_response(item) for item in items]
        raise self._safe_error(response.status_code)

    def create_project(self, name: str, description: str | None = None) -> ProjectInfo:
        body: dict[str, object] = {"name": name}
        if description:
            body["description"] = description
        self._log_call("create_project", name=name, description=description)
        response = self._post("/projects", body)
        if response.status_code == 201:
            return ProjectInfo.from_response(self._parse_json(response))
        raise self._safe_error(response.status_code)

    # ── Documents ──

    def list_documents(self, project_id: UUID) -> list[DocumentInfo]:
        self._log_call("list_documents", project_id=str(project_id))
        response = self._get(f"/projects/{project_id}/documents")
        if response.status_code == 200:
            items = _require_list(self._parse_json(response))
            return [DocumentInfo.from_response(item) for item in items]
        raise self._safe_error(response.status_code)

    def create_document(
        self, project_id: UUID, title: str, description: str | None = None
    ) -> DocumentInfo:
        body: dict[str, object] = {"title": title}
        if description:
            body["description"] = description
        self._log_call("create_document", project_id=str(project_id), title=title)
        response = self._post(f"/projects/{project_id}/documents", body)
        if response.status_code == 201:
            return DocumentInfo.from_response(self._parse_json(response))
        raise self._safe_error(response.status_code)

    # ── Document Versions ──

    def list_versions(self, project_id: UUID, document_id: UUID) -> list[DocumentVersionInfo]:
        self._log_call("list_versions", project_id=str(project_id), document_id=str(document_id))
        response = self._get(f"/projects/{project_id}/documents/{document_id}/versions")
        if response.status_code == 200:
            items = _require_list(self._parse_json(response))
            return [DocumentVersionInfo.from_response(item) for item in items]
        raise self._safe_error(response.status_code)

    # ── Upload / Paste ──

    def upload_version(
        self, project_id: UUID, document_id: UUID, filename: str, data: bytes
    ) -> IngestionVersionInfo:
        self._log_call(
            "upload_version",
            project_id=str(project_id),
            document_id=str(document_id),
            filename=filename,
        )
        response = self._post(
            f"/projects/{project_id}/documents/{document_id}/versions/upload",
            files={"file": (filename, data)},
        )
        if response.status_code == 202:
            return IngestionVersionInfo.from_response(self._parse_json(response))
        raise self._safe_error(response.status_code)

    def paste_version(self, project_id: UUID, document_id: UUID, text: str) -> IngestionVersionInfo:
        self._log_call("paste_version", project_id=str(project_id), document_id=str(document_id))
        response = self._post(
            f"/projects/{project_id}/documents/{document_id}/versions/paste",
            body={"text": text},
        )
        if response.status_code == 202:
            return IngestionVersionInfo.from_response(self._parse_json(response))
        raise self._safe_error(response.status_code)
