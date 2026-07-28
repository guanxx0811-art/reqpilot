"""Phase 7 Runner 测试。"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest


def _write_predictions(preds: list[dict], path: str) -> None:
    with open(path, "w", encoding="utf-8") as f:
        for p in preds:
            f.write(json.dumps(p) + "\n")


def _tmp_preds(*preds: dict) -> str:
    """创建临时 predictions JSONL 并写入，返回路径。"""
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".jsonl", delete=False, encoding="utf-8"
    ) as f:
        for p in preds:
            f.write(json.dumps(p) + "\n")
        return f.name


def _pred_for_case(case_id: str, **overrides) -> dict:
    d = {
        "case_id": case_id,
        "output_valid": True,
        "predicted_requirement_types": ["functional"],
        "predicted_issue_categories": [],
        "citation_ids": ["E1"],
        "required_fields_total": 2,
        "required_fields_valid": 2,
        "actual_human_review": False,
    }
    d.update(overrides)
    return d


def _dataset_path() -> Path:
    return Path(__file__).parent.parent.parent.parent / "evals/phase7/phase7_eval_cases.jsonl"


def _pred_path() -> Path:
    return (
        Path(__file__).parent.parent.parent.parent
        / "evals/phase7/phase7_deterministic_predictions.jsonl"
    )


class TestLoadPredictions:
    def test_load_and_match(self):
        from evals.phase7.phase7_eval_runner import load_predictions

        tmp = _tmp_preds(_pred_for_case("c1"), _pred_for_case("c2"))
        try:
            preds = load_predictions(tmp)
            assert len(preds) == 2
            assert "c1" in preds
            assert preds["c1"].citation_ids == ["E1"]
        finally:
            Path(tmp).unlink()

    def test_rejects_duplicate_case_id(self):
        from evals.phase7.phase7_eval_runner import load_predictions

        tmp = _tmp_preds(_pred_for_case("c1"), _pred_for_case("c1"))
        try:
            with pytest.raises(ValueError, match="duplicate case_id"):
                load_predictions(tmp)
        finally:
            Path(tmp).unlink()

    def test_rejects_missing_field(self):
        from evals.phase7.phase7_eval_runner import load_predictions

        tmp = _tmp_preds({"case_id": "c1"})
        try:
            with pytest.raises(ValueError, match="缺少字段"):
                load_predictions(tmp)
        finally:
            Path(tmp).unlink()


class TestValidatePredictions:
    def test_unknown_case_id_raises(self):
        from evals.phase7.phase7_eval_dataset import load_phase7_eval_dataset
        from evals.phase7.phase7_eval_runner import validate_predictions_for_dataset

        dataset = load_phase7_eval_dataset(str(_dataset_path()))
        preds = {"unknown-999": "..."}  # type: ignore[dict-item]
        with pytest.raises(ValueError, match="unknown case_ids"):
            validate_predictions_for_dataset(dataset, preds)  # type: ignore[arg-type]


class TestDeterministicRunner:
    def test_run_with_predictions(self):
        from evals.phase7.phase7_eval_dataset import load_phase7_eval_dataset
        from evals.phase7.phase7_eval_runner import (
            EvalConfiguration,
            load_predictions,
            run_deterministic_evaluation,
        )

        dataset = load_phase7_eval_dataset(str(_dataset_path()))
        preds = load_predictions(str(_pred_path()))

        result = run_deterministic_evaluation(
            dataset,
            EvalConfiguration(
                model_role="standard",
                prompt_version="requirement_extraction_v1",
                evidence_max_items=10,
                evidence_max_chars=4000,
            ),
            predictions=preds,
        )
        assert len(result.results) == len(dataset.cases)
        assert len(result.failed_cases) == 0

    def test_missing_prediction_records_failure(self):
        from evals.phase7.phase7_eval_dataset import load_phase7_eval_dataset
        from evals.phase7.phase7_eval_runner import (
            EvalConfiguration,
            run_deterministic_evaluation,
        )

        dataset = load_phase7_eval_dataset(str(_dataset_path()))
        # 空 predictions ——所有 case 都失败
        result = run_deterministic_evaluation(
            dataset,
            EvalConfiguration(
                model_role="standard",
                prompt_version="requirement_extraction_v1",
                evidence_max_items=10,
                evidence_max_chars=4000,
            ),
            predictions={},
        )
        assert len(result.results) == 0
        assert len(result.failed_cases) == len(dataset.cases)

    def test_unknown_predictions_raises(self):
        """直接调用 runner，predictions 含 unknown case_id 时抛 ValueError。"""
        from evals.phase7.phase7_eval_dataset import load_phase7_eval_dataset
        from evals.phase7.phase7_eval_runner import (
            EvalConfiguration,
            run_deterministic_evaluation,
        )

        dataset = load_phase7_eval_dataset(str(_dataset_path()))
        preds = {"unknown-999": "..."}  # type: ignore[dict-item]
        with pytest.raises(ValueError, match="unknown case_ids"):
            run_deterministic_evaluation(
                dataset,
                EvalConfiguration(
                    model_role="standard",
                    prompt_version="requirement_extraction_v1",
                    evidence_max_items=10,
                    evidence_max_chars=4000,
                ),
                predictions=preds,  # type: ignore[arg-type]
            )

    def test_no_model_called(self):
        from evals.phase7.phase7_eval_dataset import load_phase7_eval_dataset
        from evals.phase7.phase7_eval_runner import (
            EvalConfiguration,
            load_predictions,
            run_deterministic_evaluation,
        )

        dataset = load_phase7_eval_dataset(str(_dataset_path()))
        preds = load_predictions(str(_pred_path()))

        result = run_deterministic_evaluation(
            dataset,
            EvalConfiguration(
                model_role="standard",
                prompt_version="requirement_extraction_v1",
                evidence_max_items=10,
                evidence_max_chars=4000,
            ),
            predictions=preds,
        )
        for cr in result.call_records:
            assert len(cr.calls) == 0


class TestBaselineReport:
    def test_report_no_empty_recommendation(self):
        from evals.phase7.phase7_eval_dataset import load_phase7_eval_dataset
        from evals.phase7.phase7_eval_runner import (
            EvalConfiguration,
            build_baseline_report,
            load_predictions,
            run_deterministic_evaluation,
        )

        dataset = load_phase7_eval_dataset(str(_dataset_path()))
        preds = load_predictions(str(_pred_path()))
        rr = run_deterministic_evaluation(
            dataset,
            EvalConfiguration(
                model_role="standard",
                prompt_version="requirement_extraction_v1",
                evidence_max_items=10,
                evidence_max_chars=4000,
            ),
            predictions=preds,
        )
        report = build_baseline_report([rr], dataset)
        assert report["recommendation"] != ""
        assert report["token_usage_available"] is False
        assert "token_usage_note" in report

    def test_report_real_model_used_false(self):
        from evals.phase7.phase7_eval_dataset import load_phase7_eval_dataset
        from evals.phase7.phase7_eval_runner import (
            EvalConfiguration,
            build_baseline_report,
            load_predictions,
            run_deterministic_evaluation,
        )

        dataset = load_phase7_eval_dataset(str(_dataset_path()))
        preds = load_predictions(str(_pred_path()))
        rr = run_deterministic_evaluation(
            dataset,
            EvalConfiguration(
                model_role="standard",
                prompt_version="requirement_extraction_v1",
                evidence_max_items=10,
                evidence_max_chars=4000,
            ),
            predictions=preds,
        )
        report = build_baseline_report([rr], dataset)
        assert report["real_model_used"] is False


class TestEvidenceFiltering:
    def test_max_items_cutoff(self):
        from evals.phase7.phase7_eval_dataset import EvidenceItem
        from evals.phase7.phase7_eval_runner import _filter_evidence

        evidence = [
            EvidenceItem(evidence_id="E1", text="aaa", reference="r1"),
            EvidenceItem(evidence_id="E2", text="bbb", reference="r2"),
            EvidenceItem(evidence_id="E3", text="ccc", reference="r3"),
        ]
        filtered, count, chars = _filter_evidence(evidence, max_items=2, max_chars=1000)
        assert count == 2
        assert filtered[0].evidence_id == "E1"
        assert chars == 6

    def test_max_chars_cutoff(self):
        from evals.phase7.phase7_eval_dataset import EvidenceItem
        from evals.phase7.phase7_eval_runner import _filter_evidence

        evidence = [
            EvidenceItem(evidence_id="E1", text="abcdef", reference="r1"),
            EvidenceItem(evidence_id="E2", text="ghijkl", reference="r2"),
        ]
        filtered, count, chars = _filter_evidence(evidence, max_items=10, max_chars=5)
        assert count == 1
        assert filtered[0].evidence_id == "E1"
        assert len(filtered[0].text) <= 5
        assert chars == 5

    def test_first_item_exceeds_max_chars(self):
        from evals.phase7.phase7_eval_dataset import EvidenceItem
        from evals.phase7.phase7_eval_runner import _filter_evidence

        evidence = [
            EvidenceItem(evidence_id="E1", text="toolongtext", reference="r1"),
        ]
        filtered, count, chars = _filter_evidence(evidence, max_items=10, max_chars=5)
        assert count == 1
        assert filtered[0].evidence_id == "E1"
        assert len(filtered[0].text) == 5
        assert chars == 5

    def test_max_items_and_max_chars_together(self):
        from evals.phase7.phase7_eval_dataset import EvidenceItem
        from evals.phase7.phase7_eval_runner import _filter_evidence

        evidence = [
            EvidenceItem(evidence_id="E1", text="aaaa", reference="r1"),
            EvidenceItem(evidence_id="E2", text="bbbb", reference="r2"),
            EvidenceItem(evidence_id="E3", text="cccc", reference="r3"),
        ]
        filtered, count, chars = _filter_evidence(evidence, max_items=2, max_chars=6)
        assert count == 2
        assert chars == 6

    def test_rejects_non_positive_params(self):
        from evals.phase7.phase7_eval_dataset import EvidenceItem
        from evals.phase7.phase7_eval_runner import _filter_evidence

        evidence = [EvidenceItem(evidence_id="E1", text="a", reference="r1")]
        with pytest.raises(ValueError, match="max_items"):
            _filter_evidence(evidence, max_items=0, max_chars=100)
        with pytest.raises(ValueError, match="max_chars"):
            _filter_evidence(evidence, max_items=10, max_chars=0)


class TestPromptVersions:
    def test_v1_v2_different(self):
        from evals.phase7.phase7_eval_dataset import EvidenceItem, Phase7EvalCase
        from evals.phase7.phase7_eval_runner import _build_messages_v1, _build_messages_v2

        case = Phase7EvalCase(
            case_id="test",
            title="t",
            description="d",
            task="test task",
            evidence=[EvidenceItem(evidence_id="E1", text="test text", reference="ref")],
        )
        s1, u1 = _build_messages_v1(case, case.evidence)
        s2, u2 = _build_messages_v2(case, case.evidence)

        assert s1.content != s2.content
        assert u1.content != u2.content
