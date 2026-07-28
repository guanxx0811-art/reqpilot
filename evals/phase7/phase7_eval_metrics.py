"""Phase 7 Evaluation 确定性指标——纯函数，不依赖外部服务。

新增/补齐指标：
1. schema_valid —— 输出是否满足规定结构
2. citation_completeness —— 预期需要引用的条目中有多少具有有效引用
3. category_match —— 预测类别与期望类别是否匹配（多类别使用确定性规则）
4. required_field_completeness —— 必需字段完整率
5. human_decision_match —— 仅适用于包含期望人工决策的 Case

所有指标输入输出有明确类型，相同输入得到相同结果。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class Phase7EvalMetrics:
    """单个 Case 的 Phase 7 评估指标。"""

    schema_valid: bool
    citation_completeness: float
    category_match: bool
    required_field_completeness: float
    human_decision_match: bool | None  # None = 该 case 不需要人工决策

    @property
    def all_correct(self) -> bool:
        return (
            self.schema_valid
            and self.citation_completeness >= 1.0
            and self.category_match
            and self.required_field_completeness >= 1.0
            and (self.human_decision_match is None or self.human_decision_match)
        )


@dataclass
class Phase7EvalResult:
    case_id: str
    metrics: Phase7EvalMetrics
    details: dict[str, Any] = field(default_factory=dict)


# ------------------------------------------------------------------ #
# 1. schema_valid
# ------------------------------------------------------------------ #


def evaluate_schema_valid(*, output_valid: bool) -> bool:
    """结构化输出是否通过 Pydantic 校验。"""
    if not isinstance(output_valid, bool):
        raise ValueError("output_valid 必须为 bool")
    return output_valid


# ------------------------------------------------------------------ #
# 2. citation_completeness
# ------------------------------------------------------------------ #


def evaluate_citation_completeness(
    *,
    citation_count: int,
    valid_citations: int,
) -> float:
    """预期需要引用的条目中，具有有效引用的比例。

    - citation_count = 预期引用总数（即候选需求的 citation_ids 条目数）
    - valid_citations = 引用到有效 E handle 的条目数

    分母为 0 时（没有候选需求，也就没有引用的场景），返回 1.0。
    """
    if isinstance(citation_count, bool) or not isinstance(citation_count, int):
        raise ValueError("citation_count 必须为 int")
    if isinstance(valid_citations, bool) or not isinstance(valid_citations, int):
        raise ValueError("valid_citations 必须为 int")
    if citation_count < 0 or valid_citations < 0:
        raise ValueError("citation_count 和 valid_citations 必须 >= 0")
    if valid_citations > citation_count:
        raise ValueError("valid_citations 不能超过 citation_count")

    if citation_count == 0:
        return 1.0
    return valid_citations / citation_count


# ------------------------------------------------------------------ #
# 3. category_match
# ------------------------------------------------------------------ #


def evaluate_category_match(
    *,
    detected_types: set[str],
    expected_types: list[str],
) -> bool:
    """预测的需求类型与期望类型是否匹配。

    使用确定性规则：若 expected_types 非空，需要至少一个 detected type
    落在 expected_types 中。若 expected_types 为空，任意匹配。
    """
    if not isinstance(detected_types, set):
        raise ValueError("detected_types 必须为 set[str]")
    if not isinstance(expected_types, list):
        raise ValueError("expected_types 必须为 list[str]")

    if not expected_types:
        return True
    return bool(detected_types & set(expected_types))


def evaluate_issue_category_match(
    *,
    detected_categories: set[str],
    expected_categories: list[str],
) -> bool:
    """预测的 Issue category 与期望是否匹配。

    若 expected_categories 非空，至少一个 detected 在 expected 中。
    若 expected_categories 为空，必须确实没有 issue 被检测到。
    """
    if not isinstance(detected_categories, set):
        raise ValueError("detected_categories 必须为 set[str]")
    if not isinstance(expected_categories, list):
        raise ValueError("expected_categories 必须为 list[str]")

    if not expected_categories:
        return len(detected_categories) == 0
    return bool(set(expected_categories) & detected_categories)


# ------------------------------------------------------------------ #
# 4. required_field_completeness
# ------------------------------------------------------------------ #


def evaluate_required_field_completeness(
    *,
    total_required_fields: int,
    filled_fields: int,
) -> float:
    """必需字段完整率。

    分母为 0 时返回 1.0。
    """
    if isinstance(total_required_fields, bool) or not isinstance(total_required_fields, int):
        raise ValueError("total_required_fields 必须为 int")
    if isinstance(filled_fields, bool) or not isinstance(filled_fields, int):
        raise ValueError("filled_fields 必须为 int")
    if total_required_fields < 0 or filled_fields < 0:
        raise ValueError("字段计数必须 >= 0")
    if filled_fields > total_required_fields:
        raise ValueError("filled_fields 不能超过 total_required_fields")

    if total_required_fields == 0:
        return 1.0
    return filled_fields / total_required_fields


# ------------------------------------------------------------------ #
# 5. human_decision_match
# ------------------------------------------------------------------ #


def evaluate_human_decision_match(
    *,
    case_expects_human_review: bool | None,
    actual_human_review: bool,
) -> bool | None:
    """人工决策是否符合预期。

    若 case 不涉及人工决策（case_expects_human_review=None），返回 None。
    否则比较实际是否触发人工审核。
    """
    if case_expects_human_review is None:
        return None
    if not isinstance(case_expects_human_review, bool):
        raise ValueError("case_expects_human_review 必须为 bool 或 None")
    if not isinstance(actual_human_review, bool):
        raise ValueError("actual_human_review 必须为 bool")
    return actual_human_review == case_expects_human_review


# ------------------------------------------------------------------ #
# Convenience builder
# ------------------------------------------------------------------ #


def build_phase7_metrics_for_case(
    *,
    output_valid: bool,
    citation_count: int,
    valid_citations: int,
    detected_types: set[str],
    expected_types: list[str],
    detected_categories: set[str],
    expected_categories: list[str],
    total_required_fields: int,
    filled_fields: int,
    case_expects_human_review: bool | None,
    actual_human_review: bool,
) -> Phase7EvalMetrics:
    return Phase7EvalMetrics(
        schema_valid=evaluate_schema_valid(output_valid=output_valid),
        citation_completeness=evaluate_citation_completeness(
            citation_count=citation_count,
            valid_citations=valid_citations,
        ),
        category_match=evaluate_category_match(
            detected_types=detected_types,
            expected_types=expected_types,
        )
        and evaluate_issue_category_match(
            detected_categories=detected_categories,
            expected_categories=expected_categories,
        ),
        required_field_completeness=evaluate_required_field_completeness(
            total_required_fields=total_required_fields,
            filled_fields=filled_fields,
        ),
        human_decision_match=evaluate_human_decision_match(
            case_expects_human_review=case_expects_human_review,
            actual_human_review=actual_human_review,
        ),
    )


# ------------------------------------------------------------------ #
# Aggregate helpers
# ------------------------------------------------------------------ #


def aggregate_metrics(
    results: list[Phase7EvalResult],
) -> dict[str, float]:
    """对多个 Case 的结果做等权重聚合。

    返回：
    - schema_valid_rate: 0.0-1.0
    - avg_citation_completeness: 0.0-1.0
    - category_match_rate: 0.0-1.0
    - avg_field_completeness: 0.0-1.0
    - human_decision_match_rate: 0.0-1.0（仅计算涉及人工决策的 cases）
    - all_correct_rate: 0.0-1.0
    """
    if not results:
        raise ValueError("results 不能为空")

    n = len(results)
    schema_count = sum(1 for r in results if r.metrics.schema_valid)
    citation_sum = sum(r.metrics.citation_completeness for r in results)
    cat_count = sum(1 for r in results if r.metrics.category_match)
    field_sum = sum(r.metrics.required_field_completeness for r in results)

    human_results = [r for r in results if r.metrics.human_decision_match is not None]
    human_count = (
        sum(1 for r in human_results if r.metrics.human_decision_match) if human_results else 0
    )
    human_total = len(human_results)

    all_correct_count = sum(1 for r in results if r.metrics.all_correct)

    return {
        "schema_valid_rate": schema_count / n,
        "avg_citation_completeness": citation_sum / n,
        "category_match_rate": cat_count / n,
        "avg_field_completeness": field_sum / n,
        "human_decision_match_rate": human_count / human_total if human_total > 0 else 1.0,
        "all_correct_rate": all_correct_count / n,
    }
