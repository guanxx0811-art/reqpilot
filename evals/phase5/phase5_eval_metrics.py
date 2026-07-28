"""Phase 5 Evaluation deterministic metrics——纯函数，不依赖外部服务。

只计算：
1. structured output 是否可验证
2. 是否提取到必要 Requirement
3. 是否发现预期 Issue category
4. risk / HITL 路由是否符合预期
5. citation / handle 是否引用已有 catalog 项
6. 重复执行是否没有重复业务结果
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from reqpilot.domain.enums import RiskLevel


@dataclass(frozen=True, slots=True)
class Phase5EvalMetrics:
    structured_output_valid: bool
    requirement_present: bool
    expected_issue_categories_found: bool
    risk_hitl_routing_correct: bool
    citation_handles_valid: bool
    idempotent: bool

    @property
    def all_correct(self) -> bool:
        return (
            self.structured_output_valid
            and self.requirement_present
            and self.expected_issue_categories_found
            and self.risk_hitl_routing_correct
            and self.citation_handles_valid
            and self.idempotent
        )


@dataclass
class Phase5EvalResult:
    case_id: str
    metrics: Phase5EvalMetrics
    details: dict[str, Any] = field(default_factory=dict)


def evaluate_structured_output(
    *,
    output_valid: bool,
) -> bool:
    """structured output 是否通过 Pydantic 校验。"""
    return output_valid


def evaluate_requirement_present(
    *,
    requirements_extracted: bool,
    expected: bool,
) -> bool:
    """是否提取到预期 Requirement。"""
    return requirements_extracted == expected


def evaluate_issue_categories(
    *,
    detected_categories: set[str],
    expected_categories: list[str],
) -> bool:
    """是否发现预期 Issue category。

    若 expected 非空，则至少一个 expected category 在 detected 中；
    若 expected 为空，则必须确实没有任何 issue 被检测到。
    """
    if not expected_categories:
        return len(detected_categories) == 0
    return bool(set(expected_categories) & detected_categories)


def evaluate_risk_hitl_routing(
    *,
    actual_risk_level: str | None,
    actual_human_review: bool,
    expected_risk_levels: list[str],
    expected_human_review: bool,
) -> bool:
    """risk / HITL 路由是否符合预期。

    - actual_risk_level 必须在 expected_risk_levels 中
    - actual_human_review 必须等于 expected_human_review
    """
    if actual_risk_level is not None and actual_risk_level not in expected_risk_levels:
        return False
    # If expected_risk_levels contains high/critical, human_review should be True
    high_risk = set(expected_risk_levels) & {RiskLevel.HIGH.value, RiskLevel.CRITICAL.value}
    if high_risk:
        if not actual_human_review:
            return False
    return actual_human_review == expected_human_review


def evaluate_citation_handles(
    *,
    all_handles_resolvable: bool,
) -> bool:
    """citation / handle 是否引用已有 catalog 项。"""
    return all_handles_resolvable


def evaluate_idempotency(
    *,
    first_run_result_count: int,
    second_run_result_count: int,
    results_identical: bool,
) -> bool:
    """重复执行不产生重复业务结果。"""
    return first_run_result_count == second_run_result_count and results_identical


def build_metrics_for_case(
    *,
    output_valid: bool,
    requirements_extracted: bool,
    expected_requirement_present: bool,
    detected_issue_categories: set[str],
    expected_issue_categories: list[str],
    actual_risk_level: str | None,
    expected_risk_levels: list[str],
    actual_human_review: bool,
    expected_human_review: bool,
    all_handles_resolvable: bool,
    first_run_count: int,
    second_run_count: int,
    results_identical: bool,
) -> Phase5EvalMetrics:
    return Phase5EvalMetrics(
        structured_output_valid=evaluate_structured_output(output_valid=output_valid),
        requirement_present=evaluate_requirement_present(
            requirements_extracted=requirements_extracted,
            expected=expected_requirement_present,
        ),
        expected_issue_categories_found=evaluate_issue_categories(
            detected_categories=detected_issue_categories,
            expected_categories=expected_issue_categories,
        ),
        risk_hitl_routing_correct=evaluate_risk_hitl_routing(
            actual_risk_level=actual_risk_level,
            actual_human_review=actual_human_review,
            expected_risk_levels=expected_risk_levels,
            expected_human_review=expected_human_review,
        ),
        citation_handles_valid=evaluate_citation_handles(
            all_handles_resolvable=all_handles_resolvable,
        ),
        idempotent=evaluate_idempotency(
            first_run_result_count=first_run_count,
            second_run_result_count=second_run_count,
            results_identical=results_identical,
        ),
    )
