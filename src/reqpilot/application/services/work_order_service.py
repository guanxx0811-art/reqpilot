"""WorkOrderService——需求工作单 CRUD 与列表分组。"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any
from uuid import UUID, uuid4

from reqpilot.application.ports.unit_of_work import UnitOfWork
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

    def re_review(self, project_id: UUID, work_order_id: UUID) -> WorkOrder:
        """从已完成的有效 WorkOrder 创建重评审版本。

        规则：
        - 源 WorkOrder 必须是已完成 (COMPLETED)
        - 源 WorkOrder 必须是该 family 的当前有效版本
        - 同一 family 不能有未完成版本（DB 约束保证）
        - 新版本 workflow_version = max(现有版本号) + 1
        - 继承：name, original_requirement, user_business_version, background, ai_review_goal
        """
        from reqpilot.domain.errors import ConflictError

        source = self._repo.get_by_id(project_id, work_order_id)
        if source is None:
            raise NotFoundError(f"WorkOrder {work_order_id} 不存在")

        if source.status is not WorkOrderStatus.COMPLETED:
            raise ConflictError("只有已完成的 WorkOrder 可以重新评审")

        # 检查是否为当前有效版本
        all_in_family = [
            w for w in self._repo.list_by_project(project_id) if w.family_id == source.family_id
        ]
        completed = [w for w in all_in_family if w.status is WorkOrderStatus.COMPLETED]
        if not completed:
            raise ConflictError("没有有效的已完成版本")
        completed.sort(key=lambda w: w.workflow_version, reverse=True)
        if completed[0].id != source.id:
            raise ConflictError("只有当前有效版本可以重新评审")

        next_version = self._repo.get_next_workflow_version(source.family_id)

        new_wo = WorkOrder(
            id=uuid4(),
            project_id=project_id,
            family_id=source.family_id,
            workflow_version=next_version,
            name=source.name,
            original_requirement=source.original_requirement,
            user_business_version=source.user_business_version,
            background=source.background,
            ai_review_goal=source.ai_review_goal,
            source_work_order_id=source.id,
            phase=WorkOrderPhase.DOCUMENT_PREPARATION,
            status=WorkOrderStatus.DRAFT,
        )
        return self._repo.create(new_wo)

    def get_family_versions(self, project_id: UUID, family_id: UUID) -> list[WorkOrder]:
        """获取同一版本族的所有版本（workflow_version DESC）。"""
        all_wos = self._repo.list_by_project(project_id)
        family_versions = [w for w in all_wos if w.family_id == family_id]
        family_versions.sort(key=lambda w: w.workflow_version, reverse=True)
        if not family_versions:
            raise NotFoundError(f"Family {family_id} 不存在或无版本")
        return family_versions

    def get_previous_version_reference(
        self,
        project_id: UUID,
        work_order_id: UUID,
        uow_factory: Callable[[], UnitOfWork] | None = None,
    ) -> dict[str, object]:
        """获取上版参考快照——只读。含 AI 结果、审核决定、登记结果。"""
        wo = self._repo.get_by_id(project_id, work_order_id)
        if wo is None:
            raise NotFoundError(f"WorkOrder {work_order_id} 不存在")
        if wo.source_work_order_id is None:
            raise NotFoundError("该版本无来源版本")

        source = self._repo.get_by_id(project_id, wo.source_work_order_id)
        if source is None:
            raise NotFoundError(f"来源 WorkOrder {wo.source_work_order_id} 不存在")

        ref: dict[str, Any] = {
            "source_work_order_id": str(source.id),
            "source_workflow_version": source.workflow_version,
            "source_user_business_version": source.user_business_version,
            "source_name": source.name,
            "source_phase": source.phase.value,
            "source_status": source.status.value,
            "source_completed_at": (source.updated_at.isoformat() if source.updated_at else None),
            "document_preparation": {
                "original_requirement": source.original_requirement,
                "background": source.background,
                "review_goal": source.ai_review_goal,
            },
            "ai_results": [],
            "human_review_decisions": [],
            "registration_results": [],
            "evidence": [],
        }

        # Gather AI results and decisions if uow_factory provided
        if uow_factory and source.current_review_run_id:
            uow = uow_factory()
            uow.__enter__()
            try:
                # AI candidates for the source review run
                reqs = uow.requirements.list_by_project(project_id, limit=500)
                for r in reqs:
                    if r.created_by_review_run_id != source.current_review_run_id:
                        continue
                    current_v = uow.requirements.get_current_version(project_id, r.id)
                    if current_v:
                        ref["ai_results"].append(
                            {
                                "requirement_id": str(r.id),
                                "title": current_v.title,
                                "description": current_v.description,
                                "requirement_type": current_v.requirement_type.value,
                                "risk_level": current_v.risk_level.value,
                            }
                        )
                # Decisions
                decisions = uow.work_order_review_decisions.list_by_review_run(
                    project_id, source.current_review_run_id
                )
                for d in decisions:
                    ref["human_review_decisions"].append(
                        {
                            "requirement_id": str(d.requirement_id),
                            "decision": d.decision.value,
                            "registry_action": d.registry_action.value
                            if d.registry_action
                            else None,
                            "target_requirement_id": (
                                str(d.target_requirement_id) if d.target_requirement_id else None
                            ),
                            "comment": d.comment,
                        }
                    )
                uow.commit()
            finally:
                uow.__exit__(None, None, None)

        return ref

    # ── 作废 ──

    def void_work_order(
        self,
        project_id: UUID,
        work_order_id: UUID,
        reason: str = "",
    ) -> WorkOrder:
        """安全作废未完成 WorkOrder。

        允许作废的状态：DRAFT, AI_REVIEW_QUEUED, AI_REVIEW_RUNNING,
        AI_REVIEW_PENDING_CONFIRMATION, AWAITING_HUMAN_REVIEW,
        HUMAN_REVIEW_IN_PROGRESS, REGISTRATION_FAILED。

        禁止作废：COMPLETED, CANCELLED, 非当前未完成版本。
        """
        from reqpilot.domain.errors import ConflictError

        wo = self._repo.get_by_id(project_id, work_order_id)
        if wo is None:
            raise NotFoundError(f"WorkOrder {work_order_id} 不存在")

        if wo.status.is_terminal:
            raise ConflictError("已完成或已作废的 WorkOrder 不能再次作废")

        # RUNNING → CANCELLING（需要 worker 安全停止）
        if wo.status is WorkOrderStatus.AI_REVIEW_RUNNING:
            object.__setattr__(wo, "status", WorkOrderStatus.CANCELLING)
        else:
            object.__setattr__(wo, "status", WorkOrderStatus.CANCELLED)
            object.__setattr__(wo, "phase", WorkOrderPhase.DOCUMENT_PREPARATION)

        return self._repo.update(wo)

    def get_cancellation_status(self, project_id: UUID, work_order_id: UUID) -> dict[str, object]:
        """查询作废/取消状态。"""
        wo = self._repo.get_by_id(project_id, work_order_id)
        if wo is None:
            raise NotFoundError(f"WorkOrder {work_order_id} 不存在")
        return {
            "work_order_id": str(wo.id),
            "status": wo.status.value,
            "is_cancelled": wo.status is WorkOrderStatus.CANCELLED,
            "is_cancelling": wo.status is WorkOrderStatus.CANCELLING,
        }
