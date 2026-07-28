"""Phase 7 Evaluation dataset loader——虚构脱敏，固定 UUID，JSONL。

扩展 Phase 5 dataset 模式，支持 20+ cases 与多维度标注。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, ConfigDict, field_validator

from reqpilot.domain.enums import IssueCategory, RequirementType, RiskLevel

# Minimum cases required for Phase 7
MIN_CASES = 20


class Phase7EvalCase(BaseModel):
    """单个 Phase 7 Evaluation Case 的记录模型。

    每个 case 包含：
    - 场景描述与预期输出维度
    - 人工标注 ground truth（可选）
    - 覆盖类别标签
    """

    model_config = ConfigDict(extra="forbid")

    case_id: str
    title: str
    description: str

    # Requirement extraction expectations
    expected_requirement_count_min: int = 0
    expected_requirement_count_max: int = 10
    expected_requirement_types: list[str] = []
    must_have_titles: list[str] = []
    min_citation_ids_per_req: int = 1

    # Issue detection expectations
    expected_issue_categories: list[str] = []
    expected_min_issues: int = 0

    # HITL expectations
    expected_human_review: bool = False
    hitl_reason_hint: str | None = None

    # Risk expectations
    expected_risk_levels: list[str] = []

    # Exclusion
    must_not_contain: list[str] = []

    # Metadata
    category: str = ""
    tags: list[str] = []
    notes: str | None = None

    @field_validator("case_id")
    @classmethod
    def _validate_case_id(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("case_id 不能为空")
        return v.strip()

    @field_validator("expected_requirement_types", mode="before")
    @classmethod
    def _validate_expected_requirement_types(cls, v: object) -> list[str]:
        if not isinstance(v, list):
            raise ValueError("expected_requirement_types 必须为 list")
        allowed = {r.value for r in RequirementType}
        for t in v:
            if not isinstance(t, str):
                raise ValueError("expected_requirement_types 每项必须为 str")
            if t not in allowed:
                raise ValueError(f"unknown requirement type: {t!r}, allowed: {sorted(allowed)}")
        return list(v)

    @field_validator("expected_issue_categories", mode="before")
    @classmethod
    def _validate_expected_issue_categories(cls, v: object) -> list[str]:
        if not isinstance(v, list):
            raise ValueError("expected_issue_categories 必须为 list")
        allowed = {c.value for c in IssueCategory}
        for cat in v:
            if not isinstance(cat, str):
                raise ValueError("expected_issue_categories 每项必须为 str")
            if cat not in allowed:
                raise ValueError(f"unknown issue category: {cat!r}, allowed: {sorted(allowed)}")
        return list(v)

    @field_validator("expected_risk_levels", mode="before")
    @classmethod
    def _validate_expected_risk_levels(cls, v: object) -> list[str]:
        if not isinstance(v, list):
            raise ValueError("expected_risk_levels 必须为 list")
        allowed = {r.value for r in RiskLevel}
        for rl in v:
            if not isinstance(rl, str):
                raise ValueError("expected_risk_levels 每项必须为 str")
            if rl not in allowed:
                raise ValueError(f"unknown risk level: {rl!r}, allowed: {sorted(allowed)}")
        return list(v)

    @field_validator("expected_human_review", mode="before")
    @classmethod
    def _validate_expected_human_review(cls, v: object) -> bool:
        if not isinstance(v, bool):
            raise ValueError("expected_human_review 必须为 bool")
        return v

    @field_validator(
        "expected_requirement_count_min",
        "expected_requirement_count_max",
        "min_citation_ids_per_req",
        "expected_min_issues",
        mode="before",
    )
    @classmethod
    def _validate_non_neg_int(cls, v: object) -> int:
        if isinstance(v, bool):
            raise ValueError("不允许 bool")
        if not isinstance(v, int):
            raise ValueError("必须为 int")
        if v < 0:
            raise ValueError("必须 >= 0")
        return v


@dataclass(frozen=True, slots=True)
class Phase7EvalDataset:
    cases: tuple[Phase7EvalCase, ...]


def load_phase7_eval_dataset(path: str | Path) -> Phase7EvalDataset:
    """加载 Phase 7 Evaluation dataset JSONL。"""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Phase 7 eval dataset not found: {path}")

    cases: list[Phase7EvalCase] = []
    seen_ids: set[str] = set()
    with open(path, encoding="utf-8") as f:
        for lineno, line in enumerate(f, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                obj = json.loads(stripped)
            except json.JSONDecodeError as e:
                raise ValueError(f"line {lineno} JSON parse error: {e}") from e
            if not isinstance(obj, dict):
                raise ValueError(f"line {lineno} not a JSON object")
            case = Phase7EvalCase.model_validate(obj)
            if case.case_id in seen_ids:
                raise ValueError(f"duplicate case_id: {case.case_id}")
            seen_ids.add(case.case_id)
            cases.append(case)

    if len(cases) < MIN_CASES:
        raise ValueError(
            f"Phase 7 dataset must contain at least {MIN_CASES} cases, got {len(cases)}"
        )

    return Phase7EvalDataset(cases=tuple(cases))
