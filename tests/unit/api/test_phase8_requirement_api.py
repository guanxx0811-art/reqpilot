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
        latest_version=kw.get("latest_version", 1),
        total_versions=kw.get("total_versions", 1),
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
        source_work_order=kw.get("source_work_order", None),
        current_effective_version=kw.get("current_effective_version", 1),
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


# ── Phase 10A Version History Tests ──


def _make_version_summary(**kw):
    from apps.api.schemas.requirement import RequirementVersionSummaryResponse

    return RequirementVersionSummaryResponse(
        version_id=kw.get("version_id", str(RID)),
        requirement_id=kw.get("requirement_id", str(RID)),
        version_number=kw.get("version_number", 1),
        title=kw.get("title", "V1 Title"),
        requirement_type=kw.get("requirement_type", "functional"),
        status=kw.get("status", "confirmed"),
        is_latest=kw.get("is_latest", True),
        is_current_effective=kw.get("is_current_effective", True),
        previous_version_id=kw.get("previous_version_id", None),
        source_work_order=kw.get("source_work_order", None),
        registry_action=kw.get("registry_action", None),
        created_at=kw.get("created_at", "2026-07-30T00:00:00Z"),
    )


def _make_version_detail(**kw):
    from apps.api.schemas.requirement import RequirementVersionDetailResponse

    return RequirementVersionDetailResponse(
        version_id=kw.get("version_id", str(RID)),
        requirement_id=kw.get("requirement_id", str(RID)),
        version_number=kw.get("version_number", 1),
        title=kw.get("title", "V1 Title"),
        description=kw.get("description", "V1 Description"),
        requirement_type=kw.get("requirement_type", "functional"),
        user_role=kw.get("user_role", "user"),
        scenario=kw.get("scenario", "test"),
        expected_behavior=kw.get("expected_behavior", "works"),
        business_rules=kw.get("business_rules", []),
        acceptance_criteria=kw.get("acceptance_criteria", []),
        risk_level=kw.get("risk_level", "medium"),
        confidence=kw.get("confidence", 0.8),
        status=kw.get("status", "confirmed"),
        is_latest=kw.get("is_latest", True),
        is_current_effective=kw.get("is_current_effective", True),
        previous_version_id=kw.get("previous_version_id", None),
        source_work_order=kw.get("source_work_order", None),
        registry_action=kw.get("registry_action", None),
        created_at=kw.get("created_at", "2026-07-30T00:00:00Z"),
    )


class TestListRequirementVersions:
    def test_returns_versions_desc(self):
        mock_svc = MagicMock()
        mock_svc.list_requirement_versions.return_value = [
            _make_version_summary(version_number=2, title="V2", is_latest=True),
            _make_version_summary(version_number=1, title="V1", is_latest=False),
        ]
        app.dependency_overrides[get_requirement_read_service] = lambda: mock_svc
        try:
            client = TestClient(app, raise_server_exceptions=False)
            response = client.get(f"/projects/{PID}/requirements/{RID}/versions")
            assert response.status_code == 200
            data = response.json()
            assert len(data) == 2
            assert data[0]["version_number"] == 2
            assert data[0]["is_latest"] is True
            assert data[1]["version_number"] == 1
            assert data[1]["is_latest"] is False
        finally:
            app.dependency_overrides.clear()

    def test_current_effective_differs_from_latest(self):
        """latest V2 not current effective (superseded), but V1 was current effective."""
        from apps.api.schemas.requirement import SourceWorkOrderReference

        mock_svc = MagicMock()
        mock_svc.list_requirement_versions.return_value = [
            _make_version_summary(
                version_number=2,
                title="V2",
                is_latest=True,
                is_current_effective=False,
            ),
            _make_version_summary(
                version_number=1,
                title="V1",
                is_latest=False,
                is_current_effective=True,
                source_work_order=SourceWorkOrderReference(
                    work_order_id=str(RID),
                    workflow_version=1,
                    work_order_name="WO-1",
                    work_order_status="completed",
                ),
            ),
        ]
        app.dependency_overrides[get_requirement_read_service] = lambda: mock_svc
        try:
            client = TestClient(app, raise_server_exceptions=False)
            response = client.get(f"/projects/{PID}/requirements/{RID}/versions")
            assert response.status_code == 200
            data = response.json()
            assert len(data) == 2
            assert data[0]["is_current_effective"] is False
            assert data[0]["is_latest"] is True
            assert data[1]["is_current_effective"] is True
            assert data[1]["source_work_order"] is not None
            assert data[1]["source_work_order"]["work_order_id"] == str(RID)
        finally:
            app.dependency_overrides.clear()

    def test_requirement_404(self):
        from reqpilot.domain.errors import NotFoundError

        mock_svc = MagicMock()
        mock_svc.list_requirement_versions.side_effect = NotFoundError("Requirement 不存在")
        app.dependency_overrides[get_requirement_read_service] = lambda: mock_svc
        try:
            client = TestClient(app, raise_server_exceptions=False)
            response = client.get(f"/projects/{PID}/requirements/{RID}/versions")
            assert response.status_code == 404
        finally:
            app.dependency_overrides.clear()


class TestGetRequirementVersion:
    def test_returns_version_detail(self):
        mock_svc = MagicMock()
        mock_svc.get_requirement_version_detail.return_value = _make_version_detail()
        app.dependency_overrides[get_requirement_read_service] = lambda: mock_svc
        try:
            client = TestClient(app, raise_server_exceptions=False)
            response = client.get(f"/projects/{PID}/requirements/{RID}/versions/1")
            assert response.status_code == 200
            data = response.json()
            assert data["version_number"] == 1
            assert data["title"] == "V1 Title"
            assert data["is_latest"] is True
            assert data["is_current_effective"] is True
        finally:
            app.dependency_overrides.clear()

    def test_version_not_found_404(self):
        from reqpilot.domain.errors import NotFoundError

        mock_svc = MagicMock()
        mock_svc.get_requirement_version_detail.side_effect = NotFoundError(
            "Version 999 不属于 Requirement"
        )
        app.dependency_overrides[get_requirement_read_service] = lambda: mock_svc
        try:
            client = TestClient(app, raise_server_exceptions=False)
            response = client.get(f"/projects/{PID}/requirements/{RID}/versions/999")
            assert response.status_code == 404
        finally:
            app.dependency_overrides.clear()

    def test_cross_project_version_404(self):
        from reqpilot.domain.errors import NotFoundError

        mock_svc = MagicMock()
        mock_svc.get_requirement_version_detail.side_effect = NotFoundError("Requirement 不存在")
        app.dependency_overrides[get_requirement_read_service] = lambda: mock_svc
        try:
            client = TestClient(app, raise_server_exceptions=False)
            other_rid = UUID("00000000-0000-0000-0000-000000000099")
            response = client.get(f"/projects/{PID}/requirements/{other_rid}/versions/1")
            assert response.status_code == 404
        finally:
            app.dependency_overrides.clear()
