"""Phase 5 Pydantic 结构化输出 Schema。"""

from __future__ import annotations

import math
import re
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, model_validator

from reqpilot.domain.enums import (
    IssueCategory,
    IssueSeverity,
    RequirementType,
    RiskLevel,
)

_CITATION_PATTERN = re.compile(r"^E[1-9][0-9]*$")
_REQUIREMENT_HANDLE_PATTERN = re.compile(r"^R[1-9][0-9]*$")
_ISSUE_HANDLE_PATTERN = re.compile(r"^I[1-9][0-9]*$")
_MAX_CANDIDATES = 50
_MAX_CITATION_IDS = 50
_MAX_BUSINESS_RULES = 50
_MAX_ACCEPTANCE_CRITERIA = 50
_MAX_INSUFFICIENT_REASON = 500
_MAX_ISSUES = 50
_MAX_ISSUE_TITLE = 200
_MAX_ISSUE_DESCRIPTION = 4000
_MAX_REQUIREMENT_HANDLES = 50
_MAX_ACTION_ITEMS = 30
_MAX_ACTION_ITEM_DESC = 2000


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
    if v is None:
        return None
    stripped = v.strip()
    if not stripped:
        raise ValueError("如提供则不能为空白")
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
        )
        return _validate_list_items(v, max_items, 1000)

    @field_validator("description", "user_role", "scenario", "expected_behavior")
    @classmethod
    def _check_optional_str_fields(cls, v: str | None) -> str | None:
        return _validate_optional_non_blank(v)


class RequirementExtractionOutput(BaseModel):
    """需求提取的完整模型输出——evidence sufficiency 在顶层。

    - evidence_sufficient=true: reason 必须 None，candidates 可为空。
      每个 candidate 必须至少有一个 citation_id。
    - evidence_sufficient=false: candidates 必须空，reason 非空。
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    candidates: list[RequirementCandidateSchema] = Field(
        default_factory=list, max_length=_MAX_CANDIDATES
    )
    evidence_sufficient: StrictBool = True
    insufficient_evidence_reason: str | None = Field(None, max_length=_MAX_INSUFFICIENT_REASON)

    @field_validator("insufficient_evidence_reason")
    @classmethod
    def _check_reason_non_blank(cls, v: str | None) -> str | None:
        if v is None:
            return None
        stripped = v.strip()
        if not stripped:
            raise ValueError("insufficient_evidence_reason 如提供则不能为空白")
        if len(stripped) > _MAX_INSUFFICIENT_REASON:
            raise ValueError(f"insufficient_evidence_reason 最大 {_MAX_INSUFFICIENT_REASON} chars")
        return stripped

    @model_validator(mode="after")
    def _validate_evidence_sufficiency(self) -> RequirementExtractionOutput:
        if self.evidence_sufficient:
            if self.insufficient_evidence_reason is not None:
                raise ValueError(
                    "evidence_sufficient=true 时 insufficient_evidence_reason 必须为空"
                )
            for i, c in enumerate(self.candidates):
                if not c.citation_ids:
                    raise ValueError(
                        f"candidates[{i}] 在 evidence_sufficient=true 时 必须至少有一个 citation_id"
                    )
        else:
            if self.candidates:
                raise ValueError("evidence_sufficient=false 时 candidates 必须为空")
            if not self.insufficient_evidence_reason:
                raise ValueError(
                    "evidence_sufficient=false 时 insufficient_evidence_reason 不能为空"
                )
        return self


# ------------------------------------------------------------------ #
# Phase 5 P5-B5：Issue Structured Output
# ------------------------------------------------------------------ #


def _validate_issue_title(v: str) -> str:
    if not isinstance(v, str) or not v.strip():
        raise ValueError("Issue title 不能为空白")
    stripped = v.strip()
    if len(stripped) > _MAX_ISSUE_TITLE:
        raise ValueError(f"Issue title 最大 {_MAX_ISSUE_TITLE} chars")
    return stripped


def _validate_issue_description(v: str) -> str:
    if not isinstance(v, str) or not v.strip():
        raise ValueError("Issue description 不能为空白")
    stripped = v.strip()
    if len(stripped) > _MAX_ISSUE_DESCRIPTION:
        raise ValueError(f"Issue description 最大 {_MAX_ISSUE_DESCRIPTION} chars")
    return stripped


def _validate_requirement_handles(v: object) -> list[str]:
    if not isinstance(v, list):
        raise ValueError("requirement_handles 必须为列表")
    result: list[str] = []
    for item in v:
        if not isinstance(item, str):
            raise ValueError("requirement_handles 每项必须为 str")
        if not _REQUIREMENT_HANDLE_PATTERN.fullmatch(item):
            raise ValueError(f"非法 requirement handle: {item!r}")
        result.append(item)
    if len(set(result)) != len(result):
        raise ValueError("requirement_handles 不允许重复")
    if len(result) > _MAX_REQUIREMENT_HANDLES:
        raise ValueError(f"requirement_handles 最多 {_MAX_REQUIREMENT_HANDLES} 项")
    return result


class IssueCandidateSchema(BaseModel):
    """模型输出的单一 Issue 候选——不含 handle 或数据库 UUID。

    每个 Issue 必须至少关联一个 requirement_handle 或 citation_id。
    UUID 字符串不得作为 handle 接受。
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    category: IssueCategory
    severity_hint: IssueSeverity
    title: str = Field(..., min_length=1, max_length=_MAX_ISSUE_TITLE)
    description: str = Field(..., min_length=1, max_length=_MAX_ISSUE_DESCRIPTION)
    requirement_handles: list[str] = Field(
        default_factory=list, max_length=_MAX_REQUIREMENT_HANDLES
    )
    citation_ids: list[str] = Field(default_factory=list, max_length=_MAX_CITATION_IDS)

    @field_validator("title")
    @classmethod
    def _check_title(cls, v: str) -> str:
        return _validate_issue_title(v)

    @field_validator("description")
    @classmethod
    def _check_description(cls, v: str) -> str:
        return _validate_issue_description(v)

    @field_validator("requirement_handles", mode="before")
    @classmethod
    def _check_requirement_handles(cls, v: object) -> list[str]:
        return _validate_requirement_handles(v)

    @field_validator("citation_ids")
    @classmethod
    def _check_citation_ids(cls, v: list[str]) -> list[str]:
        result = _validate_citation_ids(v)
        return _validate_no_duplicates(result)

    @model_validator(mode="after")
    def _validate_at_least_one_ref(self) -> IssueCandidateSchema:
        if not self.requirement_handles and not self.citation_ids:
            raise ValueError("每个 Issue 必须至少关联一个 requirement_handle 或 citation_id")
        return self


class IssueAnalysisOutput(BaseModel):
    """Issue 检测的完整模型输出。

    - analysis_sufficient=true: reason 必须 None，issues 可为空（无 Issue）。
    - analysis_sufficient=false: issues 必须空，reason 非空。
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    issues: list[IssueCandidateSchema] = Field(default_factory=list, max_length=_MAX_ISSUES)
    analysis_sufficient: StrictBool = True
    reason: str | None = Field(None, max_length=_MAX_INSUFFICIENT_REASON)

    @field_validator("reason")
    @classmethod
    def _check_reason_non_blank(cls, v: str | None) -> str | None:
        if v is None:
            return None
        stripped = v.strip()
        if not stripped:
            raise ValueError("reason 如提供则不能为空白")
        if len(stripped) > _MAX_INSUFFICIENT_REASON:
            raise ValueError(f"reason 最大 {_MAX_INSUFFICIENT_REASON} chars")
        return stripped

    @model_validator(mode="after")
    def _validate_analysis_sufficiency(self) -> IssueAnalysisOutput:
        if self.analysis_sufficient:
            if self.reason is not None:
                raise ValueError("analysis_sufficient=true 时 reason 必须为空")
        else:
            if self.issues:
                raise ValueError("analysis_sufficient=false 时 issues 必须为空")
            if not self.reason:
                raise ValueError("analysis_sufficient=false 时 reason 不能为空")
        return self


# ------------------------------------------------------------------ #
# Phase 5 P5-B5：Report Structured Output
# ------------------------------------------------------------------ #


class AnalysisDecisionCandidateSchema(BaseModel):
    """模型输出的分析结论候选——不含 handle、UUID 或 project_id。"""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    summary: str = Field(..., min_length=1, max_length=500)
    rationale: str = Field(..., min_length=1, max_length=4000)
    recommendation: str | None = Field(None, max_length=2000)
    issue_handles: list[str] = Field(default_factory=list, max_length=_MAX_ISSUES)
    citation_ids: list[str] = Field(default_factory=list, max_length=_MAX_CITATION_IDS)

    @field_validator("summary")
    @classmethod
    def _check_summary(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("summary 不能为空白")
        return v

    @field_validator("rationale")
    @classmethod
    def _check_rationale(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("rationale 不能为空白")
        return v

    @field_validator("recommendation")
    @classmethod
    def _check_recommendation(cls, v: str | None) -> str | None:
        return _validate_optional_non_blank(v)

    @field_validator("issue_handles", mode="before")
    @classmethod
    def _check_issue_handles(cls, v: object) -> list[str]:
        if not isinstance(v, list):
            raise ValueError("issue_handles 必须为列表")
        result: list[str] = []
        for item in v:
            if not isinstance(item, str):
                raise ValueError("issue_handles 每项必须为 str")
            if not _ISSUE_HANDLE_PATTERN.fullmatch(item):
                raise ValueError(f"非法 issue handle: {item!r}")
            result.append(item)
        if len(set(result)) != len(result):
            raise ValueError("issue_handles 不允许重复")
        return result

    @field_validator("citation_ids")
    @classmethod
    def _check_decision_citation_ids(cls, v: list[str]) -> list[str]:
        result = _validate_citation_ids(v)
        return _validate_no_duplicates(result)

    @model_validator(mode="after")
    def _validate_at_least_one_ref(self) -> AnalysisDecisionCandidateSchema:
        if not self.issue_handles and not self.citation_ids:
            raise ValueError("decision 必须引用至少一个 Issue 或 Evidence")
        return self


class ActionItemCandidateSchema(BaseModel):
    """模型输出的 ActionItem 候选——不含 handle、UUID 或 status。"""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    description: str = Field(..., min_length=1, max_length=_MAX_ACTION_ITEM_DESC)
    source_issue_handles: list[str] = Field(default_factory=list, max_length=_MAX_ISSUES)

    @field_validator("description")
    @classmethod
    def _check_desc(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("action item description 不能为空白")
        return v

    @field_validator("source_issue_handles", mode="before")
    @classmethod
    def _check_source_issue_handles(cls, v: object) -> list[str]:
        if not isinstance(v, list):
            raise ValueError("source_issue_handles 必须为列表")
        result: list[str] = []
        for item in v:
            if not isinstance(item, str):
                raise ValueError("source_issue_handles 每项必须为 str")
            if not _ISSUE_HANDLE_PATTERN.fullmatch(item):
                raise ValueError(f"非法 issue handle: {item!r}")
            result.append(item)
        if len(set(result)) != len(result):
            raise ValueError("source_issue_handles 不允许重复")
        return result

    @model_validator(mode="after")
    def _validate_at_least_one_issue(self) -> ActionItemCandidateSchema:
        if not self.source_issue_handles:
            raise ValueError("每个 ActionItem 必须引用至少一个 Issue")
        return self


class ReviewReportOutput(BaseModel):
    """generate_report 的 LLM structured output。

    只允许组织已存在的分析结果；不允许引入新 Issue。
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    decision: AnalysisDecisionCandidateSchema
    action_items: list[ActionItemCandidateSchema] = Field(
        default_factory=list, max_length=_MAX_ACTION_ITEMS
    )

    @field_validator("action_items")
    @classmethod
    def _check_action_items_unique(
        cls, v: list[ActionItemCandidateSchema]
    ) -> list[ActionItemCandidateSchema]:
        """轻量重复检测：同 description + 同 source_issue_handles 不允许。"""
        seen: set[tuple[str, tuple[str, ...]]] = set()
        for item in v:
            key = (item.description.strip().casefold(), tuple(sorted(item.source_issue_handles)))
            if key in seen:
                raise ValueError(f"重复 ActionItem: description={item.description[:80]!r}")
            seen.add(key)
        return v
