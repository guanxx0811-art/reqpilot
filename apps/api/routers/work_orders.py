"""WorkOrder API router——Phase 10A-1 + 10A-2 endpoints。"""

from __future__ import annotations

from typing import Annotated, Any, cast
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from apps.api.dependencies import (
    get_uow_factory,
    get_work_order_ai_service,
    get_work_order_edit_lock_service,
    get_work_order_registration_service,
    get_work_order_review_service,
    get_work_order_service,
)
from apps.api.schemas.edit_lock import (
    EditLockAcquireQuery,
    EditLockGetQuery,
    EditLockHeartbeatQuery,
    EditLockReleaseQuery,
)
from apps.api.schemas.work_order import (
    WorkOrderCreate,
    WorkOrderFamilyGroupRead,
    WorkOrderRead,
)
from apps.api.schemas.work_order_ai import (
    AIReviewDetailResponse,
    AIReviewListItem,
    DocumentPreparationUpdate,
    DocumentVersionSimpleInfo,
    EvidenceItem,
    RequirementResult,
    SourceDocumentVersion,
    StartAIReviewResponse,
    UpdateAIResultsRequest,
)
from apps.api.schemas.work_order_review import (
    RegistrationResultResponse,
    RegistrationSummaryResponse,
    ReviewDetailResponse,
    SubmitDecisionsRequest,
    SubmitDecisionsResponse,
)
from reqpilot.application.services.work_order_ai_service import (
    SaveDocumentPreparationInput,
)
from reqpilot.application.services.work_order_edit_lock_service import LockInfo
from reqpilot.application.services.work_order_registration_service import (
    WorkOrderRegistrationService,
)
from reqpilot.application.services.work_order_review_service import (
    ReviewDecisionInput,
    WorkOrderReviewService,
)
from reqpilot.application.services.work_order_service import WorkOrderService
from reqpilot.domain.errors import ConflictError, NotFoundError, ValidationError
from reqpilot.domain.work_orders.edited_content_snapshot import EditedContentSnapshot
from reqpilot.domain.work_orders.entity import WorkOrder

router = APIRouter(prefix="/projects/{project_id}/work-orders", tags=["work_orders"])

_ERROR_RESPONSES: dict[int | str, dict[str, object]] = {
    404: {"description": "Not Found"},
    409: {"description": "Conflict"},
    422: {"description": "Validation Error"},
    503: {"description": "Service Unavailable"},
}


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
        row_version=wo.row_version,
        created_at=wo.created_at,  # type: ignore[arg-type]
        updated_at=wo.updated_at,  # type: ignore[arg-type]
    )


# ═══════════════════════════════════════════════════════════
# Phase 10A-1 端点
# ═══════════════════════════════════════════════════════════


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


@router.get(
    "/{work_order_id}/lifecycle",
    response_model=dict,
    responses=_ERROR_RESPONSES,
)
def get_work_order_lifecycle(
    project_id: UUID,
    work_order_id: UUID,
    service: Annotated[WorkOrderService, Depends(get_work_order_service)],
    lock_service: Annotated[object, Depends(get_work_order_edit_lock_service)],
    client_session_id: str | None = Query(default=None),
) -> dict[str, Any]:
    """获取 WorkOrder 完整生命周期详情。"""
    try:
        wo = service.get_work_order(project_id, work_order_id)
        # Compute lifecycle fields
        all_in_family = [
            w for w in service._repo.list_by_project(project_id) if w.family_id == wo.family_id
        ]
        latest_wv = (
            max(w.workflow_version for w in all_in_family) if all_in_family else wo.workflow_version
        )
        is_latest = wo.workflow_version == latest_wv
        completed = [w for w in all_in_family if w.status.value == "completed"]
        current_effective = None
        if completed:
            completed.sort(key=lambda w: w.workflow_version, reverse=True)
            current_effective = completed[0].workflow_version
        is_current_effective = current_effective == wo.workflow_version
        has_unfinished = any(w.status.is_incomplete for w in all_in_family)
        unfinished_id = next((str(w.id) for w in all_in_family if w.status.is_incomplete), None)
        can_edit = not wo.status.is_terminal
        can_re_review = wo.status.value == "completed" and is_current_effective
        can_void = not wo.status.is_terminal

        # Stage permissions
        stage_permissions = {
            "document_preparation": {
                "state": "current" if wo.phase.value == "document_preparation" else "locked",
                "can_save": wo.phase.value == "document_preparation" and can_edit,
                "can_submit": wo.phase.value == "document_preparation" and can_edit,
            },
            "ai_review": {
                "state": "current" if wo.phase.value == "ai_review" else "locked",
                "can_edit_results": wo.phase.value == "ai_review" and can_edit,
                "can_run_again": wo.phase.value == "ai_review" and can_edit,
                "can_submit_human_review": wo.phase.value == "ai_review" and can_edit,
            },
            "human_review": {
                "state": "current" if wo.phase.value == "human_review" else "locked",
                "can_save_decisions": wo.phase.value == "human_review" and can_edit,
                "can_complete_review": wo.phase.value == "human_review",
            },
            "requirement_registration": {
                "state": "current" if wo.phase.value == "requirement_registration" else "locked",
                "can_retry_registration": wo.phase.value == "requirement_registration"
                and wo.status.value == "registration_failed",
            },
        }

        return {
            "id": str(wo.id),
            "project_id": str(wo.project_id),
            "family_id": str(wo.family_id),
            "workflow_version": wo.workflow_version,
            "user_business_version": wo.user_business_version,
            "source_work_order_id": str(wo.source_work_order_id)
            if wo.source_work_order_id
            else None,
            "phase": wo.phase.value,
            "status": wo.status.value,
            "row_version": wo.row_version,
            "is_latest_version": is_latest,
            "is_current_effective_version": is_current_effective,
            "has_unfinished_version": has_unfinished,
            "unfinished_work_order_id": unfinished_id,
            "can_edit": can_edit,
            "can_re_review": can_re_review,
            "can_void": can_void,
            "readonly_reason": None if can_edit else f"状态为 {wo.status.value}",
            "edit_lock": _get_edit_lock_status(
                lock_service, project_id, work_order_id, client_session_id or ""
            ),
            "cancellation": _get_cancellation_info(service, project_id, work_order_id),
            "current_review_run": (
                str(wo.current_review_run_id) if wo.current_review_run_id else None
            ),
            "registration_summary": None,
            "stage_permissions": stage_permissions,
            "previous_version_reference_available": wo.source_work_order_id is not None,
            "created_at": wo.created_at.isoformat() if wo.created_at else None,
            "updated_at": wo.updated_at.isoformat() if wo.updated_at else None,
        }
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


# ═══════════════════════════════════════════════════════════
# Phase 10A-4 端点：重新评审与版本族
# ═══════════════════════════════════════════════════════════


@router.post(
    "/{work_order_id}/re-review",
    response_model=WorkOrderRead,
    status_code=201,
    responses=_ERROR_RESPONSES,
)
def re_review_work_order(
    project_id: UUID,
    work_order_id: UUID,
    service: Annotated[WorkOrderService, Depends(get_work_order_service)],
) -> WorkOrderRead:
    """从已完成有效版本创建重新评审——生成新的 workflow_version。"""
    try:
        wo = service.re_review(project_id, work_order_id)
        return _wo_to_read(wo)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ConflictError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.get(
    "/families/{family_id}/versions",
    response_model=list[WorkOrderRead],
    responses=_ERROR_RESPONSES,
)
def get_family_versions(
    project_id: UUID,
    family_id: UUID,
    service: Annotated[WorkOrderService, Depends(get_work_order_service)],
) -> list[WorkOrderRead]:
    """获取同一版本族的所有版本。"""
    try:
        versions = service.get_family_versions(project_id, family_id)
        return [_wo_to_read(v) for v in versions]
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.get(
    "/{work_order_id}/previous-version-reference",
    response_model=dict,
    responses=_ERROR_RESPONSES,
)
def get_previous_version_reference(
    project_id: UUID,
    work_order_id: UUID,
    service: Annotated[WorkOrderService, Depends(get_work_order_service)],
) -> dict[str, Any]:
    """获取上版参考快照——只读。"""
    try:
        return service.get_previous_version_reference(project_id, work_order_id)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.post(
    "/{work_order_id}/void",
    response_model=WorkOrderRead,
    responses=_ERROR_RESPONSES,
)
def void_work_order(
    project_id: UUID,
    work_order_id: UUID,
    service: Annotated[WorkOrderService, Depends(get_work_order_service)],
) -> WorkOrderRead:
    """安全作废未完成 WorkOrder。"""
    try:
        wo = service.void_work_order(project_id, work_order_id)
        return _wo_to_read(wo)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ConflictError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e


@router.get(
    "/{work_order_id}/cancellation-status",
    response_model=dict,
    responses=_ERROR_RESPONSES,
)
def get_cancellation_status(
    project_id: UUID,
    work_order_id: UUID,
    service: Annotated[WorkOrderService, Depends(get_work_order_service)],
) -> dict[str, Any]:
    """查询作废/取消状态。"""
    try:
        return service.get_cancellation_status(project_id, work_order_id)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


# ═══════════════════════════════════════════════════════════
# Phase 10A-4 端点：编辑锁
# ═══════════════════════════════════════════════════════════


@router.post(
    "/{work_order_id}/edit-lock",
    response_model=dict,
    responses=_ERROR_RESPONSES,
)
def acquire_edit_lock(
    project_id: UUID,
    work_order_id: UUID,
    query: Annotated[EditLockAcquireQuery, Depends()],
    lock_service: Annotated[object, Depends(get_work_order_edit_lock_service)],
) -> dict[str, Any]:
    """获取编辑锁。"""
    try:
        from reqpilot.application.services.work_order_edit_lock_service import (
            WorkOrderEditLockService,
        )

        assert isinstance(lock_service, WorkOrderEditLockService)
        info = lock_service.acquire(project_id, work_order_id, query.client_session_id)
        return _lock_info_to_dict(info)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ConflictError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.get(
    "/{work_order_id}/edit-lock",
    response_model=dict,
    responses=_ERROR_RESPONSES,
)
def get_edit_lock(
    project_id: UUID,
    work_order_id: UUID,
    query: Annotated[EditLockGetQuery, Depends()],
    lock_service: Annotated[object, Depends(get_work_order_edit_lock_service)],
) -> dict[str, Any]:
    """查询编辑锁状态。"""
    try:
        from reqpilot.application.services.work_order_edit_lock_service import (
            WorkOrderEditLockService,
        )

        assert isinstance(lock_service, WorkOrderEditLockService)
        info = lock_service.get(project_id, work_order_id, query.client_session_id)
        return _lock_info_to_dict(info)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.post(
    "/{work_order_id}/edit-lock/heartbeat",
    response_model=dict,
    responses=_ERROR_RESPONSES,
)
def heartbeat_edit_lock(
    project_id: UUID,
    work_order_id: UUID,
    query: Annotated[EditLockHeartbeatQuery, Depends()],
    lock_service: Annotated[object, Depends(get_work_order_edit_lock_service)],
) -> dict[str, Any]:
    """编辑锁心跳续期。"""
    try:
        from reqpilot.application.services.work_order_edit_lock_service import (
            WorkOrderEditLockService,
        )

        assert isinstance(lock_service, WorkOrderEditLockService)
        info = lock_service.heartbeat(
            project_id, work_order_id, query.client_session_id, query.lock_token
        )
        return _lock_info_to_dict(info)
    except (NotFoundError, ValueError) as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ConflictError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e


@router.delete(
    "/{work_order_id}/edit-lock",
    response_model=dict,
    responses=_ERROR_RESPONSES,
)
def release_edit_lock(
    project_id: UUID,
    work_order_id: UUID,
    query: Annotated[EditLockReleaseQuery, Depends()],
    lock_service: Annotated[object, Depends(get_work_order_edit_lock_service)],
) -> dict[str, Any]:
    """释放编辑锁。幂等 DELETE：重复释放返回 200。"""
    try:
        from reqpilot.application.services.work_order_edit_lock_service import (
            WorkOrderEditLockService,
        )

        assert isinstance(lock_service, WorkOrderEditLockService)
        info = lock_service.release(
            project_id, work_order_id, query.client_session_id, query.lock_token
        )
        return _lock_info_to_dict(info)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ConflictError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


def _get_edit_lock_status(
    lock_service: Any,
    project_id: UUID,
    work_order_id: UUID,
    client_session_id: str = "",
) -> dict[str, Any] | None:
    try:
        from reqpilot.application.services.work_order_edit_lock_service import (
            WorkOrderEditLockService,
        )

        info = lock_service.get(project_id, work_order_id, client_session_id)
        if isinstance(lock_service, WorkOrderEditLockService):
            pass
        return _lock_info_to_dict(info)
    except Exception:
        return None


def _get_cancellation_info(
    service: WorkOrderService, project_id: UUID, work_order_id: UUID
) -> dict[str, Any] | None:
    try:
        return service.get_cancellation_status(project_id, work_order_id)
    except Exception:
        return None


def _lock_info_to_dict(info: LockInfo) -> dict[str, Any]:
    return {
        "work_order_id": str(info.work_order_id),
        "client_session_id": info.client_session_id,
        "lock_token": str(info.lock_token) if info.lock_token else None,
        "acquired_at": info.acquired_at,
        "heartbeat_at": info.heartbeat_at,
        "expires_at": info.expires_at,
        "is_owner": info.is_owner,
        "is_expired": info.is_expired,
        "readonly_reason": info.readonly_reason,
    }


# ═══════════════════════════════════════════════════════════
# Phase 10A-2 端点：文档准备
# ═══════════════════════════════════════════════════════════


@router.patch(
    "/{work_order_id}",
    response_model=WorkOrderRead,
    responses=_ERROR_RESPONSES,
)
def save_document_preparation(
    project_id: UUID,
    work_order_id: UUID,
    body: DocumentPreparationUpdate,
    service: Annotated[WorkOrderService, Depends(get_work_order_service)],
    ai_service: Annotated[object, Depends(get_work_order_ai_service)],
) -> WorkOrderRead:
    """保存文档准备阶段输入——不推进阶段。"""
    try:
        entries = None
        if body.document_versions is not None:
            entries = [(e.document_id, e.document_version_id) for e in body.document_versions]

        request_id = UUID(body.request_id) if body.request_id else None
        input = SaveDocumentPreparationInput(
            project_id=project_id,
            work_order_id=work_order_id,
            name=body.name,
            original_requirement=body.original_requirement,
            user_business_version=body.user_business_version,
            background=body.background,
            ai_review_goal=body.ai_review_goal,
            document_version_entries=entries,
            expected_row_version=body.expected_row_version,
            lock_token=body.lock_token,
            request_id=request_id,
        )
        from reqpilot.application.services.work_order_ai_service import WorkOrderAIService

        assert isinstance(ai_service, WorkOrderAIService)
        wo = ai_service.save_document_preparation(input)
        return _wo_to_read(wo)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ConflictError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.get(
    "/{work_order_id}/document-versions",
    response_model=list[DocumentVersionSimpleInfo],
    responses=_ERROR_RESPONSES,
)
def get_work_order_document_versions(
    project_id: UUID,
    work_order_id: UUID,
    ai_service: Annotated[object, Depends(get_work_order_ai_service)],
) -> list[DocumentVersionSimpleInfo]:
    """获取工作单关联的文档版本列表。"""
    try:
        from reqpilot.application.services.work_order_ai_service import WorkOrderAIService

        assert isinstance(ai_service, WorkOrderAIService)
        versions = ai_service.get_document_versions(project_id, work_order_id)
        return [
            DocumentVersionSimpleInfo(
                document_id=str(v["document_id"]),
                document_version_id=str(v["document_version_id"]),
                filename=cast(str | None, v.get("filename")),
                document_type=cast(str | None, v.get("document_type")),
                version_number=cast(int | None, v.get("version_number")),
            )
            for v in versions
        ]
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


# ═══════════════════════════════════════════════════════════
# Phase 10A-2 端点：AI 评审
# ═══════════════════════════════════════════════════════════


@router.post(
    "/{work_order_id}/ai-reviews",
    response_model=StartAIReviewResponse,
    status_code=201,
    responses=_ERROR_RESPONSES,
)
def start_ai_review(
    project_id: UUID,
    work_order_id: UUID,
    ai_service: Annotated[object, Depends(get_work_order_ai_service)],
) -> StartAIReviewResponse:
    """提交并开始 AI 评审——创建 ReviewRun + WorkflowExecution + fake 执行。"""
    try:
        from reqpilot.application.services.work_order_ai_service import WorkOrderAIService

        assert isinstance(ai_service, WorkOrderAIService)
        result = ai_service.start_ai_review(project_id, work_order_id)
        return StartAIReviewResponse(
            review_run_id=result.review_run_id,
            workflow_execution_id=result.workflow_execution_id,
            review_run_status=result.review_run_status,
            workflow_status=result.workflow_status,
            requirements_count=result.requirements_count,
        )
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ConflictError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.get(
    "/{work_order_id}/ai-reviews",
    response_model=list[AIReviewListItem],
    responses=_ERROR_RESPONSES,
)
def list_ai_reviews(
    project_id: UUID,
    work_order_id: UUID,
    ai_service: Annotated[object, Depends(get_work_order_ai_service)],
) -> list[AIReviewListItem]:
    """列出工作单的所有 AI 评审（含当前及历史）。"""
    try:
        from reqpilot.application.services.work_order_ai_service import WorkOrderAIService

        assert isinstance(ai_service, WorkOrderAIService)
        reviews = ai_service.list_ai_reviews(project_id, work_order_id)
        return [
            AIReviewListItem(
                review_run_id=r.review_run_id,
                status=r.status,
                workflow_execution_id=r.workflow_execution_id,
                workflow_status=r.workflow_status,
                review_goal=r.review_goal,
                created_at=r.created_at,
                completed_at=r.completed_at,
                is_current=r.is_current,
                requirements_count=r.requirements_count,
            )
            for r in reviews
        ]
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.get(
    "/{work_order_id}/ai-reviews/{review_run_id}",
    response_model=AIReviewDetailResponse,
    responses=_ERROR_RESPONSES,
)
def get_ai_review_detail(
    project_id: UUID,
    work_order_id: UUID,
    review_run_id: UUID,
    ai_service: Annotated[object, Depends(get_work_order_ai_service)],
) -> AIReviewDetailResponse:
    """获取单个 AI 评审详情——含文档快照和需求列表。"""
    try:
        from reqpilot.application.services.work_order_ai_service import WorkOrderAIService

        assert isinstance(ai_service, WorkOrderAIService)
        detail = ai_service.get_ai_review_detail(project_id, work_order_id, review_run_id)
        return AIReviewDetailResponse(
            review_run_id=detail.review_run_id,
            status=detail.status,
            workflow_execution_id=detail.workflow_execution_id,
            workflow_status=detail.workflow_status,
            review_goal=detail.review_goal,
            created_at=detail.created_at,
            completed_at=detail.completed_at,
            source_document_versions=[
                SourceDocumentVersion(
                    document_id=str(s["document_id"]),
                    document_version_id=str(s["document_version_id"]),
                    ordinal=(o if isinstance(o := s.get("ordinal", 0), int) else 0),
                    filename=cast(str | None, s.get("filename")),
                )
                for s in detail.source_document_versions
            ],
            requirements=[
                RequirementResult(
                    requirement_id=str(r["requirement_id"]),
                    origin_key=str(r["origin_key"]),
                    title=str(r["title"]),
                    description=str(r["description"]) if r.get("description") else None,
                    requirement_type=str(r["requirement_type"]),
                    user_role=str(r["user_role"]) if r.get("user_role") else None,
                    scenario=str(r["scenario"]) if r.get("scenario") else None,
                    expected_behavior=str(r["expected_behavior"])
                    if r.get("expected_behavior")
                    else None,
                    business_rules=(
                        list(r["business_rules"])  # type: ignore[call-overload]
                        if isinstance(r.get("business_rules"), list)
                        else []
                    ),
                    acceptance_criteria=(
                        list(r["acceptance_criteria"])  # type: ignore[call-overload]
                        if isinstance(r.get("acceptance_criteria"), list)
                        else []
                    ),
                    risk_level=str(r["risk_level"]),
                    confidence=float(r["confidence"]) if r.get("confidence") is not None else None,  # type: ignore[arg-type]
                    status=str(r["status"]),
                    evidence=[
                        EvidenceItem(
                            evidence_id=str(ev["evidence_id"]),
                            document_id=str(ev["document_id"]),
                            document_version_id=str(ev["document_version_id"]),
                            text_snippet=str(ev["text_snippet"]),
                            reference=str(ev["reference"]),
                            relation=str(ev["relation"]),
                        )
                        for ev in cast(
                            list[dict[str, object]],
                            r.get("evidence") if isinstance(r.get("evidence"), list) else [],
                        )
                    ],
                )
                for r in detail.requirements
            ],
        )
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.patch(
    "/{work_order_id}/ai-reviews/{review_run_id}/results",
    response_model=dict[str, str],
    responses=_ERROR_RESPONSES,
)
def update_ai_results(
    project_id: UUID,
    work_order_id: UUID,
    review_run_id: UUID,
    body: UpdateAIResultsRequest,
    ai_service: Annotated[object, Depends(get_work_order_ai_service)],
) -> dict[str, str]:
    """保存人工编辑后的 AI 结果。"""
    try:
        from reqpilot.application.services.work_order_ai_service import WorkOrderAIService

        assert isinstance(ai_service, WorkOrderAIService)
        ai_service.update_ai_results(
            project_id,
            work_order_id,
            review_run_id,
            body.requirements,
            expected_row_version=body.expected_row_version,
            lock_token=body.lock_token,
        )
        return {"status": "ok", "row_version": str(body.expected_row_version or 0)}
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ConflictError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.post(
    "/{work_order_id}/ai-reviews/{review_run_id}/select",
    response_model=WorkOrderRead,
    responses=_ERROR_RESPONSES,
)
def select_review_run(
    project_id: UUID,
    work_order_id: UUID,
    review_run_id: UUID,
    ai_service: Annotated[object, Depends(get_work_order_ai_service)],
) -> WorkOrderRead:
    """选择当前有效 ReviewRun。"""
    try:
        from reqpilot.application.services.work_order_ai_service import WorkOrderAIService

        assert isinstance(ai_service, WorkOrderAIService)
        wo = ai_service.select_review_run(project_id, work_order_id, review_run_id)
        return _wo_to_read(wo)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ConflictError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


# ═══════════════════════════════════════════════════════════
# Phase 10A-2 端点：提交人工审核
# ═══════════════════════════════════════════════════════════


@router.post(
    "/{work_order_id}/submit-human-review",
    response_model=WorkOrderRead,
    responses=_ERROR_RESPONSES,
)
def submit_for_human_review(
    project_id: UUID,
    work_order_id: UUID,
    ai_service: Annotated[object, Depends(get_work_order_ai_service)],
) -> WorkOrderRead:
    """提交人工审核——锁定文档准备和 AI 评审阶段。"""
    try:
        from reqpilot.application.services.work_order_ai_service import WorkOrderAIService

        assert isinstance(ai_service, WorkOrderAIService)
        wo = ai_service.submit_for_human_review(project_id, work_order_id)
        return _wo_to_read(wo)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ConflictError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


# ═══════════════════════════════════════════════════════════
# Phase 10A-3 端点：人工审核决定
# ═══════════════════════════════════════════════════════════


@router.get(
    "/{work_order_id}/review-detail",
    response_model=ReviewDetailResponse,
    responses=_ERROR_RESPONSES,
)
def get_review_detail(
    project_id: UUID,
    work_order_id: UUID,
    review_service: Annotated[WorkOrderReviewService, Depends(get_work_order_review_service)],
) -> ReviewDetailResponse:
    """获取人工审核详情：当前候选 + 已保存决定。"""
    try:
        detail = review_service.get_review_detail(project_id, work_order_id)
        return ReviewDetailResponse(
            phase=str(detail["phase"]),
            status=str(detail["status"]),
            current_review_run_id=str(detail["current_review_run_id"])
            if detail.get("current_review_run_id")
            else None,
            ai_candidates=detail.get("ai_candidates", []),  # type: ignore[arg-type]
            saved_decisions=detail.get("saved_decisions", []),  # type: ignore[arg-type]
        )
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.post(
    "/{work_order_id}/review-decisions",
    response_model=SubmitDecisionsResponse,
    status_code=201,
    responses=_ERROR_RESPONSES,
)
def save_review_decisions(
    project_id: UUID,
    work_order_id: UUID,
    body: SubmitDecisionsRequest,
    review_service: Annotated[WorkOrderReviewService, Depends(get_work_order_review_service)],
) -> SubmitDecisionsResponse:
    """保存人工审核决定——支持部分保存，不推进阶段。"""
    try:
        inputs = [
            ReviewDecisionInput(
                requirement_id=e.requirement_id,
                decision=e.decision,
                edited_content_snapshot=(
                    EditedContentSnapshot.model_validate(e.edited_content.model_dump(mode="json"))
                    if e.edited_content
                    else None
                ),
                clarification_note=e.clarification_note,
                rejection_reason=e.rejection_reason,
                registry_action=e.registry_action,
                target_requirement_id=e.target_requirement_id,
                comment=e.comment,
            )
            for e in body.decisions
        ]
        result = review_service.save_decisions(
            project_id=project_id,
            work_order_id=work_order_id,
            decisions_input=inputs,
            submission_id=body.submission_id,
            actor_id=body.actor_id,
            expected_row_version=body.expected_row_version,
            lock_token=body.lock_token,
        )
        return SubmitDecisionsResponse(
            accepted_count=result.accepted_count,
            idempotent=result.idempotent,
            work_order_status=result.work_order_status,
            work_order_phase=result.work_order_phase,
        )
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ConflictError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.post(
    "/{work_order_id}/complete-review",
    response_model=RegistrationResultResponse,
    responses=_ERROR_RESPONSES,
)
def complete_review_and_register(
    project_id: UUID,
    work_order_id: UUID,
    registration_service: Annotated[
        WorkOrderRegistrationService, Depends(get_work_order_registration_service)
    ],
) -> RegistrationResultResponse:
    """完成审核并提交——校验全部决定，自动记入需求登记表。"""
    try:
        result = registration_service.submit_and_register(project_id, work_order_id)
        return RegistrationResultResponse(
            confirmed_count=result.confirmed_count,
            confirmed_after_edit_count=result.confirmed_after_edit_count,
            clarification_required_count=result.clarification_required_count,
            rejected_count=result.rejected_count,
            create_new_count=result.create_new_count,
            update_existing_count=result.update_existing_count,
            no_longer_applicable_count=result.no_longer_applicable_count,
            failed_entries=result.failed_entries,
            work_order_status=result.work_order_status,
            work_order_phase=result.work_order_phase,
        )
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ConflictError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.post(
    "/{work_order_id}/retry-registration",
    response_model=RegistrationResultResponse,
    responses=_ERROR_RESPONSES,
)
def retry_registration(
    project_id: UUID,
    work_order_id: UUID,
    registration_service: Annotated[
        WorkOrderRegistrationService, Depends(get_work_order_registration_service)
    ],
) -> RegistrationResultResponse:
    """重新记入需求登记表——仅 REGISTRATION_FAILED 状态允许。"""
    try:
        result = registration_service.retry_registration(project_id, work_order_id)
        return RegistrationResultResponse(
            confirmed_count=result.confirmed_count,
            confirmed_after_edit_count=result.confirmed_after_edit_count,
            clarification_required_count=result.clarification_required_count,
            rejected_count=result.rejected_count,
            create_new_count=result.create_new_count,
            update_existing_count=result.update_existing_count,
            no_longer_applicable_count=result.no_longer_applicable_count,
            failed_entries=result.failed_entries,
            work_order_status=result.work_order_status,
            work_order_phase=result.work_order_phase,
        )
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ConflictError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.get(
    "/{work_order_id}/registration-result",
    response_model=RegistrationSummaryResponse,
    responses=_ERROR_RESPONSES,
)
def get_registration_result(
    project_id: UUID,
    work_order_id: UUID,
    registration_service: Annotated[
        WorkOrderRegistrationService, Depends(get_work_order_registration_service)
    ],
) -> RegistrationSummaryResponse:
    """查看登记结果摘要。"""
    try:
        result = registration_service.get_registration_result(project_id, work_order_id)
        return RegistrationSummaryResponse(
            phase=str(result["phase"]),
            status=str(result["status"]),
            current_review_run_id=str(result["current_review_run_id"])
            if result.get("current_review_run_id")
            else None,
            counts=result.get("counts", {}),  # type: ignore[arg-type]
        )
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


# ── Phase 10B1-E：WorkOrder Story Snapshots ──


snapshot_router = APIRouter(prefix="/work-orders", tags=["work_order_snapshots"])


@snapshot_router.get(
    "/{work_order_id}/story-snapshots",
    response_model=list[dict[str, object]],
)
def get_work_order_story_snapshots(
    work_order_id: UUID,
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> list[dict[str, object]]:
    results: list[dict[str, object]] = []
    with uow_factory() as uow:
        snapshots = uow.work_order_story_snapshots.list_by_work_order(work_order_id)
        for snap in snapshots:
            results.append(
                {
                    "id": str(snap.id),
                    "work_order_id": str(snap.work_order_id),
                    "story_id": str(snap.story_id),
                    "story_version_id": str(snap.story_version_id),
                    "story_number": snap.story_number,
                    "snapshot_schema_version": snap.snapshot_schema_version,
                    "title": snap.snapshot_payload.title,
                    "version_number": snap.snapshot_payload.version_number,
                    "snapshot_checksum": snap.snapshot_checksum,
                    "contains_assumptions": snap.snapshot_payload.contains_assumptions,
                    "source_ref_count": len(snap.source_refs_snapshot.items),
                    "created_at": snap.created_at.isoformat() if snap.created_at else None,
                }
            )
    return results
