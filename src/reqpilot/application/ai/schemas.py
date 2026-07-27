"""Phase 5 Pydantic 结构化输出 Schema。

模型只输出纯业务字段——不得包含数据库 UUID / project_id / handle / provider 参数。
额外字段一律拒绝（extra="forbid"）。
"""

from __future__ import annotations

import math
import re
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, model_validator

from reqpilot.domain.enums import RequirementType, RiskLevel

# ------------------------------------------------------------------ #
# 公共校验
# ------------------------------------------------------------------ #

_CITATION_PATTERN = re.compile(r"^E[1-9][0-9]*$")
_MAX_CANDIDATES = 50
_MAX_CITATION_IDS = 50
_MAX_BUSINESS_RULES = 50
_MAX_ACCEPTANCE_CRITERIA = 50
_MAX_INSUFFICIENT_REASON = 500


def _validate_confidence(v: object) -> float | None:
    if v is None:
        return None
    if isinstance(v, bool):
        raise ValueError("confidence 不允许 bool")
    if not isinstance(v, int | float):
        raise ValueError("confidence 必须为数值")
    f = float(v)
    if not math.isfinite(f):
        raise ValueError("confidence 必须为有限数值")
    if not (0.0 <= f <= 1.0):
        raise ValueError(f"confidence 必须在 0.0-1.0，实际: {f}")
    return f


def _validate_optional_non_blank(v: str | None) -> str | None:
    """如提供则不得为空白。"""
    if v is None:
        return None
    stripped = v.strip()
    if not stripped:
        raise ValueError("如提供则不能为空白")
    return stripped


def _validate_optional_str(v: str | None, max_len: int) -> str | None:
    """如提供则 strip 后非空、不超过 max_len。"""
    if v is None:
        return None
    stripped = v.strip()
    if not stripped:
        raise ValueError("如提供则不能为空白")
    if len(stripped) > max_len:
        raise ValueError(f"最大 {max_len} chars，实际: {len(stripped)}")
    return stripped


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


def _validate_list_items(v: list[str], max_items: int, max_len: int) -> list[str]:
    for item in v:
        if not isinstance(item, str) or not item.strip():
            raise ValueError("列表每项必须为非空白字符串")
        if len(item.strip()) > max_len:
            raise ValueError(f"列表项最大 {max_len} chars，实际: {len(item.strip())}")
    if len(v) > max_items:
        raise ValueError(f"列表最多 {max_items} 项，实际: {len(v)}")
    return _validate_no_duplicates(v)


# ------------------------------------------------------------------ #
# Requirement Extraction
# ------------------------------------------------------------------ #


class RequirementCandidateSchema(BaseModel):
    """模型输出的单一需求候选——不含 handle 或数据库 UUID。"""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(..., min_length=1, max_length=200)
    requirement_type: RequirementType
    description: str | None = Field(None, max_length=4000)
    user_role: str | None = Field(None, max_length=200)
    scenario: str | None = Field(None, max_length=2000)
    expected_behavior: str | None = Field(None, max_length=4000)
    business_rules: list[str] = Field(default_factory=list, max_length=_MAX_BUSINESS_RULES)
    acceptance_criteria: list[str] = Field(
        default_factory=list, max_length=_MAX_ACCEPTANCE_CRITERIA
    )
    risk_level: RiskLevel = RiskLevel.MEDIUM
    confidence: Annotated[float | None, Field(default=None, ge=0.0, le=1.0)]
    citation_ids: list[str] = Field(default_factory=list, max_length=_MAX_CITATION_IDS)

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
    def _check_string_lists(cls, v: list[str], info: Any) -> list[str]:
        max_items = (
            _MAX_BUSINESS_RULES if info.field_name == "business_rules" else _MAX_ACCEPTANCE_CRITERIA
        )  # noqa: SIM114
        return _validate_list_items(v, max_items, 1000)

    @field_validator("description", "user_role", "scenario", "expected_behavior")
    @classmethod
    def _check_optional_str_fields(cls, v: str | None) -> str | None:
        return _validate_optional_non_blank(v)


class RequirementExtractionOutput(BaseModel):
    """需求提取的完整模型输出——evidence sufficiency 在顶层而非每候选。"""

    model_config = ConfigDict(extra="forbid")

    candidates: list[RequirementCandidateSchema] = Field(
        default_factory=list, max_length=_MAX_CANDIDATES
    )
    evidence_sufficient: StrictBool = True
    insufficient_evidence_reason: str | None = Field(None, max_length=_MAX_INSUFFICIENT_REASON)

    @model_validator(mode="after")
    def _validate_evidence_sufficiency(self) -> RequirementExtractionOutput:
        if self.evidence_sufficient:
            if self.insufficient_evidence_reason is not None:
                raise ValueError(
                    "evidence_sufficient=true 时 insufficient_evidence_reason 必须为空"
                )
        else:
            if self.candidates:
                raise ValueError("evidence_sufficient=false 时 candidates 必须为空")
            if not self.insufficient_evidence_reason:
                raise ValueError(
                    "evidence_sufficient=false 时 insufficient_evidence_reason 不能为空"
                )
        return self
