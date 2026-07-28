"""Phase 7 Metrics 确定性指标测试。"""

from __future__ import annotations

import pytest


class TestSchemaValid:
    def test_valid_output(self):
        from evals.phase7.phase7_eval_metrics import evaluate_schema_valid

        assert evaluate_schema_valid(output_valid=True) is True

    def test_invalid_output(self):
        from evals.phase7.phase7_eval_metrics import evaluate_schema_valid

        assert evaluate_schema_valid(output_valid=False) is False

    def test_rejects_non_bool(self):
        from evals.phase7.phase7_eval_metrics import evaluate_schema_valid

        with pytest.raises(ValueError):
            evaluate_schema_valid(output_valid="yes")  # type: ignore[arg-type]


class TestCitationCompleteness:
    def test_all_valid(self):
        from evals.phase7.phase7_eval_metrics import evaluate_citation_completeness

        assert evaluate_citation_completeness(citation_count=3, valid_citations=3) == 1.0

    def test_half_valid(self):
        from evals.phase7.phase7_eval_metrics import evaluate_citation_completeness

        assert evaluate_citation_completeness(citation_count=4, valid_citations=2) == 0.5

    def test_zero_denominator(self):
        from evals.phase7.phase7_eval_metrics import evaluate_citation_completeness

        assert evaluate_citation_completeness(citation_count=0, valid_citations=0) == 1.0

    def test_valid_exceeds_total_raises(self):
        from evals.phase7.phase7_eval_metrics import evaluate_citation_completeness

        with pytest.raises(ValueError):
            evaluate_citation_completeness(citation_count=2, valid_citations=3)


class TestCategoryMatch:
    def test_match_found(self):
        from evals.phase7.phase7_eval_metrics import evaluate_category_match

        assert (
            evaluate_category_match(
                detected_types={"functional"}, expected_types=["functional", "non_functional"]
            )
            is True
        )

    def test_no_match(self):
        from evals.phase7.phase7_eval_metrics import evaluate_category_match

        assert (
            evaluate_category_match(detected_types={"data"}, expected_types=["functional"]) is False
        )

    def test_empty_expected(self):
        from evals.phase7.phase7_eval_metrics import evaluate_category_match

        assert evaluate_category_match(detected_types={"functional"}, expected_types=[]) is True


class TestIssueCategoryMatch:
    def test_expected_found(self):
        from evals.phase7.phase7_eval_metrics import evaluate_issue_category_match

        assert (
            evaluate_issue_category_match(
                detected_categories={"direct_conflict"},
                expected_categories=["direct_conflict", "ambiguity"],
            )
            is True
        )

    def test_expected_none_but_detected(self):
        from evals.phase7.phase7_eval_metrics import evaluate_issue_category_match

        assert (
            evaluate_issue_category_match(
                detected_categories={"direct_conflict"}, expected_categories=[]
            )
            is False
        )

    def test_expected_none_and_none_detected(self):
        from evals.phase7.phase7_eval_metrics import evaluate_issue_category_match

        assert (
            evaluate_issue_category_match(detected_categories=set(), expected_categories=[]) is True
        )


class TestRequiredFieldCompleteness:
    def test_all_filled(self):
        from evals.phase7.phase7_eval_metrics import evaluate_required_field_completeness

        assert (
            evaluate_required_field_completeness(total_required_fields=10, filled_fields=10) == 1.0
        )

    def test_partial(self):
        from evals.phase7.phase7_eval_metrics import evaluate_required_field_completeness

        assert (
            evaluate_required_field_completeness(total_required_fields=10, filled_fields=7) == 0.7
        )

    def test_zero_required(self):
        from evals.phase7.phase7_eval_metrics import evaluate_required_field_completeness

        assert evaluate_required_field_completeness(total_required_fields=0, filled_fields=0) == 1.0

    def test_filled_exceeds_total(self):
        from evals.phase7.phase7_eval_metrics import evaluate_required_field_completeness

        with pytest.raises(ValueError):
            evaluate_required_field_completeness(total_required_fields=5, filled_fields=10)


class TestHumanDecisionMatch:
    def test_match(self):
        from evals.phase7.phase7_eval_metrics import evaluate_human_decision_match

        assert (
            evaluate_human_decision_match(case_expects_human_review=True, actual_human_review=True)
            is True
        )

    def test_mismatch(self):
        from evals.phase7.phase7_eval_metrics import evaluate_human_decision_match

        assert (
            evaluate_human_decision_match(case_expects_human_review=True, actual_human_review=False)
            is False
        )

    def test_none_case(self):
        from evals.phase7.phase7_eval_metrics import evaluate_human_decision_match

        assert (
            evaluate_human_decision_match(case_expects_human_review=None, actual_human_review=False)
            is None
        )


class TestAggregateMetrics:
    def test_aggregate_stable(self):
        from evals.phase7.phase7_eval_metrics import (
            Phase7EvalMetrics,
            Phase7EvalResult,
            aggregate_metrics,
        )

        results = [
            Phase7EvalResult(
                case_id="c1",
                metrics=Phase7EvalMetrics(
                    schema_valid=True,
                    citation_completeness=1.0,
                    category_match=True,
                    required_field_completeness=1.0,
                    human_decision_match=True,
                ),
            ),
            Phase7EvalResult(
                case_id="c2",
                metrics=Phase7EvalMetrics(
                    schema_valid=True,
                    citation_completeness=0.5,
                    category_match=False,
                    required_field_completeness=0.8,
                    human_decision_match=False,
                ),
            ),
        ]
        agg = aggregate_metrics(results)
        assert agg["schema_valid_rate"] == 1.0
        assert agg["avg_citation_completeness"] == 0.75
        assert agg["category_match_rate"] == 0.5
        assert agg["avg_field_completeness"] == 0.9
        assert agg["human_decision_match_rate"] == 0.5
        assert agg["all_correct_rate"] == 0.5

    def test_empty_results_raises(self):
        from evals.phase7.phase7_eval_metrics import aggregate_metrics

        with pytest.raises(ValueError, match="results 不能为空"):
            aggregate_metrics([])
