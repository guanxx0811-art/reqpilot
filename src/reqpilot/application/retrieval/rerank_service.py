"""RerankService：纯 application service，消费 RerankGateway 与 ScoredChunk。

不访问数据库、不修改输入、不分批 rerank。
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from uuid import UUID

from reqpilot.application.ports.model_gateway import RerankGateway
from reqpilot.domain.errors import (
    ModelProtocolError,
    RerankInputLimitError,
    ValidationError,
)
from reqpilot.domain.retrieval import RerankedChunk, RerankScore, ScoredChunk

logger = logging.getLogger(__name__)


class RerankService:
    """对 RRF 融合后的候选执行 rerank，构造 RerankedChunk 列表。"""

    def __init__(
        self,
        gateway: RerankGateway,
        *,
        max_query_chars: int = 4096,
        max_documents: int = 128,
        max_document_chars: int = 4096,
    ) -> None:
        if not isinstance(max_query_chars, int) or isinstance(max_query_chars, bool):
            raise ValueError("max_query_chars 必须为 int")
        if max_query_chars <= 0:
            raise ValueError("max_query_chars 必须 > 0")
        if not isinstance(max_documents, int) or isinstance(max_documents, bool):
            raise ValueError("max_documents 必须为 int")
        if max_documents <= 0:
            raise ValueError("max_documents 必须 > 0")
        if not isinstance(max_document_chars, int) or isinstance(max_document_chars, bool):
            raise ValueError("max_document_chars 必须为 int")
        if max_document_chars <= 0:
            raise ValueError("max_document_chars 必须 > 0")
        self._gateway = gateway
        self._max_query_chars = max_query_chars
        self._max_documents = max_documents
        self._max_document_chars = max_document_chars

    def rerank(
        self,
        query: str,
        project_id: UUID,
        candidates: Sequence[ScoredChunk],
    ) -> list[RerankedChunk]:
        """对候选重新评分并排序。

        空 candidates 直接返回空列表（不调用 gateway）。
        验证 project_id 一致、无重复 chunk_id、输入限制，然后调用 gateway。
        返回按 rerank_score desc → chunk_id asc 排序的 RerankedChunk 列表。
        """
        if not candidates:
            return []

        # --- 校验 ---
        self._validate_candidates(project_id, candidates)
        self._validate_limits(query, candidates)

        # --- 准备 documents ---
        documents = [sc.text for sc in candidates]

        # --- 调用 gateway ---
        scores: list[RerankScore] = self._gateway.rerank(query, documents)

        # --- 校验响应 ---
        self._validate_scores(scores, len(candidates))

        # --- 排序 ---
        # 按 rerank_score desc → chunk_id str asc
        sorted_scores = sorted(
            scores,
            key=lambda s: (-s.relevance_score, str(candidates[s.index].chunk_id)),
        )

        # --- 构造 RerankedChunk（rank 从 1 起，无需 placeholder）---
        result: list[RerankedChunk] = []
        for rank, s in enumerate(sorted_scores, start=1):
            result.append(
                RerankedChunk(
                    chunk=candidates[s.index],
                    rerank_score=s.relevance_score,
                    rerank_rank=rank,
                )
            )

        return result

    # ------------------------------------------------------------------ #
    # 校验
    # ------------------------------------------------------------------ #

    def _validate_candidates(self, project_id: UUID, candidates: Sequence[ScoredChunk]) -> None:
        seen: set[UUID] = set()
        for sc in candidates:
            if sc.project_id != project_id:
                raise ValidationError(
                    f"candidate project_id 不一致: 期望 {project_id}，实际 {sc.project_id}"
                )
            if sc.chunk_id in seen:
                raise ValidationError(f"candidate chunk_id 重复: {sc.chunk_id}")
            seen.add(sc.chunk_id)

    def _validate_limits(self, query: str, candidates: Sequence[ScoredChunk]) -> None:
        issues: list[str] = []
        if len(query) > self._max_query_chars:
            issues.append(f"query 超长: {len(query)} > {self._max_query_chars}")
        if len(candidates) > self._max_documents:
            issues.append(f"candidates 数量超限: {len(candidates)} > {self._max_documents}")
        for sc in candidates:
            if len(sc.text) > self._max_document_chars:
                issues.append(
                    f"document 超长: chunk_id={sc.chunk_id}, "
                    f"{len(sc.text)} > {self._max_document_chars}"
                )
        if issues:
            raise RerankInputLimitError("; ".join(issues))

    @staticmethod
    def _validate_scores(scores: list[RerankScore], expected: int) -> None:
        if len(scores) != expected:
            raise ModelProtocolError(
                f"rerank 返回数量不符: 期望 {expected}，实际 {len(scores)}"
            )
        idx_list = [s.index for s in scores]
        if len(set(idx_list)) != len(idx_list):
            raise ModelProtocolError("rerank 返回 index 重复")
        if set(idx_list) != set(range(expected)):
            raise ModelProtocolError("rerank 返回 index 不完整")
