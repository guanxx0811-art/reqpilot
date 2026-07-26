"""Phase 3 B5 模型增强检索领域类型。

QueryRewriteResponse、RerankScore、RerankedChunk、DegradationCode、
OrchestratedRetrievalResult。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from reqpilot.domain.retrieval.entity import EvidenceCandidate, ScoredChunk

# ------------------------------------------------------------------ #
# Query Rewrite
# ------------------------------------------------------------------ #


class QueryRewriteResponse(BaseModel):
    """GLM JSON 输出 schema——仅 rewritten_query，不允许额外字段。"""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    rewritten_query: str

    def validated_rewrite(self) -> str:
        """strip 后校验非空且 ≤ 4096 chars，返回 clean query。"""
        cleaned = self.rewritten_query.strip()
        if not cleaned:
            raise ValueError("rewritten_query 不能为空白")
        if len(cleaned) > 4096:
            raise ValueError("rewritten_query 超过最大长度 4096")
        return cleaned


# ------------------------------------------------------------------ #
# Rerank
# ------------------------------------------------------------------ #


@dataclass(frozen=True, slots=True)
class RerankScore:
    """供应商 rerank 单条结果——index 与 relevance_score。"""

    index: int
    relevance_score: float

    def __post_init__(self) -> None:
        if isinstance(self.index, bool):
            raise ValueError("index 不允许 bool")
        if not isinstance(self.index, int):
            raise ValueError("index 必须为 int")
        if self.index < 0:
            raise ValueError("index 必须 >= 0")
        if isinstance(self.relevance_score, bool):
            raise ValueError("relevance_score 不允许 bool")
        if not isinstance(self.relevance_score, int | float):
            raise ValueError("relevance_score 必须为数值")
        f = float(self.relevance_score)
        if not math.isfinite(f):
            raise ValueError("relevance_score 必须为有限数值")
        object.__setattr__(self, "relevance_score", f)


@dataclass(frozen=True, slots=True)
class RerankedChunk:
    """携带 RRF 与 rerank 双分数的已排序 chunk。

    - chunk.score：原 RRF fused score（保留用于诊断）。
    - rerank_score：模型相关性分数。
    - rerank_rank：1-based。
    """

    chunk: ScoredChunk
    rerank_score: float
    rerank_rank: int

    def __post_init__(self) -> None:
        if not isinstance(self.chunk, ScoredChunk):
            raise ValueError("chunk 必须为 ScoredChunk")
        if isinstance(self.rerank_score, bool):
            raise ValueError("rerank_score 不允许 bool")
        if not isinstance(self.rerank_score, int | float):
            raise ValueError("rerank_score 必须为数值")
        f = float(self.rerank_score)
        if not math.isfinite(f):
            raise ValueError("rerank_score 必须为有限数值")
        if isinstance(self.rerank_rank, bool):
            raise ValueError("rerank_rank 不允许 bool")
        if not isinstance(self.rerank_rank, int):
            raise ValueError("rerank_rank 必须为 int")
        if self.rerank_rank < 1:
            raise ValueError("rerank_rank 必须 >= 1")
        object.__setattr__(self, "rerank_score", f)
        object.__setattr__(self, "rerank_rank", int(self.rerank_rank))


def reranked_to_scored(rc: RerankedChunk) -> ScoredChunk:
    """将 RerankedChunk 转换为 EvidenceSelector 可消费的 ScoredChunk。

    score 替换为 rerank_score，其他字段与原 chunk 一致。
    """
    sc = rc.chunk
    return ScoredChunk(
        project_id=sc.project_id,
        document_id=sc.document_id,
        document_version_id=sc.document_version_id,
        chunk_id=sc.chunk_id,
        chunk_index=sc.chunk_index,
        text=sc.text,
        source_type=sc.source_type,
        char_count=sc.char_count,
        score=rc.rerank_score,
        page_number=sc.page_number,
        slide_number=sc.slide_number,
        sheet_name=sc.sheet_name,
        cell_range=sc.cell_range,
        heading_path=sc.heading_path,
        source_metadata=dict(sc.source_metadata),
    )


# ------------------------------------------------------------------ #
# Degradation
# ------------------------------------------------------------------ #


class DegradationCode(StrEnum):
    """显式降级码——每种可观测的 fail-open 路径。"""

    QUERY_REWRITE_TRANSIENT_FAILURE = "QUERY_REWRITE_TRANSIENT_FAILURE"
    QUERY_REWRITE_INVALID_OUTPUT = "QUERY_REWRITE_INVALID_OUTPUT"
    RERANK_TRANSIENT_FAILURE = "RERANK_TRANSIENT_FAILURE"
    RERANK_INPUT_LIMIT = "RERANK_INPUT_LIMIT"


# ------------------------------------------------------------------ #
# Orchestrated Result
# ------------------------------------------------------------------ #


@dataclass(frozen=True, slots=True)
class OrchestratedRetrievalResult:
    """完整编排检索结果 DTO。

    不含 API key、完整供应商响应或内部 HTTP 对象。
    """

    original_query: str
    effective_query: str
    rewrite_applied: bool
    rerank_applied: bool
    degradations: tuple[DegradationCode, ...]
    evidence: tuple[EvidenceCandidate, ...]
    reranked_chunks: tuple[RerankedChunk, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.original_query, str) or not self.original_query.strip():
            raise ValueError("original_query 不能为空白")
        if not isinstance(self.effective_query, str) or not self.effective_query.strip():
            raise ValueError("effective_query 不能为空白")
        if not isinstance(self.rewrite_applied, bool):
            raise ValueError("rewrite_applied 必须为 bool")
        if not isinstance(self.rerank_applied, bool):
            raise ValueError("rerank_applied 必须为 bool")
        if not self.rewrite_applied and self.original_query != self.effective_query:
            raise ValueError("rewrite 未应用时 effective_query 必须等于 original_query")
        for d in self.degradations:
            if not isinstance(d, DegradationCode):
                raise ValueError(f"degradation 类型非法: {type(d)}")
        for rc in self.reranked_chunks:
            if not isinstance(rc, RerankedChunk):
                raise ValueError("reranked_chunks 元素必须为 RerankedChunk")
        for ev in self.evidence:
            if not isinstance(ev, EvidenceCandidate):
                raise ValueError("evidence 元素必须为 EvidenceCandidate")
        # freeze sequences
        object.__setattr__(self, "degradations", tuple(self.degradations))
        object.__setattr__(self, "evidence", tuple(self.evidence))
        object.__setattr__(self, "reranked_chunks", tuple(self.reranked_chunks))
