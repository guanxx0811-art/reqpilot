"""P5-B5 Review Workflow API router。"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from apps.api.dependencies import get_review_workflow_service, get_uow_factory
from reqpilot.application.review.retry_review_execution_service import (
    RetryExecutionInput,
    RetryReviewExecutionService,
)
from reqpilot.application.review.review_workflow_service import (
    StartWorkflowInput,
)
from reqpilot.domain.errors import ConflictError, NotFoundError, ValidationError
from reqpilot.domain.reviews.review_decision import HumanReviewDecision
from reqpilot.domain.reviews.workflow_execution import WorkflowExecutionStatus
from reqpilot.infrastructure.database.models.review_run import ReviewRunRecord
from reqpilot.infrastructure.database.session import SessionDep

# ── ReviewRun 列表（只读）──

review_run_list_router = APIRouter(prefix="/projects/{project_id}/review-runs", tags=["reviews"])


class ReviewRunSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: UUID
    project_id: UUID
    review_goal: str | None
    status: str
    created_at: datetime | None
    updated_at: datetime | None
    started_at: datetime | None
    completed_at: datetime | None


@review_run_list_router.get("", response_model=list[ReviewRunSummaryResponse])
def list_review_runs(
    project_id: UUID,
    session: SessionDep,
) -> list[ReviewRunSummaryResponse]:
    """列出 Project 下所有 ReviewRun（只读，按创建时间倒序）。"""
    from sqlalchemy import select

    stmt = (
        select(ReviewRunRecord)
        .where(ReviewRunRecord.project_id == project_id)
        .order_by(ReviewRunRecord.created_at.desc())
        .limit(50)
    )
    records = session.execute(stmt).scalars().all()
    return [
        ReviewRunSummaryResponse(
            id=r.id,
            project_id=r.project_id,
            review_goal=r.review_goal,
            status=r.status,
            created_at=r.created_at,
            updated_at=r.updated_at,
            started_at=r.started_at,
            completed_at=r.completed_at,
        )
        for r in records
    ]


router = APIRouter(prefix="/projects/{project_id}/review-runs/{review_run_id}", tags=["reviews"])


# ── Request / Response Schemas ──


class EnqueueRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID


class EnqueueResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workflow_execution_id: UUID
    status: str
    idempotent: bool


class StatusResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workflow_execution_id: UUID
    workflow_status: str
    review_run_status: str
    requires_human_review: bool
    decision_id: UUID | None = None
    safe_error_code: str | None = None


class DecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    submission_id: UUID
    decision: str = Field(..., pattern="^(approve|reject)$")
    comment: str | None = Field(None, max_length=2000)
    actor_id: str | None = Field(None, max_length=128)


class DecisionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision_id: UUID
    submission_id: UUID
    decision: str
    idempotent: bool
    workflow_status: str


class RetryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID


class RetryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workflow_execution_id: UUID
    status: str
    idempotent: bool


# ── Error schema registration ──

_ERROR_RESPONSES: dict[int | str, dict[str, object]] = {
    404: {"description": "Not Found"},
    409: {"description": "Conflict"},
    422: {"description": "Validation Error"},
    500: {"description": "Internal Server Error"},
    503: {"description": "Service Unavailable"},
}


# ── Routes ──


@router.post(
    "/workflow-executions",
    status_code=status.HTTP_202_ACCEPTED,
    responses=_ERROR_RESPONSES,
)
def enqueue_workflow(
    project_id: UUID,
    review_run_id: UUID,
    body: EnqueueRequest,
) -> EnqueueResponse:
    """将 ReviewRun 入队，由 Worker 异步执行。"""
    svc = get_review_workflow_service()
    try:
        result = svc.start_workflow(
            StartWorkflowInput(
                project_id=project_id,
                review_run_id=review_run_id,
                workflow_execution_id=body.request_id,
            )
        )
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail="Project or ReviewRun not found") from e
    except (ConflictError, ValidationError) as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=422, detail=str(e)) from e

    return EnqueueResponse(
        workflow_execution_id=result.workflow_execution_id,
        status=result.execution_status.value,
        idempotent=False,
    )


@router.get(
    "/workflow-executions/{workflow_execution_id}",
    responses=_ERROR_RESPONSES,
)
def get_workflow_status(
    project_id: UUID,
    review_run_id: UUID,
    workflow_execution_id: UUID,
) -> StatusResponse:
    """查询 Workflow 当前状态（从 PostgreSQL 权威状态读取）。"""
    svc = get_review_workflow_service()
    result = svc.get_status(project_id, workflow_execution_id)
    if result is None or result.review_run_status is None:
        raise HTTPException(status_code=404, detail="Workflow execution not found")

    return StatusResponse(
        workflow_execution_id=result.workflow_execution_id,
        workflow_status=result.execution_status.value,
        review_run_status=result.review_run_status.value,
        requires_human_review=(result.execution_status is WorkflowExecutionStatus.AWAITING_HUMAN),
        decision_id=None,
        safe_error_code=None,
    )


@router.post(
    "/workflow-executions/{workflow_execution_id}/decisions",
    responses=_ERROR_RESPONSES,
)
def submit_human_decision(
    project_id: UUID,
    review_run_id: UUID,
    workflow_execution_id: UUID,
    body: DecisionRequest,
) -> DecisionResponse:
    """提交人工审核决定（approve / reject）。"""
    svc = get_review_workflow_service()
    try:
        result = svc.apply_human_decision(
            project_id=project_id,
            review_run_id=review_run_id,
            workflow_execution_id=workflow_execution_id,
            submission_id=body.submission_id,
            decision=HumanReviewDecision(body.decision),
            comment=body.comment,
            actor_id=body.actor_id,
        )
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail="Workflow execution not found") from e
    except ConflictError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except (ValidationError, Exception) as e:
        raise HTTPException(status_code=422, detail=str(e)) from e

    return DecisionResponse(
        decision_id=result.decision.decision_id,
        submission_id=result.decision.submission_id,
        decision=result.decision.decision.value,
        idempotent=result.decision.idempotent,
        workflow_status="completed",
    )


@router.post(
    "/workflow-executions/{workflow_execution_id}/retry",
    status_code=status.HTTP_202_ACCEPTED,
    responses=_ERROR_RESPONSES,
)
def retry_workflow(
    project_id: UUID,
    review_run_id: UUID,
    workflow_execution_id: UUID,
    body: RetryRequest,
) -> RetryResponse:
    """对 FAILED execution 创建新的 WorkflowExecution 重试。"""
    uow_factory = get_uow_factory()
    svc = RetryReviewExecutionService(uow_factory=uow_factory)
    try:
        result = svc.execute(
            RetryExecutionInput(
                project_id=project_id,
                review_run_id=review_run_id,
                failed_execution_id=workflow_execution_id,
                request_id=body.request_id,
            )
        )
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ConflictError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e

    return RetryResponse(
        workflow_execution_id=result.workflow_execution_id,
        status=result.status,
        idempotent=result.idempotent,
    )
