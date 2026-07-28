"""Phase 5 Evaluation dataset loader——虚构脱敏，固定 UUID，JSONL。

与 Phase 3 dataset.py 风格一致：Pydantic 严格校验 + 交叉验证。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, ConfigDict, field_validator

from reqpilot.domain.enums import IssueCategory, RiskLevel


class Phase5EvalCase(BaseModel):
    """单个 Phase 5 Evaluation Case 的记录模型。"""

    model_config = ConfigDict(extra="forbid")

    case_id: str
    description: str
    expected_requirement_present: bool
    expected_issue_categories: list[str]
    expected_risk_level: list[str]
    expected_human_review: bool
    tags: list[str]

    @field_validator("case_id")
    @classmethod
    def _validate_case_id(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("case_id 不能为空")
        return v.strip()

    @field_validator("expected_issue_categories", mode="before")
    @classmethod
    def _validate_expected_issue_categories(cls, v: object) -> list[str]:
        if not isinstance(v, list):
            raise ValueError("expected_issue_categories 必须为 list")
        for cat in v:
            if not isinstance(cat, str):
                raise ValueError("expected_issue_categories 每项必须为 str")
            allowed = {c.value for c in IssueCategory}
            if cat not in allowed:
                raise ValueError(f"unknown issue category: {cat!r}, allowed: {sorted(allowed)}")
        return list(v)

    @field_validator("expected_risk_level", mode="before")
    @classmethod
    def _validate_expected_risk_level(cls, v: object) -> list[str]:
        if not isinstance(v, list):
            raise ValueError("expected_risk_level 必须为 list")
        for rl in v:
            if not isinstance(rl, str):
                raise ValueError("expected_risk_level 每项必须为 str")
            allowed = {r.value for r in RiskLevel}
            if rl not in allowed:
                raise ValueError(f"unknown risk level: {rl!r}, allowed: {sorted(allowed)}")
        return list(v)

    @field_validator("expected_human_review", mode="before")
    @classmethod
    def _validate_expected_human_review(cls, v: object) -> bool:
        if not isinstance(v, bool):
            raise ValueError("expected_human_review 必须为 bool")
        return v


@dataclass(frozen=True, slots=True)
class Phase5EvalDataset:
    cases: tuple[Phase5EvalCase, ...]


def load_phase5_eval_dataset(path: str | Path) -> Phase5EvalDataset:
    """加载 Phase 5 Evaluation dataset JSONL。"""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Phase 5 eval dataset not found: {path}")

    cases: list[Phase5EvalCase] = []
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
            case = Phase5EvalCase.model_validate(obj)
            if case.case_id in seen_ids:
                raise ValueError(f"duplicate case_id: {case.case_id}")
            seen_ids.add(case.case_id)
            cases.append(case)

    if not cases:
        raise ValueError("dataset must contain at least 1 case")

    return Phase5EvalDataset(cases=tuple(cases))
