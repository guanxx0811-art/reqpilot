"""Phase 7 Evaluation dataset loader——虚构脱敏，固定 UUID，JSONL。

每个 Case 必须包含独立 task 和 evidence。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, ConfigDict, field_validator

from reqpilot.domain.enums import IssueCategory, RequirementType

MIN_CASES = 20


class EvidenceItem(BaseModel):
    """单条 Evidence——每个 Case 独立。"""

    model_config = ConfigDict(extra="forbid")

    evidence_id: str
    text: str
    reference: str

    @field_validator("evidence_id")
    @classmethod
    def _validate_evidence_id(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("evidence_id 不能为空")
        return v.strip()

    @field_validator("text")
    @classmethod
    def _validate_text(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("text 不能为空")
        return v

    @field_validator("reference")
    @classmethod
    def _validate_reference(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("reference 不能为空")
        return v


class Phase7EvalCase(BaseModel):
    """单个 Phase 7 Evaluation Case。"""

    model_config = ConfigDict(extra="forbid")

    case_id: str
    title: str
    description: str
    task: str
    category: str = ""

    # Per-case evidence
    evidence: list[EvidenceItem]

    # Expectations
    expected_requirement_types: list[str] = []
    expected_issue_categories: list[str] = []
    expected_human_review: bool = False
    expected_citation_ids: list[str] = []

    # Metadata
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

    @field_validator("expected_human_review", mode="before")
    @classmethod
    def _validate_expected_human_review(cls, v: object) -> bool:
        if not isinstance(v, bool):
            raise ValueError("expected_human_review 必须为 bool")
        return v

    @field_validator("expected_citation_ids")
    @classmethod
    def _validate_expected_citation_ids(cls, v: list[str]) -> list[str]:
        for cid in v:
            if not isinstance(cid, str) or not cid.strip():
                raise ValueError("expected_citation_ids 每项必须为 non-blank str")
        return list(v)


@dataclass(frozen=True, slots=True)
class Phase7EvalDataset:
    cases: tuple[Phase7EvalCase, ...]


def load_phase7_eval_dataset(path: str | Path) -> Phase7EvalDataset:
    """加载 Phase 7 Evaluation dataset JSONL。

    交叉校验：expected_citation_ids 必须引用 case 内存在的 evidence_id。
    """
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

            # 交叉校验：case 内 evidence_id 唯一
            seen_eids: set[str] = set()
            for ev in case.evidence:
                if ev.evidence_id in seen_eids:
                    raise ValueError(
                        f"case {case.case_id}: duplicate evidence_id: {ev.evidence_id}"
                    )
                seen_eids.add(ev.evidence_id)

            # 交叉校验：expected_citation_ids 引用必须存在于 case.evidence
            valid_eids = {e.evidence_id for e in case.evidence}
            for expected_cid in case.expected_citation_ids:
                if expected_cid not in valid_eids:
                    raise ValueError(
                        f"case {case.case_id}: expected_citation_ids 引用 {expected_cid} "
                        f"不在 evidence 中，有效 IDs: {sorted(valid_eids)}"
                    )

            cases.append(case)

    if len(cases) < MIN_CASES:
        raise ValueError(
            f"Phase 7 dataset must contain at least {MIN_CASES} cases, got {len(cases)}"
        )

    return Phase7EvalDataset(cases=tuple(cases))
