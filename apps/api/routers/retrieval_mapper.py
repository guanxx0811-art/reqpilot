"""OrchestratedRetrievalResult → RetrievalSearchResponse 纯映射。

不访问数据库、Qdrant 或外部服务；不修改 application DTO。
"""

from __future__ import annotations

from uuid import UUID

from apps.api.schemas.retrieval import (
    RetrievalDegradationCode,
    RetrievalEvidenceResponse,
    RetrievalScoreType,
    RetrievalSearchResponse,
)
from reqpilot.domain.errors import RetrievalSchemaError
from reqpilot.domain.retrieval import DegradationCode, OrchestratedRetrievalResult

_DEGRADATION_MAP: dict[DegradationCode, RetrievalDegradationCode] = {
    DegradationCode.QUERY_REWRITE_TRANSIENT_FAILURE: (
        RetrievalDegradationCode.QUERY_REWRITE_TRANSIENT_FAILURE
    ),
    DegradationCode.QUERY_REWRITE_INVALID_OUTPUT: (
        RetrievalDegradationCode.QUERY_REWRITE_INVALID_OUTPUT
    ),
    DegradationCode.RERANK_TRANSIENT_FAILURE: RetrievalDegradationCode.RERANK_TRANSIENT_FAILURE,
    DegradationCode.RERANK_INPUT_LIMIT: RetrievalDegradationCode.RERANK_INPUT_LIMIT,
}

#: 编译时保证映射表覆盖所有 DegradationCode
assert set(_DEGRADATION_MAP) == set(DegradationCode), (
    f"_DEGRADATION_MAP 未覆盖所有 DegradationCode: "
    f"missing={set(DegradationCode) - set(_DEGRADATION_MAP)}, "
    f"extra={set(_DEGRADATION_MAP) - set(DegradationCode)}"
)


def map_orchestrated_result(
    project_id: UUID,
    result: OrchestratedRetrievalResult,
) -> RetrievalSearchResponse:
    """将 OrchestratedRetrievalResult 映射为 API response schema。

    - 验证所有 evidence 的 project_id 一致（不一致=服务端数据完整性错误，抛 500）。
    - rank 从 1 开始，保持 EvidenceSelector 输出顺序。
    - 根据 rerank_applied 设置 score_type。
    - 不返回 source_metadata。
    - 未知 degradation 抛 RetrievalSchemaError（fail-closed）。
    """
    evidence_items: list[RetrievalEvidenceResponse] = []
    for rank, ev in enumerate(result.evidence, start=1):
        sc = ev.chunk
        if sc.project_id != project_id:
            raise RetrievalSchemaError(
                f"Evidence project_id 不一致: chunk {sc.chunk_id} "
                f"project_id={sc.project_id}，期望 {project_id}"
            )

        score_type = RetrievalScoreType.RERANK if result.rerank_applied else RetrievalScoreType.RRF

        evidence_items.append(
            RetrievalEvidenceResponse(
                rank=rank,
                reference=ev.reference,
                text=sc.text,
                chunk_id=sc.chunk_id,
                document_id=sc.document_id,
                document_version_id=sc.document_version_id,
                source_type=sc.source_type,
                chunk_index=sc.chunk_index,
                page_number=sc.page_number,
                slide_number=sc.slide_number,
                sheet_name=sc.sheet_name,
                cell_range=sc.cell_range,
                heading_path=sc.heading_path,
                score=sc.score,
                score_type=score_type,
            )
        )

    # fail-closed: 未知 degradation 直接抛错
    degradations: list[RetrievalDegradationCode] = []
    for d in result.degradations:
        if d not in _DEGRADATION_MAP:
            raise RetrievalSchemaError(f"未知 DegradationCode: {d}")
        degradations.append(_DEGRADATION_MAP[d])

    return RetrievalSearchResponse(
        project_id=project_id,
        original_query=result.original_query,
        effective_query=result.effective_query,
        rewrite_applied=result.rewrite_applied,
        rerank_applied=result.rerank_applied,
        degradations=tuple(degradations),
        evidence=tuple(evidence_items),
    )
