"""RetrievalService：dense/sparse 双路检索编排与 RRF 融合。

不创建 Session、不访问 PostgreSQL、不持有事务、不调用 rerank/Evidence Selector。
"""

from __future__ import annotations

import math
from uuid import UUID

from reqpilot.application.ports.embedding_gateway import EmbeddingGateway
from reqpilot.application.ports.retrieval_index import RetrievalIndex
from reqpilot.application.ports.sparse_encoder import SparseEncoder
from reqpilot.application.retrieval.fusion import reciprocal_rank_fusion
from reqpilot.domain.errors import EmbeddingError, RetrievalSchemaError
from reqpilot.domain.retrieval import RetrievalQuery, ScoredChunk

DEFAULT_CANDIDATE_MULTIPLIER = 3
DEFAULT_MAX_CANDIDATE_LIMIT = 100
DEFAULT_RRF_K = 60


class RetrievalService:
    """Dense + sparse 双路检索编排服务。"""

    def __init__(
        self,
        *,
        embedding_gateway: EmbeddingGateway,
        sparse_encoder: SparseEncoder,
        retrieval_index: RetrievalIndex,
        candidate_multiplier: int = DEFAULT_CANDIDATE_MULTIPLIER,
        max_candidate_limit: int = DEFAULT_MAX_CANDIDATE_LIMIT,
        rrf_k: int = DEFAULT_RRF_K,
    ) -> None:
        if not isinstance(candidate_multiplier, int) or isinstance(candidate_multiplier, bool):
            raise ValueError("candidate_multiplier 必须为 int")
        if candidate_multiplier <= 0:
            raise ValueError("candidate_multiplier 必须 > 0")
        if not isinstance(max_candidate_limit, int) or isinstance(max_candidate_limit, bool):
            raise ValueError("max_candidate_limit 必须为 int")
        if max_candidate_limit < 1:
            raise ValueError("max_candidate_limit 必须 >= 1")
        if not isinstance(rrf_k, int) or isinstance(rrf_k, bool):
            raise ValueError("rrf_k 必须为 int")
        if rrf_k < 1:
            raise ValueError("rrf_k 必须 >= 1")
        self._embedding_gateway = embedding_gateway
        self._sparse_encoder = sparse_encoder
        self._retrieval_index = retrieval_index
        self._candidate_multiplier = candidate_multiplier
        self._max_candidate_limit = max_candidate_limit
        self._rrf_k = rrf_k

    def search(self, query: RetrievalQuery) -> list[ScoredChunk]:
        """执行双路检索 + RRF 融合。"""
        # 1. dense query vector
        dense_vecs = self._embedding_gateway.embed([query.text])
        if len(dense_vecs) != 1:
            raise EmbeddingError(f"embedding 返回数量异常: 期望 1，实际 {len(dense_vecs)}")
        for x in dense_vecs[0]:
            if isinstance(x, bool) or not isinstance(x, int | float):
                raise EmbeddingError("dense vector 元素非法")
            if not math.isfinite(float(x)):
                raise EmbeddingError("dense vector 元素非有限数值")

        # 2. sparse query vector
        sparse_qv = self._sparse_encoder.encode_query(query.text)

        # 3. candidate limit
        candidate_limit = min(
            max(query.limit, query.limit * self._candidate_multiplier),
            self._max_candidate_limit,
        )

        # 4. dense search
        dense_results = self._retrieval_index.dense_search(
            query.project_id,
            dense_vecs[0],
            candidate_limit,
            document_version_ids=query.document_version_ids,
        )
        # fusion 前校验——dense 返回的每个 chunk 必须在 scope 内
        _validate_scope_compliance(
            dense_results, query.project_id, query.document_version_ids, "dense"
        )

        # 5. sparse search（空 sparse vector 时跳过）
        sparse_results: list[ScoredChunk] = []
        if not sparse_qv.is_empty:
            sparse_results = self._retrieval_index.sparse_search(
                query.project_id,
                sparse_qv,
                candidate_limit,
                document_version_ids=query.document_version_ids,
            )
            # fusion 前校验——sparse 返回的每个 chunk 必须在 scope 内
            _validate_scope_compliance(
                sparse_results, query.project_id, query.document_version_ids, "sparse"
            )

        # 6. RRF 融合
        return reciprocal_rank_fusion(
            dense_results,
            sparse_results,
            rrf_k=self._rrf_k,
            limit=query.limit,
        )


def _validate_scope_compliance(
    results: list[ScoredChunk],
    project_id: UUID,
    document_version_ids: tuple[UUID, ...],
    source: str,
) -> None:
    """fusion 前防线——验证每个 chunk 的 project_id 和 scope。

    失败时 fail-closed：不静默删除、不返回部分结果。
    错误消息不包含 text 或 source_metadata。
    """
    version_set = set(document_version_ids) if document_version_ids else None
    for sc in results:
        if sc.project_id != project_id:
            raise RetrievalSchemaError(f"{source} 检索返回跨项目 chunk: chunk_id={sc.chunk_id}")
        if version_set is not None and sc.document_version_id not in version_set:
            raise RetrievalSchemaError(f"{source} 检索返回 scope 外 chunk: chunk_id={sc.chunk_id}")
