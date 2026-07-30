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
DEFAULT_CONNECT_TIMEOUT = 2.0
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
    goal: str | None
    tags: tuple[str, ...]
    status: str
    created_at: str
    updated_at: str

    @classmethod
    def from_response(cls, item: object) -> ProjectInfo:
        d = _require_dict(item)
        tags_raw = d.get("tags")
        if not isinstance(tags_raw, list):
            raise UnexpectedResponse()
        tags: tuple[str, ...] = tuple(_require_str(t) for t in tags_raw)
        return cls(
            id=_require_uuid(d.get("id")),
            name=_require_str(d.get("name")),
            description=_require_opt_str(d.get("description")),
            goal=_require_opt_str(d.get("goal")),
            tags=tags,
            status=_require_str(d.get("status")),
            created_at=_require_str(d.get("created_at")),
            updated_at=_require_str(d.get("updated_at")),
        )


@dataclass(frozen=True, slots=True)
class ProjectOverviewInfo:
    id: UUID
    name: str
    description: str | None
    goal: str | None
    tags: tuple[str, ...]
    status: str
    created_at: str
    updated_at: str
    document_count: int
    requirement_count: int
    pending_review_count: int
    confirmed_requirement_count: int

    @classmethod
    def from_response(cls, item: object) -> ProjectOverviewInfo:
        d = _require_dict(item)
        tags_raw = d.get("tags")
        if not isinstance(tags_raw, list):
            raise UnexpectedResponse()
        tags: tuple[str, ...] = tuple(_require_str(t) for t in tags_raw)
        return cls(
            id=_require_uuid(d.get("id")),
            name=_require_str(d.get("name")),
            description=_require_opt_str(d.get("description")),
            goal=_require_opt_str(d.get("goal")),
            tags=tags,
            status=_require_str(d.get("status")),
            created_at=_require_str(d.get("created_at")),
            updated_at=_require_str(d.get("updated_at")),
            document_count=_require_int(d.get("document_count")),
            requirement_count=_require_int(d.get("requirement_count")),
            pending_review_count=_require_int(d.get("pending_review_count")),
            confirmed_requirement_count=_require_int(d.get("confirmed_requirement_count")),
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


def _require_float(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise UnexpectedResponse()
    return float(value)


def _require_opt_float(value: object) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise UnexpectedResponse()
    return float(value)


def _require_opt_int(value: object) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise UnexpectedResponse()
    return value


def _require_opt_uuid(value: object) -> UUID | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, str):
        raise UnexpectedResponse()
    try:
        return UUID(value)
    except (ValueError, AttributeError):
        raise UnexpectedResponse() from None


def _require_str_tuple(value: object) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise UnexpectedResponse()
    return tuple(_require_str(item) for item in value)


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

    def _patch(self, path: str, body: dict[str, object] | None = None) -> httpx.Response:
        try:
            with self._client() as c:
                return c.patch(f"{self._base_url}{path}", json=body)
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, OSError):
            raise ConnectionError() from None

    # ── Projects ──

    def list_projects(self) -> list[ProjectInfo]:
        response = self._get("/projects")
        items = self._parse_list_response(response, 200)
        return [ProjectInfo.from_response(item) for item in items]

    def list_project_overviews(self) -> list[ProjectOverviewInfo]:
        response = self._get("/projects/overview")
        items = self._parse_list_response(response, 200)
        return [ProjectOverviewInfo.from_response(item) for item in items]

    def get_project(self, project_id: UUID) -> ProjectInfo:
        response = self._get(f"/projects/{project_id}")
        data = self._handle_response(response, 200)
        return ProjectInfo.from_response(data)

    def create_project(
        self,
        name: str,
        description: str | None = None,
        goal: str | None = None,
        tags: list[str] | None = None,
        status: str | None = None,
    ) -> ProjectInfo:
        body: dict[str, object] = {"name": name}
        if description:
            body["description"] = description
        if goal:
            body["goal"] = goal
        if tags:
            body["tags"] = tags
        if status:
            body["status"] = status
        response = self._post("/projects", body)
        data = self._handle_response(response, 201)
        return ProjectInfo.from_response(data)

    def update_project(
        self,
        project_id: UUID,
        *,
        name: str | None = None,
        description: str | None = None,
        goal: str | None = None,
        tags: list[str] | None = None,
        status: str | None = None,
    ) -> ProjectInfo:
        body: dict[str, object] = {}
        if name is not None:
            body["name"] = name
        if description is not None:
            body["description"] = description
        if goal is not None:
            body["goal"] = goal
        if tags is not None:
            body["tags"] = tags
        if status is not None:
            body["status"] = status
        response = self._patch(f"/projects/{project_id}", body)
        data = self._handle_response(response, 200)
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

    # ── Review Runs ──

    def list_review_runs(self, project_id: UUID) -> list[ReviewRunSummaryInfo]:
        response = self._get(f"/projects/{project_id}/review-runs")
        items = self._parse_list_response(response, 200)
        return [ReviewRunSummaryInfo.from_response(item) for item in items]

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

    # ── Work Orders ──

    def create_work_order(
        self,
        project_id: UUID,
        name: str,
        original_requirement: str,
        user_business_version: str | None = None,
        background: str | None = None,
        ai_review_goal: str | None = None,
    ) -> WorkOrderInfo:
        body: dict[str, object] = {"name": name, "original_requirement": original_requirement}
        if user_business_version:
            body["user_business_version"] = user_business_version
        if background:
            body["background"] = background
        if ai_review_goal:
            body["ai_review_goal"] = ai_review_goal
        response = self._post(f"/projects/{project_id}/work-orders", body)
        data = self._handle_response(response, 201)
        return WorkOrderInfo.from_response(data)

    def list_work_orders(self, project_id: UUID) -> list[WorkOrderFamilyGroup]:
        response = self._get(f"/projects/{project_id}/work-orders")
        items = self._parse_list_response(response, 200)
        return [WorkOrderFamilyGroup.from_response(item) for item in items]

    def get_work_order(self, project_id: UUID, work_order_id: UUID) -> WorkOrderInfo:
        response = self._get(f"/projects/{project_id}/work-orders/{work_order_id}")
        data = self._handle_response(response, 200)
        return WorkOrderInfo.from_response(data)

    def save_document_preparation(
        self,
        project_id: UUID,
        work_order_id: UUID,
        name: str | None = None,
        original_requirement: str | None = None,
        user_business_version: str | None = None,
        background: str | None = None,
        ai_review_goal: str | None = None,
        document_versions: list[dict[str, str]] | None = None,
    ) -> WorkOrderInfo:
        body: dict[str, object] = {}
        if name is not None:
            body["name"] = name
        if original_requirement is not None:
            body["original_requirement"] = original_requirement
        if user_business_version is not None:
            body["user_business_version"] = user_business_version
        if background is not None:
            body["background"] = background
        if ai_review_goal is not None:
            body["ai_review_goal"] = ai_review_goal
        if document_versions is not None:
            body["document_versions"] = [
                {"document_id": e["document_id"], "document_version_id": e["document_version_id"]}
                for e in document_versions
            ]
        response = self._patch(f"/projects/{project_id}/work-orders/{work_order_id}", body)
        data = self._handle_response(response, 200)
        return WorkOrderInfo.from_response(data)

    def start_ai_review(self, project_id: UUID, work_order_id: UUID) -> AIReviewStartInfo:
        response = self._post(f"/projects/{project_id}/work-orders/{work_order_id}/ai-reviews")
        data = self._handle_response(response, 201)
        return AIReviewStartInfo.from_response(data)

    def list_ai_reviews(self, project_id: UUID, work_order_id: UUID) -> list[AIReviewInfo]:
        response = self._get(f"/projects/{project_id}/work-orders/{work_order_id}/ai-reviews")
        items = self._parse_list_response(response, 200)
        return [AIReviewInfo.from_response(item) for item in items]

    def get_ai_review_detail(
        self, project_id: UUID, work_order_id: UUID, review_run_id: UUID
    ) -> AIReviewDetail:
        response = self._get(
            f"/projects/{project_id}/work-orders/{work_order_id}/ai-reviews/{review_run_id}"
        )
        data = self._handle_response(response, 200)
        return AIReviewDetail.from_response(data)

    def update_ai_results(
        self,
        project_id: UUID,
        work_order_id: UUID,
        review_run_id: UUID,
        requirements: list[dict[str, object]],
    ) -> None:
        response = self._patch(
            f"/projects/{project_id}/work-orders/{work_order_id}"
            f"/ai-reviews/{review_run_id}/results",
            body={"requirements": requirements},
        )
        self._handle_response(response, 200)

    def select_review_run(
        self, project_id: UUID, work_order_id: UUID, review_run_id: UUID
    ) -> WorkOrderInfo:
        response = self._post(
            f"/projects/{project_id}/work-orders/{work_order_id}/ai-reviews/{review_run_id}/select"
        )
        data = self._handle_response(response, 200)
        return WorkOrderInfo.from_response(data)

    def submit_for_human_review(self, project_id: UUID, work_order_id: UUID) -> WorkOrderInfo:
        response = self._post(
            f"/projects/{project_id}/work-orders/{work_order_id}/submit-human-review"
        )
        data = self._handle_response(response, 200)
        return WorkOrderInfo.from_response(data)

    def get_work_order_document_versions(
        self, project_id: UUID, work_order_id: UUID
    ) -> list[dict[str, object]]:
        response = self._get(
            f"/projects/{project_id}/work-orders/{work_order_id}/document-versions"
        )
        items = self._parse_list_response(response, 200)
        result: list[dict[str, object]] = []
        for item in items:
            d = _require_dict(item)
            result.append(
                {
                    "document_id": str(_require_str(d.get("document_id"))),
                    "document_version_id": str(_require_str(d.get("document_version_id"))),
                    "filename": _require_opt_str(d.get("filename")),
                    "document_type": _require_opt_str(d.get("document_type")),
                    "version_number": _require_opt_int(d.get("version_number")),
                }
            )
        return result

    # ── Requirements ──

    def list_requirements(
        self,
        project_id: UUID,
        requirement_type: str | None = None,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[RequirementSummaryInfo]:
        params: dict[str, str] = {"limit": str(limit), "offset": str(offset)}
        if requirement_type:
            params["requirement_type"] = requirement_type
        if status:
            params["status"] = status
        qs = "&".join(f"{k}={v}" for k, v in params.items())
        response = self._get(f"/projects/{project_id}/requirements?{qs}")
        items = self._parse_list_response(response, 200)
        return [RequirementSummaryInfo.from_response(item) for item in items]

    def get_requirement(self, project_id: UUID, requirement_id: UUID) -> RequirementDetailInfo:
        response = self._get(f"/projects/{project_id}/requirements/{requirement_id}")
        data = self._handle_response(response, 200)
        return RequirementDetailInfo.from_response(data)

    # ── Evaluation ──

    def get_phase7_baseline(self) -> EvaluationBaselineInfo:
        response = self._get("/evaluations/phase7/baseline")
        data = self._handle_response(response, 200)
        return EvaluationBaselineInfo.from_response(data)


# ── Requirement DTO ──


@dataclass(frozen=True, slots=True)
class RequirementSummaryInfo:
    id: UUID
    project_id: UUID
    origin_key: str
    status: str
    requirement_type: str | None
    title: str | None
    risk_level: str | None
    current_version: int
    created_at: str

    @classmethod
    def from_response(cls, item: object) -> RequirementSummaryInfo:
        d = _require_dict(item)
        return cls(
            id=_require_uuid(d.get("id")),
            project_id=_require_uuid(d.get("project_id")),
            origin_key=_require_str(d.get("origin_key")),
            status=_require_str(d.get("status")),
            requirement_type=_require_opt_str(d.get("requirement_type")),
            title=_require_opt_str(d.get("title")),
            risk_level=_require_opt_str(d.get("risk_level")),
            current_version=_require_int(d.get("current_version")),
            created_at=_require_str(d.get("created_at")),
        )


@dataclass(frozen=True, slots=True)
class EvidenceSummaryInfo:
    evidence_id: UUID
    relation: str
    text_snippet: str
    reference: str
    chunk_index: int

    @classmethod
    def from_response(cls, item: object) -> EvidenceSummaryInfo:
        d = _require_dict(item)
        return cls(
            evidence_id=_require_uuid(d.get("evidence_id")),
            relation=_require_str(d.get("relation")),
            text_snippet=_require_str(d.get("text_snippet")),
            reference=_require_str(d.get("reference")),
            chunk_index=_require_int(d.get("chunk_index")),
        )


@dataclass(frozen=True, slots=True)
class IssueSummaryInfo:
    issue_id: UUID
    category: str
    severity: str
    status: str
    title: str
    origin_key: str

    @classmethod
    def from_response(cls, item: object) -> IssueSummaryInfo:
        d = _require_dict(item)
        return cls(
            issue_id=_require_uuid(d.get("issue_id")),
            category=_require_str(d.get("category")),
            severity=_require_str(d.get("severity")),
            status=_require_str(d.get("status")),
            title=_require_str(d.get("title")),
            origin_key=_require_str(d.get("origin_key")),
        )


@dataclass(frozen=True, slots=True)
class DecisionSummaryInfo:
    decision_id: UUID
    summary: str
    risk_level: str
    recommendation: str | None

    @classmethod
    def from_response(cls, item: object) -> DecisionSummaryInfo:
        d = _require_dict(item)
        return cls(
            decision_id=_require_uuid(d.get("decision_id")),
            summary=_require_str(d.get("summary")),
            risk_level=_require_str(d.get("risk_level")),
            recommendation=_require_opt_str(d.get("recommendation")),
        )


@dataclass(frozen=True, slots=True)
class ActionItemSummaryInfo:
    action_item_id: UUID
    description: str
    status: str
    source_issue_id: UUID | None

    @classmethod
    def from_response(cls, item: object) -> ActionItemSummaryInfo:
        d = _require_dict(item)
        return cls(
            action_item_id=_require_uuid(d.get("action_item_id")),
            description=_require_str(d.get("description")),
            status=_require_str(d.get("status")),
            source_issue_id=_require_opt_uuid(d.get("source_issue_id")),
        )


@dataclass(frozen=True, slots=True)
class RequirementDetailInfo:
    id: UUID
    project_id: UUID
    origin_key: str
    status: str
    current_version: int
    created_at: str
    title: str | None
    description: str | None
    requirement_type: str | None
    user_role: str | None
    scenario: str | None
    expected_behavior: str | None
    business_rules: tuple[str, ...] = ()
    acceptance_criteria: tuple[str, ...] = ()
    risk_level: str | None = None
    confidence: float | None = None
    evidence: tuple[EvidenceSummaryInfo, ...] = ()
    issues: tuple[IssueSummaryInfo, ...] = ()
    analysis_decisions: tuple[DecisionSummaryInfo, ...] = ()
    action_items: tuple[ActionItemSummaryInfo, ...] = ()

    @classmethod
    def from_response(cls, data: object) -> RequirementDetailInfo:
        d = _require_dict(data)
        ev_raw = d.get("evidence")
        if not isinstance(ev_raw, list):
            raise UnexpectedResponse()
        iss_raw = d.get("issues")
        if not isinstance(iss_raw, list):
            raise UnexpectedResponse()
        dec_raw = d.get("analysis_decisions")
        if not isinstance(dec_raw, list):
            raise UnexpectedResponse()
        ai_raw = d.get("action_items")
        if not isinstance(ai_raw, list):
            raise UnexpectedResponse()
        return cls(
            id=_require_uuid(d.get("id")),
            project_id=_require_uuid(d.get("project_id")),
            origin_key=_require_str(d.get("origin_key")),
            status=_require_str(d.get("status")),
            current_version=_require_int(d.get("current_version")),
            created_at=_require_str(d.get("created_at")),
            title=_require_opt_str(d.get("title")),
            description=_require_opt_str(d.get("description")),
            requirement_type=_require_opt_str(d.get("requirement_type")),
            user_role=_require_opt_str(d.get("user_role")),
            scenario=_require_opt_str(d.get("scenario")),
            expected_behavior=_require_opt_str(d.get("expected_behavior")),
            business_rules=_require_str_tuple(d.get("business_rules")),
            acceptance_criteria=_require_str_tuple(d.get("acceptance_criteria")),
            risk_level=_require_opt_str(d.get("risk_level")),
            confidence=_require_opt_float(d.get("confidence")),
            evidence=tuple(EvidenceSummaryInfo.from_response(e) for e in ev_raw),
            issues=tuple(IssueSummaryInfo.from_response(i) for i in iss_raw),
            analysis_decisions=tuple(DecisionSummaryInfo.from_response(dc) for dc in dec_raw),
            action_items=tuple(ActionItemSummaryInfo.from_response(a) for a in ai_raw),
        )


# ── ReviewRun DTO ──


@dataclass(frozen=True, slots=True)
class ReviewRunSummaryInfo:
    id: UUID
    project_id: UUID
    review_goal: str | None
    status: str
    created_at: str
    updated_at: str
    started_at: str | None
    completed_at: str | None

    @classmethod
    def from_response(cls, item: object) -> ReviewRunSummaryInfo:
        d = _require_dict(item)
        return cls(
            id=_require_uuid(d.get("id")),
            project_id=_require_uuid(d.get("project_id")),
            review_goal=_require_opt_str(d.get("review_goal")),
            status=_require_str(d.get("status")),
            created_at=_require_str(d.get("created_at")),
            updated_at=_require_str(d.get("updated_at")),
            started_at=_require_opt_str(d.get("started_at")),
            completed_at=_require_opt_str(d.get("completed_at")),
        )


# ── WorkOrder DTO ──


@dataclass(frozen=True, slots=True)
class WorkOrderInfo:
    id: UUID
    project_id: UUID
    family_id: UUID
    workflow_version: int
    name: str
    user_business_version: str | None
    phase: str
    status: str
    original_requirement: str
    background: str | None
    ai_review_goal: str | None
    source_work_order_id: UUID | None
    current_review_run_id: UUID | None
    created_at: str
    updated_at: str

    @classmethod
    def from_response(cls, item: object) -> WorkOrderInfo:
        d = _require_dict(item)
        return cls(
            id=_require_uuid(d.get("id")),
            project_id=_require_uuid(d.get("project_id")),
            family_id=_require_uuid(d.get("family_id")),
            workflow_version=_require_int(d.get("workflow_version")),
            name=_require_str(d.get("name")),
            user_business_version=_require_opt_str(d.get("user_business_version")),
            phase=_require_str(d.get("phase")),
            status=_require_str(d.get("status")),
            original_requirement=_require_str(d.get("original_requirement")),
            background=_require_opt_str(d.get("background")),
            ai_review_goal=_require_opt_str(d.get("ai_review_goal")),
            source_work_order_id=_require_opt_uuid(d.get("source_work_order_id")),
            current_review_run_id=_require_opt_uuid(d.get("current_review_run_id")),
            created_at=_require_str(d.get("created_at")),
            updated_at=_require_str(d.get("updated_at")),
        )


@dataclass(frozen=True, slots=True)
class WorkOrderFamilyGroup:
    family_id: UUID
    name: str
    user_business_version: str | None
    latest_workflow_version: int
    current_effective_version: int | None
    phase: str
    status: str
    updated_at: str
    versions: tuple[WorkOrderInfo, ...]

    @classmethod
    def from_response(cls, item: object) -> WorkOrderFamilyGroup:
        d = _require_dict(item)
        versions_raw = d.get("versions")
        if not isinstance(versions_raw, list):
            raise UnexpectedResponse()
        return cls(
            family_id=_require_uuid(d.get("family_id")),
            name=_require_str(d.get("name")),
            user_business_version=_require_opt_str(d.get("user_business_version")),
            latest_workflow_version=_require_int(d.get("latest_workflow_version")),
            current_effective_version=_require_opt_int(d.get("current_effective_version")),
            phase=_require_str(d.get("phase")),
            status=_require_str(d.get("status")),
            updated_at=_require_str(d.get("updated_at")),
            versions=tuple(WorkOrderInfo.from_response(v) for v in versions_raw),
        )


# ── AI Review DTO (Phase 10A-2) ──


@dataclass(frozen=True, slots=True)
class AIReviewStartInfo:
    review_run_id: UUID
    workflow_execution_id: UUID
    review_run_status: str
    workflow_status: str
    requirements_count: int

    @classmethod
    def from_response(cls, item: object) -> AIReviewStartInfo:
        d = _require_dict(item)
        return cls(
            review_run_id=_require_uuid(d.get("review_run_id")),
            workflow_execution_id=_require_uuid(d.get("workflow_execution_id")),
            review_run_status=_require_str(d.get("review_run_status")),
            workflow_status=_require_str(d.get("workflow_status")),
            requirements_count=_require_int(d.get("requirements_count")),
        )


@dataclass(frozen=True, slots=True)
class AIReviewInfo:
    review_run_id: UUID
    status: str
    workflow_execution_id: UUID | None
    workflow_status: str | None
    review_goal: str | None
    created_at: str
    completed_at: str | None
    is_current: bool
    requirements_count: int

    @classmethod
    def from_response(cls, item: object) -> AIReviewInfo:
        d = _require_dict(item)
        return cls(
            review_run_id=_require_uuid(d.get("review_run_id")),
            status=_require_str(d.get("status")),
            workflow_execution_id=_require_opt_uuid(d.get("workflow_execution_id")),
            workflow_status=_require_opt_str(d.get("workflow_status")),
            review_goal=_require_opt_str(d.get("review_goal")),
            created_at=_require_str(d.get("created_at")),
            completed_at=_require_opt_str(d.get("completed_at")),
            is_current=_require_bool(d.get("is_current")),
            requirements_count=_require_int(d.get("requirements_count")),
        )


@dataclass(frozen=True, slots=True)
class AIReviewDetail:
    review_run_id: UUID
    status: str
    workflow_execution_id: UUID | None
    workflow_status: str | None
    review_goal: str | None
    created_at: str
    completed_at: str | None
    source_document_versions: tuple[dict[str, object], ...]
    requirements: tuple[dict[str, object], ...]

    @classmethod
    def from_response(cls, data: object) -> AIReviewDetail:
        d = _require_dict(data)
        src_raw = d.get("source_document_versions")
        if not isinstance(src_raw, list):
            raise UnexpectedResponse()
        req_raw = d.get("requirements")
        if not isinstance(req_raw, list):
            raise UnexpectedResponse()
        return cls(
            review_run_id=_require_uuid(d.get("review_run_id")),
            status=_require_str(d.get("status")),
            workflow_execution_id=_require_opt_uuid(d.get("workflow_execution_id")),
            workflow_status=_require_opt_str(d.get("workflow_status")),
            review_goal=_require_opt_str(d.get("review_goal")),
            created_at=_require_str(d.get("created_at")),
            completed_at=_require_opt_str(d.get("completed_at")),
            source_document_versions=tuple(_require_dict(s) for s in src_raw),
            requirements=tuple(_require_dict(r) for r in req_raw),
        )


# ── Evaluation DTO ──


@dataclass(frozen=True, slots=True)
class EvalMetricSet:
    all_correct_rate: float
    avg_citation_completeness: float
    avg_field_completeness: float
    category_match_rate: float
    human_decision_match_rate: float
    schema_valid_rate: float

    @classmethod
    def from_response(cls, data: object) -> EvalMetricSet:
        d = _require_dict(data)
        return cls(
            all_correct_rate=_require_float(d.get("all_correct_rate")),
            avg_citation_completeness=_require_float(d.get("avg_citation_completeness")),
            avg_field_completeness=_require_float(d.get("avg_field_completeness")),
            category_match_rate=_require_float(d.get("category_match_rate")),
            human_decision_match_rate=_require_float(d.get("human_decision_match_rate")),
            schema_valid_rate=_require_float(d.get("schema_valid_rate")),
        )


@dataclass(frozen=True, slots=True)
class EvalConfiguration:
    model_role: str
    prompt_version: str
    evidence_max_items: int
    evidence_max_chars: int
    successful_cases: int
    failed_cases: int
    latency_total_ms: float
    metrics: EvalMetricSet

    @classmethod
    def from_response(cls, item: object) -> EvalConfiguration:
        d = _require_dict(item)
        m_raw = d.get("aggregate_metrics")
        if not isinstance(m_raw, dict):
            raise UnexpectedResponse()
        return cls(
            model_role=_require_str(d.get("model_role")),
            prompt_version=_require_str(d.get("prompt_version")),
            evidence_max_items=_require_int(d.get("evidence_max_items")),
            evidence_max_chars=_require_int(d.get("evidence_max_chars")),
            successful_cases=_require_int(d.get("successful_cases")),
            failed_cases=_require_int(d.get("failed_cases")),
            latency_total_ms=_require_float(d.get("latency_total_ms")),
            metrics=EvalMetricSet.from_response(m_raw),
        )


@dataclass(frozen=True, slots=True)
class EvalCaseResult:
    case_id: str
    schema_valid: bool
    citation_completeness: float
    category_match: bool
    required_field_completeness: float
    human_decision_match: bool | None
    all_correct: bool
    prediction_source: str

    @classmethod
    def from_response(cls, item: object) -> EvalCaseResult:
        d = _require_dict(item)
        metrics = d.get("metrics")
        if not isinstance(metrics, dict):
            raise UnexpectedResponse()
        details = d.get("details")
        if not isinstance(details, dict):
            raise UnexpectedResponse()
        hm = metrics.get("human_decision_match")
        if hm is not None and not isinstance(hm, bool):
            raise UnexpectedResponse()
        return cls(
            case_id=_require_str(d.get("case_id")),
            schema_valid=_require_bool(metrics.get("schema_valid")),
            citation_completeness=_require_float(metrics.get("citation_completeness")),
            category_match=_require_bool(metrics.get("category_match")),
            required_field_completeness=_require_float(metrics.get("required_field_completeness")),
            human_decision_match=hm,
            all_correct=_require_bool(metrics.get("all_correct")),
            prediction_source=_require_str(details.get("prediction_source")),
        )


@dataclass(frozen=True, slots=True)
class EvaluationErrorInfo:
    case_id: str
    error: str

    @classmethod
    def from_response(cls, item: object) -> EvaluationErrorInfo:
        d = _require_dict(item)
        return cls(
            case_id=_require_str(d.get("case_id")),
            error=_require_str(d.get("error")),
        )


@dataclass(frozen=True, slots=True)
class EvaluationBaselineInfo:
    dataset_version: str
    generated_at: str
    total_cases: int
    executed_cases: int
    failed_cases: int
    real_model_used: bool
    token_usage_available: bool
    token_usage_note: str | None
    recommendation: str | None
    aggregate_metrics: EvalMetricSet
    configurations: tuple[EvalConfiguration, ...]
    per_case_results: tuple[EvalCaseResult, ...]
    errors: tuple[EvaluationErrorInfo, ...]

    @classmethod
    def from_response(cls, data: object) -> EvaluationBaselineInfo:
        d = _require_dict(data)
        am_raw = d.get("aggregate_metrics")
        if not isinstance(am_raw, dict):
            raise UnexpectedResponse()
        cfgs_raw = d.get("configurations")
        if not isinstance(cfgs_raw, list):
            raise UnexpectedResponse()
        pcr_raw = d.get("per_case_results")
        if not isinstance(pcr_raw, list):
            raise UnexpectedResponse()
        errs_raw = d.get("errors")
        if not isinstance(errs_raw, list):
            raise UnexpectedResponse()
        return cls(
            dataset_version=_require_str(d.get("dataset_version")),
            generated_at=_require_str(d.get("generated_at")),
            total_cases=_require_int(d.get("total_cases")),
            executed_cases=_require_int(d.get("executed_cases")),
            failed_cases=_require_int(d.get("failed_cases")),
            real_model_used=_require_bool(d.get("real_model_used")),
            token_usage_available=_require_bool(d.get("token_usage_available")),
            token_usage_note=_require_opt_str(d.get("token_usage_note")),
            recommendation=_require_opt_str(d.get("recommendation")),
            aggregate_metrics=EvalMetricSet.from_response(am_raw),
            configurations=tuple(EvalConfiguration.from_response(c) for c in cfgs_raw),
            per_case_results=tuple(EvalCaseResult.from_response(c) for c in pcr_raw),
            errors=tuple(EvaluationErrorInfo.from_response(e) for e in errs_raw),
        )
