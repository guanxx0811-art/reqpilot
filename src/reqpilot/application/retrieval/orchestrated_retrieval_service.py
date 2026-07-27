"""OrchestratedRetrievalService：编排 rewrite → retrieval → rerank → EvidenceSelector。

不访问数据库、不创建 Session、不修改 B3/B4 组件。
"""

from __future__ import annotations

import logging

from reqpilot.application.retrieval.evidence_selector import EvidenceSelector
from reqpilot.application.retrieval.query_rewriter import QueryRewriter
from reqpilot.application.retrieval.rerank_service import RerankService
from reqpilot.application.retrieval.retrieval_service import RetrievalService
from reqpilot.domain.errors import (
    ModelConfigurationError,
    ModelInvalidOutputError,
    ModelRateLimitError,
    ModelTransientError,
    RerankInputLimitError,
)
from reqpilot.domain.retrieval import (
    DegradationCode,
    EvidenceCandidate,
    OrchestratedRetrievalResult,
    RerankedChunk,
    RetrievalQuery,
    ScoredChunk,
    reranked_to_scored,
)

logger = logging.getLogger(__name__)


class OrchestratedRetrievalService:
    """编排 rewrite → retrieval → rerank → selector 的检索流水线。

    不修改 RetrievalService、不修改 EvidenceSelector。
    """

    def __init__(
        self,
        *,
        query_rewriter: QueryRewriter,
        retrieval_service: RetrievalService,
        rerank_service: RerankService,
        evidence_selector: EvidenceSelector,
    ) -> None:
        self._query_rewriter = query_rewriter
        self._retrieval_service = retrieval_service
        self._rerank_service = rerank_service
        self._evidence_selector = evidence_selector

    def search(self, query: RetrievalQuery) -> OrchestratedRetrievalResult:
        """执行完整编排检索，返回 OrchestratedRetrievalResult。"""
        original_query = query.text
        degradations: list[DegradationCode] = []
        effective_query = original_query
        rewrite_applied = False

        # --- 1. Query Rewrite ---
        try:
            rewritten = self._query_rewriter.rewrite(original_query)
            effective_query = rewritten
            rewrite_applied = True
        except (ModelTransientError, ModelRateLimitError) as e:
            logger.warning("Query Rewrite transient failure, fallback: %s", e)
            degradations.append(DegradationCode.QUERY_REWRITE_TRANSIENT_FAILURE)
        except ModelInvalidOutputError as e:
            logger.warning("Query Rewrite invalid output, fallback: %s", e)
            degradations.append(DegradationCode.QUERY_REWRITE_INVALID_OUTPUT)
        # auth/config/protocol errors propagate (fail-closed)

        # --- 2. Retrieval ---
        effective_rq = RetrievalQuery(
            project_id=query.project_id,
            text=effective_query,
            limit=query.limit,
            document_version_ids=query.document_version_ids,
        )
        rrf_chunks: list[ScoredChunk] = self._retrieval_service.search(effective_rq)

        # --- 3. Empty result shortcut ---
        if not rrf_chunks:
            return OrchestratedRetrievalResult(
                original_query=original_query,
                effective_query=effective_query,
                rewrite_applied=rewrite_applied,
                rerank_applied=False,
                degradations=tuple(degradations),
                evidence=(),
                reranked_chunks=(),
            )

        # --- 4. verify project_id + optional version scope ---
        version_set = set(query.document_version_ids) if query.document_version_ids else None
        for sc in rrf_chunks:
            if sc.project_id != query.project_id:
                raise ModelConfigurationError(
                    f"RRF 结果跨 project: chunk {sc.chunk_id} "
                    f"project_id={sc.project_id}，期望 {query.project_id}"
                )
            if version_set is not None and sc.document_version_id not in version_set:
                raise ModelConfigurationError(
                    f"RRF 结果跨 version scope: chunk {sc.chunk_id} "
                    f"document_version_id={sc.document_version_id}"
                )

        # --- 5. Rerank ---
        rerank_applied = False
        ranked: list[RerankedChunk] = []
        selector_input: list[ScoredChunk]

        try:
            ranked = self._rerank_service.rerank(effective_query, query.project_id, rrf_chunks)
            rerank_applied = True
            selector_input = [reranked_to_scored(rc) for rc in ranked]
        except (ModelTransientError, ModelRateLimitError) as e:
            logger.warning("Rerank transient failure, fallback: %s", e)
            degradations.append(DegradationCode.RERANK_TRANSIENT_FAILURE)
            selector_input = rrf_chunks
        except RerankInputLimitError as e:
            logger.warning("Rerank input limit, fallback: %s", e)
            degradations.append(DegradationCode.RERANK_INPUT_LIMIT)
            selector_input = rrf_chunks
        # auth/config/protocol/validation errors propagate (fail-closed)

        # --- 6. Evidence Selection ---
        evidence: list[EvidenceCandidate] = self._evidence_selector.select(selector_input)

        return OrchestratedRetrievalResult(
            original_query=original_query,
            effective_query=effective_query,
            rewrite_applied=rewrite_applied,
            rerank_applied=rerank_applied,
            degradations=tuple(degradations),
            evidence=tuple(evidence),
            reranked_chunks=tuple(ranked),
        )
