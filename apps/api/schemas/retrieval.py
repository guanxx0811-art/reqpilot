"""Phase 3 B6 Retrieval API request/response schemas。

独立 API DTO，不直接暴露 application DTO。
"""

from __future__ import annotations

from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, field_validator

# ------------------------------------------------------------------ #
# Degradation enum（API 层独立定义，从 domain enum 映射）
# ------------------------------------------------------------------ #


class RetrievalDegradationCode(StrEnum):
    QUERY_REWRITE_TRANSIENT_FAILURE = "QUERY_REWRITE_TRANSIENT_FAILURE"
    QUERY_REWRITE_INVALID_OUTPUT = "QUERY_REWRITE_INVALID_OUTPUT"
    RERANK_TRANSIENT_FAILURE = "RERANK_TRANSIENT_FAILURE"
    RERANK_INPUT_LIMIT = "RERANK_INPUT_LIMIT"


# ------------------------------------------------------------------ #
# Score type
# ------------------------------------------------------------------ #


class RetrievalScoreType(StrEnum):
    RRF = "rrf"
    RERANK = "rerank"


# ------------------------------------------------------------------ #
# Request
# ------------------------------------------------------------------ #


class RetrievalSearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str
    limit: int = 10

    @field_validator("query")
    @classmethod
    def _validate_query(cls, v: str) -> str:
        if not isinstance(v, str):
            raise ValueError("query 必须为 str")
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("query 不能为空白")
        if len(cleaned) > 4096:
            raise ValueError("query 最大 4096 chars")
        return cleaned

    @field_validator("limit", mode="before")
    @classmethod
    def _validate_limit(cls, v: object) -> int:
        if isinstance(v, bool):
            raise ValueError("limit 不允许 bool")
        if not isinstance(v, int):
            raise ValueError("limit 必须为 int")
        if v < 1 or v > 100:
            raise ValueError("limit 必须在 1..100")
        return v


# ------------------------------------------------------------------ #
# Evidence item
# ------------------------------------------------------------------ #


class RetrievalEvidenceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rank: int
    reference: str
    text: str
    chunk_id: UUID
    document_id: UUID
    document_version_id: UUID
    source_type: str
    chunk_index: int
    page_number: int | None = None
    slide_number: int | None = None
    sheet_name: str | None = None
    cell_range: str | None = None
    heading_path: tuple[str, ...] = ()
    score: float
    score_type: RetrievalScoreType

    @field_validator("rank", mode="before")
    @classmethod
    def _validate_rank(cls, v: object) -> int:
        if isinstance(v, bool):
            raise ValueError("rank 不允许 bool")
        if not isinstance(v, int):
            raise ValueError("rank 必须为 int")
        if v < 1:
            raise ValueError("rank 必须 >= 1")
        return v

    @field_validator("reference")
    @classmethod
    def _validate_reference(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("reference 不能为空白")
        return v

    @field_validator("text")
    @classmethod
    def _validate_text(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("text 不能为空白")
        return v

    @field_validator("source_type")
    @classmethod
    def _validate_source_type(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("source_type 不能为空白")
        return v

    @field_validator("chunk_index", mode="before")
    @classmethod
    def _validate_chunk_index(cls, v: object) -> int:
        if isinstance(v, bool):
            raise ValueError("chunk_index 不允许 bool")
        if not isinstance(v, int):
            raise ValueError("chunk_index 必须为 int")
        if v < 0:
            raise ValueError("chunk_index 必须 >= 0")
        return v

    @field_validator("page_number", mode="before")
    @classmethod
    def _validate_page_number(cls, v: object) -> int | None:
        if v is None:
            return None
        if isinstance(v, bool):
            raise ValueError("page_number 不允许 bool")
        if not isinstance(v, int):
            raise ValueError("page_number 必须为 int")
        if v <= 0:
            raise ValueError("page_number 必须 > 0")
        return v

    @field_validator("slide_number", mode="before")
    @classmethod
    def _validate_slide_number(cls, v: object) -> int | None:
        if v is None:
            return None
        if isinstance(v, bool):
            raise ValueError("slide_number 不允许 bool")
        if not isinstance(v, int):
            raise ValueError("slide_number 必须为 int")
        if v <= 0:
            raise ValueError("slide_number 必须 > 0")
        return v

    @field_validator("heading_path")
    @classmethod
    def _validate_heading_path(cls, v: tuple[str, ...]) -> tuple[str, ...]:
        for item in v:
            if not isinstance(item, str) or not item.strip():
                raise ValueError("heading_path 每项不能为空")
        return v

    @field_validator("score", mode="before")
    @classmethod
    def _validate_score(cls, v: object) -> float:
        if isinstance(v, bool):
            raise ValueError("score 不允许 bool")
        if not isinstance(v, (int, float)):
            raise ValueError("score 必须为数值")
        import math

        if not math.isfinite(float(v)):
            raise ValueError("score 必须为有限数值")
        return float(v)


# ------------------------------------------------------------------ #
# Search response
# ------------------------------------------------------------------ #


class RetrievalSearchResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: UUID
    original_query: str
    effective_query: str
    rewrite_applied: bool
    rerank_applied: bool
    degradations: tuple[RetrievalDegradationCode, ...]
    evidence: tuple[RetrievalEvidenceResponse, ...]

    @field_validator("original_query")
    @classmethod
    def _validate_original_query(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("original_query 不能为空白")
        return v

    @field_validator("effective_query")
    @classmethod
    def _validate_effective_query(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("effective_query 不能为空白")
        return v

    @field_validator("evidence")
    @classmethod
    def _validate_evidence(
        cls, v: tuple[RetrievalEvidenceResponse, ...]
    ) -> tuple[RetrievalEvidenceResponse, ...]:
        # rank 必须连续从 1 开始
        for i, ev in enumerate(v, start=1):
            if ev.rank != i:
                raise ValueError(f"evidence rank 必须从 1 连续递增，期望 rank={i}，实际 {ev.rank}")
        # 不允许重复 chunk_id
        seen: set[UUID] = set()
        for ev in v:
            if ev.chunk_id in seen:
                raise ValueError(f"evidence 中 chunk_id 重复: {ev.chunk_id}")
            seen.add(ev.chunk_id)
        return v


# ------------------------------------------------------------------ #
# Error response
# ------------------------------------------------------------------ #


class ApiErrorResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    error_code: str
    detail: str
