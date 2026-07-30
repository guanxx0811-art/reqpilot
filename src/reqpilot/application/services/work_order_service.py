"""WorkOrderService——需求工作单 CRUD 与列表分组。"""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID, uuid4

from reqpilot.domain.enums import WorkOrderPhase, WorkOrderStatus
from reqpilot.domain.errors import NotFoundError
from reqpilot.domain.projects.repository import ProjectRepository
from reqpilot.domain.work_orders.entity import WorkOrder
from reqpilot.domain.work_orders.repository import WorkOrderRepository


class WorkOrderFamilyGroup:
    """列表响应：每个版本族一组。"""

    def __init__(
        self,
        family_id: UUID,
        name: str,
        user_business_version: str | None,
        latest_workflow_version: int,
        current_effective_version: int | None,
        phase: str,
        status: str,
        updated_at: str,
        versions: Sequence[WorkOrder],
    ) -> None:
        self.family_id = family_id
        self.name = name
        self.user_business_version = user_business_version
        self.latest_workflow_version = latest_workflow_version
        self.current_effective_version = current_effective_version
        self.phase = phase
        self.status = status
        self.updated_at = updated_at
        self.versions = list(versions)


class WorkOrderService:
    def __init__(
        self,
        wo_repo: WorkOrderRepository,
        project_repo: ProjectRepository,
    ) -> None:
        self._repo = wo_repo
        self._project_repo = project_repo

    def create_work_order(
        self,
        *,
        project_id: UUID,
        name: str,
        original_requirement: str,
        user_business_version: str | None = None,
        background: str | None = None,
        ai_review_goal: str | None = None,
    ) -> WorkOrder:
        project = self._project_repo.get_by_id(project_id)
        if project is None:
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
            phase=WorkOrderPhase.DOCUMENT_PREPARATION,
            status=WorkOrderStatus.DRAFT,
        )
        return self._repo.create(wo)

    def list_work_orders(self, project_id: UUID) -> Sequence[WorkOrderFamilyGroup]:
        work_orders = self._repo.list_by_project(project_id)
        if not work_orders:
            return []

        # 按 family_id 分组
        families: dict[UUID, list[WorkOrder]] = {}
        for wo in work_orders:
            families.setdefault(wo.family_id, []).append(wo)

        groups: list[WorkOrderFamilyGroup] = []
        for fid, versions in families.items():
            # 族内按 workflow_version DESC 排序
            versions.sort(key=lambda w: w.workflow_version, reverse=True)

            latest = versions[0]
            # 最新工作流版本 = 最大版本号（含已作废）
            latest_wv = max(v.workflow_version for v in versions)

            # 当前有效版本 = 最近一个已完成且未替代的
            current_effective: int | None = None
            completed = [v for v in versions if v.status == WorkOrderStatus.COMPLETED]
            if completed:
                completed.sort(key=lambda w: w.workflow_version, reverse=True)
                current_effective = completed[0].workflow_version

            groups.append(
                WorkOrderFamilyGroup(
                    family_id=fid,
                    name=latest.name,
                    user_business_version=latest.user_business_version,
                    latest_workflow_version=latest_wv,
                    current_effective_version=current_effective,
                    phase=latest.phase.value,
                    status=latest.status.value,
                    updated_at=latest.updated_at.isoformat() if latest.updated_at else "",
                    versions=versions,
                )
            )

        # 按 latest updated_at DESC 排序
        groups.sort(key=lambda g: g.updated_at, reverse=True)
        return groups

    def get_work_order(self, project_id: UUID, work_order_id: UUID) -> WorkOrder:
        wo = self._repo.get_by_id(project_id, work_order_id)
        if wo is None:
            raise NotFoundError(f"WorkOrder {work_order_id} 不存在")
        return wo
