"""Phase 5 Pydantic 结构化输出 Schema。

模型只输出纯业务字段——不得包含数据库 UUID / project_id / handle / provider 参数。
额外字段一律拒绝（extra="forbid"）。
"""

from __future__ import annotations

import re
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

# ------------------------------------------------------------------ #
# 公共校验
# ------------------------------------------------------------------ #

_CITATION_PATTERN = re.compile(r"^E[1-9][0-9]*$")
_MAX_CANDIDATES = 50
_MAX_CITATION_IDS = 50
_MAX_BUSINESS_RULES = 50
_MAX_ACCEPTANCE_CRITERIA = 50
_MAX_ISSUES = 50


def _validate_confidence(v: object) -> float | None:
    if v is None:
        return None
    if isinstance(v, bool):
        raise ValueError("confidence 不允许 bool")
    if not isinstance(v, int | float):
        raise ValueError("confidence 必须为数值")
    f = float(v)
    import math

    if not math.isfinite(f):
        raise ValueError("confidence 必须为有限数值")
    if not (0.0 <= f <= 1.0):
        raise ValueError(f"confidence 必须在 0.0-1.0，实际: {f}")
    return f


def _validate_citation_ids(v: object) -> list[str]:
    if not isinstance(v, list):
        raise ValueError("citation_ids 必须为列表")
    for item in v:
        if not isinstance(item, str):
            raise ValueError("citation_ids 每项必须为 str")
        if not _CITATION_PATTERN.fullmatch(item):
            raise ValueError(f"非法 citation handle: {item!r}")
    return v


def _validate_no_duplicates(v: list[str]) -> list[str]:
    if len(v) != len(set(v)):
        raise ValueError("列表不允许重复项")
    return v


# ------------------------------------------------------------------ #
# Requirement Extraction
# ------------------------------------------------------------------ #


class RequirementCandidateSchema(BaseModel):
    """模型输出的单一需求候选——不含 handle 或数据库 UUID。"""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(..., min_length=1, max_length=200)
    requirement_type: str = Field(..., min_length=1, max_length=32)
    description: str | None = Field(None, max_length=4000)
    user_role: str | None = Field(None, max_length=200)
    scenario: str | None = Field(None, max_length=2000)
    expected_behavior: str | None = Field(None, max_length=4000)
    business_rules: list[str] = Field(default_factory=list, max_length=_MAX_BUSINESS_RULES)
    acceptance_criteria: list[str] = Field(
        default_factory=list, max_length=_MAX_ACCEPTANCE_CRITERIA
    )
    risk_level: str = "medium"
    confidence: Annotated[float | None, Field(default=None, ge=0.0, le=1.0)]
    citation_ids: list[str] = Field(default_factory=list, max_length=_MAX_CITATION_IDS)
    insufficient_evidence: bool = False
    insufficient_evidence_reason: str | None = Field(None, max_length=500)

    @field_validator("confidence", mode="before")
    @classmethod
    def _check_confidence(cls, v: object) -> float | None:
        return _validate_confidence(v)

    @field_validator("citation_ids")
    @classmethod
    def _check_citation_ids(cls, v: list[str]) -> list[str]:
        result = _validate_citation_ids(v)
        return _validate_no_duplicates(result)

    @field_validator("business_rules", "acceptance_criteria")
    @classmethod
    def _check_string_lists(cls, v: list[str]) -> list[str]:
        for item in v:
            if not isinstance(item, str) or not item.strip():
                raise ValueError("列表每项必须为非空白字符串")
        return _validate_no_duplicates(v)

    @field_validator("insufficient_evidence_reason")
    @classmethod
    def _check_insufficient_evidence_reason(cls, v: str | None) -> str | None:
        return v.strip() if v else None

    @field_validator("insufficient_evidence")
    @classmethod
    def _check_insufficient_evidence(cls, v: bool) -> bool:
        if isinstance(v, bool):
            return v
        raise ValueError("insufficient_evidence 必须为 bool")

    @model_validator(mode="after")
    def _validate_evidence_consistency(self) -> RequirementCandidateSchema:
        if self.insufficient_evidence:
            if self.citation_ids:
                raise ValueError("insufficient_evidence=true 时 citation_ids 必须为空")
            if not self.insufficient_evidence_reason:
                raise ValueError(
                    "insufficient_evidence=true 时 insufficient_evidence_reason 不能为空"
                )
        if self.insufficient_evidence_reason and not self.insufficient_evidence:
            raise ValueError("insufficient_evidence=false 时 insufficient_evidence_reason 必须为空")
        return self


class RequirementExtractionOutput(BaseModel):
    """需求提取的完整模型输出。"""

    model_config = ConfigDict(extra="forbid")

    candidates: list[RequirementCandidateSchema] = Field(
        default_factory=list, max_length=_MAX_CANDIDATES
    )


# ------------------------------------------------------------------ #
# Issue / Conflict / Risk Analysis
# ------------------------------------------------------------------ #


class ReviewIssueItem(BaseModel):
    """单一问题/冲突/歧义条目。"""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    issue_type: str = Field(..., min_length=1, max_length=32)
    description: str = Field(..., min_length=1, max_length=2000)
    severity: str = Field(..., min_length=1, max_length=16)
    related_citation_ids: list[str] = Field(default_factory=list, max_length=_MAX_CITATION_IDS)
    suggestion: str | None = Field(None, max_length=2000)

    @field_validator("related_citation_ids")
    @classmethod
    def _check_citation_ids(cls, v: list[str]) -> list[str]:
        result = _validate_citation_ids(v)
        return _validate_no_duplicates(result)


class ReviewIssueAnalysisOutput(BaseModel):
    """问题分析的完整模型输出。"""

    model_config = ConfigDict(extra="forbid")

    issues: list[ReviewIssueItem] = Field(default_factory=list, max_length=_MAX_ISSUES)
    overall_risk: str = "medium"
