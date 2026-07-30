"""WorkOrderService 单元测试——使用 fake repository。"""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from reqpilot.application.services.work_order_service import WorkOrderService
from reqpilot.domain.enums import WorkOrderPhase, WorkOrderStatus
from reqpilot.domain.errors import NotFoundError
from reqpilot.domain.work_orders.entity import WorkOrder


class FakeWorkOrderRepository:
    def __init__(self) -> None:
        self._store: dict[UUID, WorkOrder] = {}

    def create(self, work_order: WorkOrder) -> WorkOrder:
        self._store[work_order.id] = work_order
        return work_order

    def get_by_id(self, project_id: UUID, work_order_id: UUID) -> WorkOrder | None:
        wo = self._store.get(work_order_id)
        if wo and wo.project_id == project_id:
            return wo
        return None

    def list_by_project(self, project_id: UUID) -> list[WorkOrder]:
        return [w for w in self._store.values() if w.project_id == project_id]

    def get_next_workflow_version(self, family_id: UUID) -> int:
        versions = [w.workflow_version for w in self._store.values() if w.family_id == family_id]
        return max(versions, default=0) + 1

    def update(self, work_order: WorkOrder) -> WorkOrder:
        self._store[work_order.id] = work_order
        return work_order


class FakeProjectRepository:
    def __init__(self, existing_ids: set[UUID] | None = None) -> None:
        self._ids = existing_ids or set()

    def get_by_id(self, project_id: UUID):
        from reqpilot.domain.projects.entity import Project

        if project_id in self._ids:
            return Project(name="test", id=project_id)  # type: ignore[call-arg]
        return None


class TestCreateWorkOrder:
    def test_create_minimal(self) -> None:
        pid = uuid4()
        svc = WorkOrderService(FakeWorkOrderRepository(), FakeProjectRepository({pid}))
        wo = svc.create_work_order(project_id=pid, name="测试", original_requirement="需求")
        assert wo.name == "测试"
        assert wo.original_requirement == "需求"
        assert wo.phase is WorkOrderPhase.DOCUMENT_PREPARATION
        assert wo.status is WorkOrderStatus.DRAFT
        assert wo.workflow_version == 1
        assert isinstance(wo.family_id, UUID)

    def test_create_with_all_fields(self) -> None:
        pid = uuid4()
        svc = WorkOrderService(FakeWorkOrderRepository(), FakeProjectRepository({pid}))
        wo = svc.create_work_order(
            project_id=pid,
            name="完整测试",
            original_requirement="完整需求",
            user_business_version="v1.3",
            background="背景描述",
            ai_review_goal="检查冲突和遗漏",
        )
        assert wo.user_business_version == "v1.3"
        assert wo.background == "背景描述"
        assert wo.ai_review_goal == "检查冲突和遗漏"

    def test_create_nonexistent_project_raises(self) -> None:
        svc = WorkOrderService(FakeWorkOrderRepository(), FakeProjectRepository())
        with pytest.raises(NotFoundError, match="Project"):
            svc.create_work_order(project_id=uuid4(), name="测试", original_requirement="需求")


class TestGetWorkOrder:
    def test_get_existing(self) -> None:
        pid = uuid4()
        svc = WorkOrderService(FakeWorkOrderRepository(), FakeProjectRepository({pid}))
        created = svc.create_work_order(project_id=pid, name="测试", original_requirement="需求")
        fetched = svc.get_work_order(pid, created.id)
        assert fetched.id == created.id

    def test_get_nonexistent_raises(self) -> None:
        svc = WorkOrderService(FakeWorkOrderRepository(), FakeProjectRepository())
        with pytest.raises(NotFoundError, match="WorkOrder"):
            svc.get_work_order(uuid4(), uuid4())

    def test_cross_project_not_found(self) -> None:
        pid = uuid4()
        svc = WorkOrderService(FakeWorkOrderRepository(), FakeProjectRepository({pid}))
        created = svc.create_work_order(project_id=pid, name="测试", original_requirement="需求")
        with pytest.raises(NotFoundError):
            svc.get_work_order(uuid4(), created.id)


class TestListWorkOrders:
    def test_empty_project(self) -> None:
        svc = WorkOrderService(FakeWorkOrderRepository(), FakeProjectRepository())
        result = svc.list_work_orders(uuid4())
        assert result == []

    def test_single_family(self) -> None:
        pid = uuid4()
        svc = WorkOrderService(FakeWorkOrderRepository(), FakeProjectRepository({pid}))
        svc.create_work_order(project_id=pid, name="测试", original_requirement="需求")
        result = svc.list_work_orders(pid)
        assert len(result) == 1
        assert result[0].latest_workflow_version == 1
        assert result[0].current_effective_version is None  # draft 不是已完成
        assert len(result[0].versions) == 1

    def test_cross_project_isolation(self) -> None:
        pid1 = uuid4()
        pid2 = uuid4()
        svc = WorkOrderService(FakeWorkOrderRepository(), FakeProjectRepository({pid1, pid2}))
        svc.create_work_order(project_id=pid1, name="项目1", original_requirement="需求1")
        svc.create_work_order(project_id=pid2, name="项目2", original_requirement="需求2")
        assert len(svc.list_work_orders(pid1)) == 1
        assert len(svc.list_work_orders(pid2)) == 1
