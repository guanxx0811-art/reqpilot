"""Phase 3 B6 Retrieval API route。

POST /projects/{project_id}/retrieval/search
"""

from __future__ import annotations

import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from apps.api.routers.retrieval_mapper import map_orchestrated_result
from apps.api.schemas.retrieval import RetrievalSearchRequest, RetrievalSearchResponse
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
# Dependency
# ------------------------------------------------------------------ #


def _get_orchestrated_service(
    request: Request,
) -> OrchestratedRetrievalService:
    """从 request.app.state 获取预构建的 OrchestratedRetrievalService。

    需要 main.py 在 startup/lifespan 中注入 app.state.orchestrated_retrieval_service。
    若缺失则通过 direct import 构造（兼容测试 override 路径）。
    """
    svc = getattr(request.app.state, "orchestrated_retrieval_service", None)
    if svc is not None:
        return svc  # type: ignore[no-any-return]
    # fallback for dependency override in tests
    from apps.api.dependencies import build_orchestrated_retrieval_service

    return build_orchestrated_retrieval_service()  # type: ignore[return-value]


# ------------------------------------------------------------------ #
# Route
# ------------------------------------------------------------------ #


@router.post("/search", response_model=RetrievalSearchResponse)
def search(
    project_id: UUID,
    payload: RetrievalSearchRequest,
    request: Request,
    service: Annotated[OrchestratedRetrievalService, Depends(_get_orchestrated_service)],
) -> RetrievalSearchResponse:
    """项目隔离的增强检索——rewrite → hybrid → RRF → rerank → EvidenceSelector。"""
    rq = RetrievalQuery(project_id=project_id, text=payload.query, limit=payload.limit)

    result = service.search(rq)

    logger.info(
        "retrieval_search project_id=%s query_len=%d limit=%d "
        "rewrite=%s rerank=%s degradations=%s evidence_count=%d",
        project_id,
        len(payload.query),
        payload.limit,
        result.rewrite_applied,
        result.rerank_applied,
        [d.value for d in result.degradations],
        len(result.evidence),
    )

    return map_orchestrated_result(project_id, result)
