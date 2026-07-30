"""WorkOrder API Client 契约测试。"""

from __future__ import annotations

from uuid import UUID

import httpx
import pytest

from apps.web.api_client import ApiError, ReqPilotApiClient, WorkOrderFamilyGroup, WorkOrderInfo

_PID = UUID("00000000-0000-0000-0000-000000000001")
_WOID = UUID("00000000-0000-0000-0000-000000000010")
_FID = UUID("00000000-0000-0000-0000-000000000020")


def _client(handler) -> ReqPilotApiClient:
    return ReqPilotApiClient(transport=httpx.MockTransport(handler), base_url="http://test")


def _json(status: int, body: object) -> httpx.Response:
    return httpx.Response(status, json=body, headers={"content-type": "application/json"})


def _wo_dict(**kw) -> dict:
    return {
        "id": kw.get("id", str(_WOID)),
        "project_id": kw.get("project_id", str(_PID)),
        "family_id": kw.get("family_id", str(_FID)),
        "workflow_version": kw.get("workflow_version", 1),
        "name": kw.get("name", "测试工作单"),
        "user_business_version": kw.get("user_business_version"),
        "phase": kw.get("phase", "document_preparation"),
        "status": kw.get("status", "draft"),
        "original_requirement": kw.get("original_requirement", "需求内容"),
        "background": kw.get("background"),
        "ai_review_goal": kw.get("ai_review_goal"),
        "source_work_order_id": kw.get("source_work_order_id"),
        "current_review_run_id": kw.get("current_review_run_id"),
        "created_at": "2026-07-30T10:00:00Z",
        "updated_at": "2026-07-30T10:00:00Z",
    }


class TestWorkOrderInfo:
    def test_from_minimal_response(self) -> None:
        data = _wo_dict()
        wo = WorkOrderInfo.from_response(data)
        assert wo.id == _WOID
        assert wo.project_id == _PID
        assert wo.family_id == _FID
        assert wo.workflow_version == 1
        assert wo.name == "测试工作单"
        assert wo.phase == "document_preparation"
        assert wo.status == "draft"


class TestWorkOrderFamilyGroup:
    def test_from_response_single_version(self) -> None:
        data = {
            "family_id": str(_FID),
            "name": "测试工作单",
            "user_business_version": None,
            "latest_workflow_version": 1,
            "current_effective_version": None,
            "phase": "document_preparation",
            "status": "draft",
            "updated_at": "2026-07-30T10:00:00Z",
            "versions": [_wo_dict()],
        }
        group = WorkOrderFamilyGroup.from_response(data)
        assert group.family_id == _FID
        assert group.latest_workflow_version == 1
        assert group.current_effective_version is None
        assert len(group.versions) == 1


class TestCreateWorkOrder:
    def test_create_success(self) -> None:
        wo_data = _wo_dict()

        def handler(request: httpx.Request) -> httpx.Response:
            return _json(201, wo_data)

        client = _client(handler)
        result = client.create_work_order(_PID, "测试", "需求")
        assert result.id == _WOID
        assert result.name == "测试工作单"


class TestListWorkOrders:
    def test_list_empty(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return _json(200, [])

        client = _client(handler)
        result = client.list_work_orders(_PID)
        assert result == []

    def test_list_with_data(self) -> None:
        group_data = {
            "family_id": str(_FID),
            "name": "测试工作单",
            "user_business_version": None,
            "latest_workflow_version": 1,
            "current_effective_version": None,
            "phase": "document_preparation",
            "status": "draft",
            "updated_at": "2026-07-30T10:00:00Z",
            "versions": [_wo_dict()],
        }

        def handler(request: httpx.Request) -> httpx.Response:
            return _json(200, [group_data])

        client = _client(handler)
        result = client.list_work_orders(_PID)
        assert len(result) == 1
        assert result[0].family_id == _FID


class TestGetWorkOrder:
    def test_get_success(self) -> None:
        wo_data = _wo_dict()

        def handler(request: httpx.Request) -> httpx.Response:
            return _json(200, wo_data)

        client = _client(handler)
        result = client.get_work_order(_PID, _WOID)
        assert result.id == _WOID

    def test_get_not_found(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(404)

        client = _client(handler)
        with pytest.raises(ApiError):
            client.get_work_order(_PID, _WOID)
