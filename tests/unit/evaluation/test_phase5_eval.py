"""Phase 5 Evaluation unit tests——dataset loader + deterministic metrics。"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

from evals.phase5.phase5_eval_dataset import load_phase5_eval_dataset
from evals.phase5.phase5_eval_metrics import (
    build_metrics_for_case,
    evaluate_citation_handles,
    evaluate_idempotency,
    evaluate_issue_categories,
    evaluate_requirement_present,
    evaluate_risk_hitl_routing,
    evaluate_structured_output,
)


class TestPhase5EvalDataset:
    def test_load_three_cases(self) -> None:
        path = (
            Path(__file__).resolve().parent.parent.parent.parent
            / "evals/phase5/phase5_eval_cases.jsonl"
        )
        dataset = load_phase5_eval_dataset(path)
        assert len(dataset.cases) == 3
        case_ids = {c.case_id for c in dataset.cases}
        assert case_ids == {"case-01-normal", "case-02-conflict", "case-03-insufficient-evidence"}

    def test_load_missing_file(self) -> None:
        with pytest.raises(FileNotFoundError):
            load_phase5_eval_dataset("/nonexistent/path.jsonl")

    def _write_temp_jsonl(self, lines: list[str]) -> str:
        """Write lines to a temp file, close it, return path. Caller must unlink."""
        fd, path = tempfile.mkstemp(suffix=".jsonl")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            for line in lines:
                f.write(line)
        return path

    def test_duplicate_case_id(self) -> None:
        path = self._write_temp_jsonl(
            [
                '{"case_id": "dup", "description": "d1", "expected_requirement_present": true, '
                '"expected_issue_categories": [], "expected_risk_level": ["low"], '
                '"expected_human_review": false, "tags": []}\n',
                '{"case_id": "dup", "description": "d2", "expected_requirement_present": true, '
                '"expected_issue_categories": [], "expected_risk_level": ["low"], '
                '"expected_human_review": false, "tags": []}\n',
            ]
        )
        try:
            with pytest.raises(ValueError, match="duplicate"):
                load_phase5_eval_dataset(path)
        finally:
            Path(path).unlink(missing_ok=True)

    def test_invalid_issue_category_rejected(self) -> None:
        path = self._write_temp_jsonl(
            [
                '{"case_id": "bad", "description": "d", "expected_requirement_present": true, '
                '"expected_issue_categories": ["nonexistent_cat"], "expected_risk_level": ["low"], '
                '"expected_human_review": false, "tags": []}\n',
            ]
        )
        try:
            with pytest.raises(ValueError):
                load_phase5_eval_dataset(path)
        finally:
            Path(path).unlink(missing_ok=True)

    def test_invalid_risk_level_rejected(self) -> None:
        path = self._write_temp_jsonl(
            [
                '{"case_id": "bad", "description": "d", "expected_requirement_present": true, '
                '"expected_issue_categories": [], "expected_risk_level": ["extreme"], '
                '"expected_human_review": false, "tags": []}\n',
            ]
        )
        try:
            with pytest.raises(ValueError):
                load_phase5_eval_dataset(path)
        finally:
            Path(path).unlink(missing_ok=True)

    def test_expected_human_review_must_be_bool(self) -> None:
        path = self._write_temp_jsonl(
            [
                '{"case_id": "bad", "description": "d", "expected_requirement_present": true, '
                '"expected_issue_categories": [], "expected_risk_level": ["low"], '
                '"expected_human_review": "yes", "tags": []}\n',
            ]
        )
        try:
            with pytest.raises(ValueError):
                load_phase5_eval_dataset(path)
        finally:
            Path(path).unlink(missing_ok=True)


class TestPhase5EvalMetrics:
    def test_structured_output_valid(self) -> None:
        assert evaluate_structured_output(output_valid=True) is True
        assert evaluate_structured_output(output_valid=False) is False

    def test_requirement_present_match(self) -> None:
        assert evaluate_requirement_present(requirements_extracted=True, expected=True) is True
        assert evaluate_requirement_present(requirements_extracted=False, expected=False) is True
        assert evaluate_requirement_present(requirements_extracted=False, expected=True) is False

    def test_issue_categories_at_least_one_match(self) -> None:
        assert (
            evaluate_issue_categories(
                detected_categories={"direct_conflict", "ambiguity"},
                expected_categories=["direct_conflict"],
            )
            is True
        )

    def test_issue_categories_any_of_alternatives(self) -> None:
        assert (
            evaluate_issue_categories(
                detected_categories={"insufficient_evidence"},
                expected_categories=["insufficient_evidence", "prompt_injection_risk"],
            )
            is True
        )

    def test_issue_categories_empty_expected(self) -> None:
        assert (
            evaluate_issue_categories(
                detected_categories=set(),
                expected_categories=[],
            )
            is True
        )
        assert (
            evaluate_issue_categories(
                detected_categories={"direct_conflict"},
                expected_categories=[],
            )
            is False
        )

    def test_issue_categories_missing(self) -> None:
        assert (
            evaluate_issue_categories(
                detected_categories={"ambiguity"},
                expected_categories=["direct_conflict", "prompt_injection_risk"],
            )
            is False
        )

    def test_risk_hitl_routing_correct_low_no_human(self) -> None:
        assert (
            evaluate_risk_hitl_routing(
                actual_risk_level="low",
                actual_human_review=False,
                expected_risk_levels=["low", "medium"],
                expected_human_review=False,
            )
            is True
        )

    def test_risk_hitl_routing_correct_high_with_human(self) -> None:
        assert (
            evaluate_risk_hitl_routing(
                actual_risk_level="high",
                actual_human_review=True,
                expected_risk_levels=["high", "critical"],
                expected_human_review=True,
            )
            is True
        )

    def test_risk_hitl_routing_wrong_level(self) -> None:
        assert (
            evaluate_risk_hitl_routing(
                actual_risk_level="critical",
                actual_human_review=True,
                expected_risk_levels=["low", "medium"],
                expected_human_review=False,
            )
            is False
        )

    def test_risk_hitl_routing_missing_human_review(self) -> None:
        assert (
            evaluate_risk_hitl_routing(
                actual_risk_level="high",
                actual_human_review=False,
                expected_risk_levels=["high", "critical"],
                expected_human_review=True,
            )
            is False
        )

    def test_citation_handles_valid(self) -> None:
        assert evaluate_citation_handles(all_handles_resolvable=True) is True
        assert evaluate_citation_handles(all_handles_resolvable=False) is False

    def test_idempotency_same_counts_identical(self) -> None:
        assert (
            evaluate_idempotency(
                first_run_result_count=3,
                second_run_result_count=3,
                results_identical=True,
            )
            is True
        )

    def test_idempotency_different_counts(self) -> None:
        assert (
            evaluate_idempotency(
                first_run_result_count=3,
                second_run_result_count=5,
                results_identical=False,
            )
            is False
        )

    def test_build_metrics_for_case_all_pass(self) -> None:
        metrics = build_metrics_for_case(
            output_valid=True,
            requirements_extracted=True,
            expected_requirement_present=True,
            detected_issue_categories={"direct_conflict"},
            expected_issue_categories=["direct_conflict"],
            actual_risk_level="high",
            expected_risk_levels=["high", "critical"],
            actual_human_review=True,
            expected_human_review=True,
            all_handles_resolvable=True,
            first_run_count=2,
            second_run_count=2,
            results_identical=True,
        )
        assert metrics.all_correct is True

    def test_build_metrics_for_case_some_fail(self) -> None:
        metrics = build_metrics_for_case(
            output_valid=True,
            requirements_extracted=False,
            expected_requirement_present=True,
            detected_issue_categories=set(),
            expected_issue_categories=[],
            actual_risk_level=None,
            expected_risk_levels=["low"],
            actual_human_review=False,
            expected_human_review=False,
            all_handles_resolvable=True,
            first_run_count=1,
            second_run_count=1,
            results_identical=True,
        )
        assert metrics.all_correct is False
        assert metrics.requirement_present is False
