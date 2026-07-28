"""Phase 8 Requirement API 契约测试。"""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import MagicMock
from uuid import UUID

from fastapi.testclient import TestClient

from apps.api.dependencies import get_requirement_read_service
from apps.api.main import app

PID = UUID("00000000-0000-0000-0000-000000000001")
RID = UUID("00000000-0000-0000-0000-0000000000a1")
NOW = datetime(2026, 7, 29, tzinfo=UTC)


def _make_summary(**kw):
    from apps.api.schemas.requirement import RequirementSummaryResponse

    return RequirementSummaryResponse(
        id=kw.get("id", RID),
        project_id=kw.get("project_id", PID),
        origin_key=kw.get("origin_key", "REQ-001"),
        status=kw.get("status", "draft"),
        requirement_type=kw.get("requirement_type", "functional"),
        title=kw.get("title", "用户登录"),
        risk_level=kw.get("risk_level", "medium"),
        current_version=kw.get("current_version", 1),
        created_at=kw.get("created_at", NOW),
    )


def _make_detail(**kw):
    from apps.api.schemas.requirement import RequirementDetailResponse

    return RequirementDetailResponse(
        id=kw.get("id", RID),
        project_id=kw.get("project_id", PID),
        origin_key=kw.get("origin_key", "REQ-001"),
        status=kw.get("status", "draft"),
        current_version=kw.get("current_version", 1),
        created_at=kw.get("created_at", NOW),
        title=kw.get("title", "用户登录"),
        description=kw.get("description", "用户使用密码登录"),
        requirement_type=kw.get("requirement_type", "functional"),
        user_role=kw.get("user_role", "普通用户"),
        scenario=kw.get("scenario", "登录场景"),
        expected_behavior=kw.get("expected_behavior", "正确密码后进入主页"),
        business_rules=kw.get("business_rules", ()),
        acceptance_criteria=kw.get("acceptance_criteria", ()),
        risk_level=kw.get("risk_level", "medium"),
        confidence=kw.get("confidence", 0.85),
        evidence=kw.get("evidence", ()),
        issues=kw.get("issues", ()),
        analysis_decisions=kw.get("analysis_decisions", ()),
        action_items=kw.get("action_items", ()),
    )


class TestListRequirements:
    def test_returns_empty_list(self):
        mock_svc = MagicMock()
        mock_svc.list_requirements.return_value = []
        app.dependency_overrides[get_requirement_read_service] = lambda: mock_svc
        try:
            client = TestClient(app, raise_server_exceptions=False)
            response = client.get(f"/projects/{PID}/requirements")
            assert response.status_code == 200
            assert response.json() == []
        finally:
            app.dependency_overrides.clear()

    def test_returns_summaries(self):
        mock_svc = MagicMock()
        mock_svc.list_requirements.return_value = [_make_summary()]
        app.dependency_overrides[get_requirement_read_service] = lambda: mock_svc
        try:
            client = TestClient(app, raise_server_exceptions=False)
            response = client.get(f"/projects/{PID}/requirements")
            assert response.status_code == 200
            data = response.json()
            assert isinstance(data, list)
            assert len(data) == 1
            assert data[0]["id"] == str(RID)
            assert data[0]["title"] == "用户登录"
        finally:
            app.dependency_overrides.clear()

    def test_project_not_found_returns_404(self):
        from reqpilot.domain.errors import NotFoundError

        mock_svc = MagicMock()
        mock_svc.list_requirements.side_effect = NotFoundError("Project 不存在")
        app.dependency_overrides[get_requirement_read_service] = lambda: mock_svc
        try:
            client = TestClient(app, raise_server_exceptions=False)
            response = client.get(f"/projects/{PID}/requirements")
            assert response.status_code == 404
        finally:
            app.dependency_overrides.clear()

    def test_filter_by_type_and_status(self):
        mock_svc = MagicMock()
        mock_svc.list_requirements.return_value = []
        app.dependency_overrides[get_requirement_read_service] = lambda: mock_svc
        try:
            client = TestClient(app, raise_server_exceptions=False)
            response = client.get(
                f"/projects/{PID}/requirements?requirement_type=functional&status=draft"
            )
            assert response.status_code == 200
            call_kwargs = mock_svc.list_requirements.call_args.kwargs
            assert call_kwargs["requirement_type"] == "functional"
            assert call_kwargs["status"] == "draft"
        finally:
            app.dependency_overrides.clear()


class TestGetRequirement:
    def test_returns_detail(self):
        mock_svc = MagicMock()
        mock_svc.get_requirement_detail.return_value = _make_detail()
        app.dependency_overrides[get_requirement_read_service] = lambda: mock_svc
        try:
            client = TestClient(app, raise_server_exceptions=False)
            response = client.get(f"/projects/{PID}/requirements/{RID}")
            assert response.status_code == 200
            data = response.json()
            assert data["id"] == str(RID)
            assert data["title"] == "用户登录"
            assert data["requirement_type"] == "functional"
        finally:
            app.dependency_overrides.clear()

    def test_cross_project_requirement_returns_404(self):
        from reqpilot.domain.errors import NotFoundError

        mock_svc = MagicMock()
        mock_svc.get_requirement_detail.side_effect = NotFoundError("Requirement 不存在")
        app.dependency_overrides[get_requirement_read_service] = lambda: mock_svc
        try:
            client = TestClient(app, raise_server_exceptions=False)
            other_rid = UUID("00000000-0000-0000-0000-000000000099")
            response = client.get(f"/projects/{PID}/requirements/{other_rid}")
            assert response.status_code == 404
        finally:
            app.dependency_overrides.clear()
