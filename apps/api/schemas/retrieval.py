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


# ------------------------------------------------------------------ #
# Error response
# ------------------------------------------------------------------ #


class ApiErrorResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    error_code: str
    detail: str
