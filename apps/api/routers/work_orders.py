"""WorkOrder API router。"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from apps.api.dependencies import get_work_order_service
from apps.api.schemas.work_order import (
    WorkOrderCreate,
    WorkOrderFamilyGroupRead,
    WorkOrderRead,
)
from reqpilot.application.services.work_order_service import WorkOrderService
from reqpilot.domain.errors import NotFoundError, ValidationError
from reqpilot.domain.work_orders.entity import WorkOrder

router = APIRouter(prefix="/projects/{project_id}/work-orders", tags=["work_orders"])


def _wo_to_read(wo: WorkOrder) -> WorkOrderRead:
    return WorkOrderRead(
        id=wo.id,
        project_id=wo.project_id,
        family_id=wo.family_id,
        workflow_version=wo.workflow_version,
        name=wo.name,
        user_business_version=wo.user_business_version,
        phase=wo.phase,
        status=wo.status,
        original_requirement=wo.original_requirement,
        background=wo.background,
        ai_review_goal=wo.ai_review_goal,
        source_work_order_id=wo.source_work_order_id,
        current_review_run_id=wo.current_review_run_id,
        created_at=wo.created_at,  # type: ignore[arg-type]
        updated_at=wo.updated_at,  # type: ignore[arg-type]
    )


@router.post("", response_model=WorkOrderRead, status_code=201)
def create_work_order(
    project_id: UUID,
    body: WorkOrderCreate,
    service: Annotated[WorkOrderService, Depends(get_work_order_service)],
) -> WorkOrderRead:
    """创建需求工作单——默认文档准备阶段、草稿状态。"""
    try:
        wo = service.create_work_order(
            project_id=project_id,
            name=body.name,
            original_requirement=body.original_requirement,
            user_business_version=body.user_business_version,
            background=body.background,
            ai_review_goal=body.ai_review_goal,
        )
        return _wo_to_read(wo)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.get("", response_model=list[WorkOrderFamilyGroupRead])
def list_work_orders(
    project_id: UUID,
    service: Annotated[WorkOrderService, Depends(get_work_order_service)],
) -> list[WorkOrderFamilyGroupRead]:
    """按版本族分组列出工作单——默认展示最新版本，展开历史。"""
    groups = service.list_work_orders(project_id)
    return [
        WorkOrderFamilyGroupRead(
            family_id=g.family_id,
            name=g.name,
            user_business_version=g.user_business_version,
            latest_workflow_version=g.latest_workflow_version,
            current_effective_version=g.current_effective_version,
            phase=g.phase,
            status=g.status,
            updated_at=g.updated_at,
            versions=[_wo_to_read(v) for v in g.versions],
        )
        for g in groups
    ]


@router.get("/{work_order_id}", response_model=WorkOrderRead)
def get_work_order(
    project_id: UUID,
    work_order_id: UUID,
    service: Annotated[WorkOrderService, Depends(get_work_order_service)],
) -> WorkOrderRead:
    """获取单个工作单详情。"""
    try:
        wo = service.get_work_order(project_id, work_order_id)
        return _wo_to_read(wo)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
