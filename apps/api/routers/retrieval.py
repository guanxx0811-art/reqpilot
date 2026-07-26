"""Phase 3 B6 Retrieval API route。

POST /projects/{project_id}/retrieval/search
"""

from __future__ import annotations

import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from apps.api.dependencies import build_orchestrated_retrieval_service
from apps.api.routers.retrieval_mapper import map_orchestrated_result
from apps.api.schemas.retrieval import (
    ApiErrorResponse,
    RetrievalSearchRequest,
    RetrievalSearchResponse,
)
from reqpilot.application.retrieval.orchestrated_retrieval_service import (
    OrchestratedRetrievalService,
)
from reqpilot.domain.retrieval import RetrievalQuery

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/projects/{project_id}/retrieval",
    tags=["retrieval"],
)


# ------------------------------------------------------------------ #
# Route
# ------------------------------------------------------------------ #


@router.post(
    "/search",
    response_model=RetrievalSearchResponse,
    responses={
        500: {"description": "检索服务内部错误", "model": ApiErrorResponse},
        502: {"description": "上游服务错误", "model": ApiErrorResponse},
        503: {"description": "检索服务暂不可用", "model": ApiErrorResponse},
    },
)
def search(
    project_id: UUID,
    payload: RetrievalSearchRequest,
    request: Request,
    service: Annotated[OrchestratedRetrievalService, Depends(build_orchestrated_retrieval_service)],
) -> RetrievalSearchResponse:
    """项目隔离的增强检索——rewrite → hybrid → RRF → rerank → EvidenceSelector。"""
    rq = RetrievalQuery(project_id=project_id, text=payload.query, limit=payload.limit)

    result = service.search(rq)

    request_id = getattr(request.state, "request_id", None)
    logger.info(
        "retrieval_search request_id=%s project_id=%s query_len=%d limit=%d "
        "rewrite=%s rerank=%s degradations=%s evidence_count=%d",
        request_id,
        project_id,
        len(payload.query),
        payload.limit,
        result.rewrite_applied,
        result.rerank_applied,
        [d.value for d in result.degradations],
        len(result.evidence),
    )

    return map_orchestrated_result(project_id, result)
