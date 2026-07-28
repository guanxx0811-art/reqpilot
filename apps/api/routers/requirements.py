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
    )
