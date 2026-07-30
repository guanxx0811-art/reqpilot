"""WorkOrder API 路由测试。"""

from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from apps.api.dependencies import get_project_repository, get_work_order_repository
from apps.api.main import app


class FakeProjectRepository:
    def __init__(self) -> None:
        self._projects: dict = {}

    def create(self, project):
        from reqpilot.domain.projects.entity import Project as PE

        p = PE(name="test", id=uuid4())  # type: ignore[call-arg]
        self._projects[p.id] = p
        return p

    def get_by_id(self, project_id):
        return self._projects.get(project_id)


def _now() -> str:
    from datetime import UTC, datetime

    return datetime.now(UTC)


class FakeWorkOrderRepository:
    def __init__(self) -> None:
        self._store: dict = {}

    def create(self, work_order):
        from dataclasses import replace

        wo = replace(work_order, created_at=_now(), updated_at=_now())
        self._store[wo.id] = wo
        return wo

    def get_by_id(self, project_id, work_order_id):
        wo = self._store.get(work_order_id)
        if wo and wo.project_id == project_id:
            return wo
        return None

    def list_by_project(self, project_id):
        return [w for w in self._store.values() if w.project_id == project_id]

    def get_next_workflow_version(self, family_id):
        versions = [w.workflow_version for w in self._store.values() if w.family_id == family_id]
        return max(versions, default=0) + 1

    def update(self, work_order):
        return work_order


class FakeWorkOrderService:
    def __init__(self, wo_repo, project_repo):
        self._repo = wo_repo
        self._project_repo = project_repo

    def create_work_order(
        self,
        *,
        project_id,
        name,
        original_requirement,
        user_business_version=None,
        background=None,
        ai_review_goal=None,
    ):
        from reqpilot.domain.errors import NotFoundError
        from reqpilot.domain.work_orders.entity import WorkOrder

        if self._project_repo.get_by_id(project_id) is None:
            raise NotFoundError(f"Project {project_id} 不存在")
        wo = WorkOrder(
            id=uuid4(),
            project_id=project_id,
            family_id=uuid4(),
            workflow_version=1,
            name=name,
            original_requirement=original_requirement,
            user_business_version=user_business_version,
            background=background,
            ai_review_goal=ai_review_goal,
        )
        return self._repo.create(wo)

    def list_work_orders(self, project_id):
        from reqpilot.application.services.work_order_service import WorkOrderFamilyGroup

        wos = self._repo.list_by_project(project_id)
        if not wos:
            return []
        families: dict = {}
        for wo in wos:
            families.setdefault(wo.family_id, []).append(wo)
        groups = []
        for fid, versions in families.items():
            versions.sort(key=lambda w: w.workflow_version, reverse=True)
            latest = versions[0]
            latest_wv = max(v.workflow_version for v in versions)
            current_eff = None
            completed = [v for v in versions if v.status == "completed"]
            if completed:
                completed.sort(key=lambda w: w.workflow_version, reverse=True)
                current_eff = completed[0].workflow_version
            groups.append(
                WorkOrderFamilyGroup(
                    family_id=fid,
                    name=latest.name,
                    user_business_version=latest.user_business_version,
                    latest_workflow_version=latest_wv,
                    current_effective_version=current_eff,
                    phase=latest.phase,
                    status=latest.status,
                    updated_at=latest.updated_at.isoformat() if latest.updated_at else "",
                    versions=versions,
                )
            )
        return groups

    def get_work_order(self, project_id, work_order_id):
        from reqpilot.domain.errors import NotFoundError

        wo = self._repo.get_by_id(project_id, work_order_id)
        if wo is None:
            raise NotFoundError(f"WorkOrder {work_order_id} 不存在")
        return wo


@pytest.fixture
def client() -> TestClient:
    wo_repo = FakeWorkOrderRepository()
    proj_repo = FakeProjectRepository()

    def _override_wo_repo():
        return wo_repo

    def _override_proj_repo():
        return proj_repo

    def _override_wo_service():
        return FakeWorkOrderService(wo_repo, proj_repo)

    app.dependency_overrides[get_work_order_repository] = _override_wo_repo
    app.dependency_overrides[get_project_repository] = _override_proj_repo
    # 需要覆盖 service 的依赖链
    from apps.api.dependencies import get_work_order_service as _original_get_wo_svc

    app.dependency_overrides[_original_get_wo_svc] = _override_wo_service

    client = TestClient(app)
    return client


class TestCreateWorkOrder:
    def test_create_ok(self, client: TestClient) -> None:
        # 覆盖 project_repo 使其包含项目
        proj_repo2 = FakeProjectRepository()
        proj_repo2.create(None)

        # 重新构建 client
        app.dependency_overrides.clear()
        wo_repo = FakeWorkOrderRepository()

        def _override_wo_svc():
            return FakeWorkOrderService(wo_repo, proj_repo2)

        from apps.api.dependencies import get_project_repository as _gpr2
        from apps.api.dependencies import get_work_order_service as _gws

        app.dependency_overrides[_gpr2] = lambda: proj_repo2
        app.dependency_overrides[_gws] = _override_wo_svc

        c2 = TestClient(app)

        pid = list(proj_repo2._projects.keys())[0]
        response = c2.post(
            f"/projects/{pid}/work-orders",
            json={"name": "测试", "original_requirement": "需求"},
        )
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == "测试"
        assert data["phase"] == "document_preparation"
        assert data["status"] == "draft"
        assert data["workflow_version"] == 1

    def test_create_nonexistent_project_returns_404(self, client: TestClient) -> None:
        response = client.post(
            f"/projects/{uuid4()}/work-orders",
            json={"name": "测试", "original_requirement": "需求"},
        )
        assert response.status_code == 404

    def test_create_missing_name_returns_422(self, client: TestClient) -> None:
        proj = FakeProjectRepository()
        proj.create(None)
        pid = list(proj._projects.keys())[0]

        # rebuild client
        app.dependency_overrides.clear()
        wo_repo = FakeWorkOrderRepository()

        def _override_ws():
            return FakeWorkOrderService(wo_repo, proj)

        from apps.api.dependencies import get_project_repository as _gpr
        from apps.api.dependencies import get_work_order_service as _gws

        app.dependency_overrides[_gpr] = lambda: proj
        app.dependency_overrides[_gws] = _override_ws

        c = TestClient(app)

        response = c.post(
            f"/projects/{pid}/work-orders",
            json={"original_requirement": "需求"},
        )
        assert response.status_code == 422


class TestListWorkOrders:
    def test_list_empty(self, client: TestClient) -> None:
        response = client.get(f"/projects/{uuid4()}/work-orders")
        assert response.status_code == 200
        assert response.json() == []

    def test_list_with_data(self) -> None:
        app.dependency_overrides.clear()
        wo_repo = FakeWorkOrderRepository()
        proj_repo = FakeProjectRepository()
        proj_repo.create(None)
        pid = list(proj_repo._projects.keys())[0]

        from reqpilot.domain.work_orders.entity import WorkOrder

        wo_repo.create(
            WorkOrder(
                id=uuid4(),
                project_id=pid,
                family_id=uuid4(),
                workflow_version=1,
                name="工单1",
                original_requirement="需求1",
            )
        )

        def _override_ws():
            return FakeWorkOrderService(wo_repo, proj_repo)

        from apps.api.dependencies import get_project_repository as _gpr
        from apps.api.dependencies import get_work_order_service as _gws

        app.dependency_overrides[_gpr] = lambda: proj_repo
        app.dependency_overrides[_gws] = _override_ws

        c = TestClient(app)
        response = c.get(f"/projects/{pid}/work-orders")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["name"] == "工单1"


class TestGetWorkOrder:
    def test_get_ok(self) -> None:
        app.dependency_overrides.clear()
        wo_repo = FakeWorkOrderRepository()
        proj_repo = FakeProjectRepository()
        proj_repo.create(None)
        pid = list(proj_repo._projects.keys())[0]

        from reqpilot.domain.work_orders.entity import WorkOrder

        wo = wo_repo.create(
            WorkOrder(
                id=uuid4(),
                project_id=pid,
                family_id=uuid4(),
                workflow_version=1,
                name="详情工单",
                original_requirement="详情",
            )
        )

        def _override_ws():
            return FakeWorkOrderService(wo_repo, proj_repo)

        from apps.api.dependencies import get_project_repository as _gpr
        from apps.api.dependencies import get_work_order_service as _gws

        app.dependency_overrides[_gpr] = lambda: proj_repo
        app.dependency_overrides[_gws] = _override_ws

        c = TestClient(app)
        response = c.get(f"/projects/{pid}/work-orders/{wo.id}")
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "详情工单"

    def test_get_not_found_returns_404(self, client: TestClient) -> None:
        response = client.get(f"/projects/{uuid4()}/work-orders/{uuid4()}")
        assert response.status_code == 404
