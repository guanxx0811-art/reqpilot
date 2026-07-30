"""Requirement Registry 只读 API router。"""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from apps.api.dependencies import get_requirement_read_service
from apps.api.schemas.requirement import (
    ActionItemSummaryResponse,
    DecisionSummaryResponse,
    EvidenceSummaryResponse,
    IssueSummaryResponse,
    RequirementDetailResponse,
    RequirementSummaryResponse,
    RequirementVersionDetailResponse,
    RequirementVersionSummaryResponse,
    SourceWorkOrderReference,
)
from reqpilot.domain.errors import NotFoundError

router = APIRouter(prefix="/projects/{project_id}/requirements", tags=["requirements"])

_ERROR_RESPONSES: dict[int | str, dict[str, object]] = {
    404: {"description": "Not Found"},
    500: {"description": "Internal Server Error"},
}


@router.get("", response_model=list[RequirementSummaryResponse])
def list_requirements(
    project_id: UUID,
    svc: Annotated[Any, Depends(get_requirement_read_service)],
    requirement_type: str | None = Query(None, description="按需求类型过滤"),
    status: str | None = Query(None, description="按状态过滤"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[RequirementSummaryResponse]:
    """列出 Project 下所有 Requirement（只读）。"""
    try:
        summaries = svc.list_requirements(
            project_id=project_id,
            requirement_type=requirement_type,
            status=status,
            limit=limit,
            offset=offset,
        )
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return [
        RequirementSummaryResponse(
            id=s.id,
            project_id=s.project_id,
            origin_key=s.origin_key,
            status=s.status,
            requirement_type=s.requirement_type,
            title=s.title,
            risk_level=s.risk_level,
            current_version=s.current_version,
            created_at=s.created_at,
        )
        for s in summaries
    ]


@router.get("/{requirement_id}", response_model=RequirementDetailResponse)
def get_requirement(
    project_id: UUID,
    requirement_id: UUID,
    svc: Annotated[Any, Depends(get_requirement_read_service)],
) -> RequirementDetailResponse:
    """获取 Requirement 详情（含关联 Evidence、Issue、Decision、ActionItem）。"""
    try:
        detail = svc.get_requirement_detail(project_id, requirement_id)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e

    return RequirementDetailResponse(
        id=detail.id,
        project_id=detail.project_id,
        origin_key=detail.origin_key,
        status=detail.status,
        current_version=detail.current_version,
        latest_version=detail.latest_version,
        total_versions=detail.total_versions,
        created_at=detail.created_at,
        title=detail.title,
        description=detail.description,
        requirement_type=detail.requirement_type,
        user_role=detail.user_role,
        scenario=detail.scenario,
        expected_behavior=detail.expected_behavior,
        business_rules=detail.business_rules,
        acceptance_criteria=detail.acceptance_criteria,
        risk_level=detail.risk_level,
        confidence=detail.confidence,
        evidence=tuple(
            EvidenceSummaryResponse(
                evidence_id=e.evidence_id,
                relation=e.relation,
                text_snippet=e.text_snippet,
                reference=e.reference,
                chunk_index=e.chunk_index,
            )
            for e in detail.evidence
        ),
        issues=tuple(
            IssueSummaryResponse(
                issue_id=i.issue_id,
                category=i.category,
                severity=i.severity,
                status=i.status,
                title=i.title,
                origin_key=i.origin_key,
            )
            for i in detail.issues
        ),
        analysis_decisions=tuple(
            DecisionSummaryResponse(
                decision_id=d.decision_id,
                summary=d.summary,
                risk_level=d.risk_level,
                recommendation=d.recommendation,
            )
            for d in detail.analysis_decisions
        ),
        action_items=tuple(
            ActionItemSummaryResponse(
                action_item_id=a.action_item_id,
                description=a.description,
                status=a.status,
                source_issue_id=a.source_issue_id,
            )
            for a in detail.action_items
        ),
        source_work_order=(
            SourceWorkOrderReference(
                work_order_id=detail.source_work_order.work_order_id,
                workflow_version=detail.source_work_order.workflow_version,
                work_order_name=detail.source_work_order.work_order_name,
                work_order_status=detail.source_work_order.work_order_status,
            )
            if detail.source_work_order
            else None
        ),
        current_effective_version=detail.current_effective_version,
    )


@router.get(
    "/{requirement_id}/versions",
    response_model=list[RequirementVersionSummaryResponse],
)
def list_requirement_versions(
    project_id: UUID,
    requirement_id: UUID,
    svc: Annotated[Any, Depends(get_requirement_read_service)],
) -> list[RequirementVersionSummaryResponse]:
    """列出一个 Requirement 的全部历史版本——按 version_number 降序。"""
    try:
        summaries = svc.list_requirement_versions(project_id, requirement_id)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e

    return [
        RequirementVersionSummaryResponse(
            version_id=s.version_id,
            requirement_id=s.requirement_id,
            version_number=s.version_number,
            title=s.title,
            requirement_type=s.requirement_type,
            status=s.status,
            is_latest=s.is_latest,
            is_current_effective=s.is_current_effective,
            previous_version_id=s.previous_version_id,
            source_work_order=(
                SourceWorkOrderReference(
                    work_order_id=s.source_work_order.work_order_id,
                    workflow_version=s.source_work_order.workflow_version,
                    work_order_name=s.source_work_order.work_order_name,
                    work_order_status=s.source_work_order.work_order_status,
                )
                if s.source_work_order
                else None
            ),
            registry_action=s.registry_action,
            created_at=s.created_at,
        )
        for s in summaries
    ]


@router.get(
    "/{requirement_id}/versions/{version_number}",
    response_model=RequirementVersionDetailResponse,
)
def get_requirement_version(
    project_id: UUID,
    requirement_id: UUID,
    version_number: int,
    svc: Annotated[Any, Depends(get_requirement_read_service)],
) -> RequirementVersionDetailResponse:
    """获取单个 RequirementVersion 完整详情——历史只读。"""
    try:
        detail = svc.get_requirement_version_detail(project_id, requirement_id, version_number)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e

    return RequirementVersionDetailResponse(
        version_id=detail.version_id,
        requirement_id=detail.requirement_id,
        version_number=detail.version_number,
        title=detail.title,
        description=detail.description,
        requirement_type=detail.requirement_type,
        user_role=detail.user_role,
        scenario=detail.scenario,
        expected_behavior=detail.expected_behavior,
        business_rules=detail.business_rules,
        acceptance_criteria=detail.acceptance_criteria,
        risk_level=detail.risk_level,
        confidence=detail.confidence,
        status=detail.status,
        is_latest=detail.is_latest,
        is_current_effective=detail.is_current_effective,
        previous_version_id=detail.previous_version_id,
        source_work_order=(
            SourceWorkOrderReference(
                work_order_id=detail.source_work_order.work_order_id,
                workflow_version=detail.source_work_order.workflow_version,
                work_order_name=detail.source_work_order.work_order_name,
                work_order_status=detail.source_work_order.work_order_status,
            )
            if detail.source_work_order
            else None
        ),
        registry_action=detail.registry_action,
        created_at=detail.created_at,
    )
