"""Phase 7 Runner 测试——仅 deterministic 模式和 report schema。"""

from __future__ import annotations

import json
from pathlib import Path


class TestDeterministicRunner:
    def test_run_all_cases(self):
        """确定性 runner 应覆盖所有 22 cases。"""
        from evals.phase7.phase7_eval_dataset import load_phase7_eval_dataset
        from evals.phase7.phase7_eval_runner import run_deterministic_evaluation

        path = Path(__file__).parent.parent.parent.parent / "evals/phase7/phase7_eval_cases.jsonl"
        dataset = load_phase7_eval_dataset(str(path))
        result = run_deterministic_evaluation(dataset)
        assert len(result.results) >= 20
        assert len(result.failed_cases) == 0

    def test_aggregate_has_expected_keys(self):
        """聚合结果应包含所有预期 key。"""
        from evals.phase7.phase7_eval_dataset import load_phase7_eval_dataset
        from evals.phase7.phase7_eval_runner import run_deterministic_evaluation

        path = Path(__file__).parent.parent.parent.parent / "evals/phase7/phase7_eval_cases.jsonl"
        dataset = load_phase7_eval_dataset(str(path))
        result = run_deterministic_evaluation(dataset)
        agg = result.aggregate
        assert "schema_valid_rate" in agg
        assert "avg_citation_completeness" in agg
        assert "category_match_rate" in agg
        assert "avg_field_completeness" in agg
        assert "human_decision_match_rate" in agg
        assert "all_correct_rate" in agg

    def test_special_cases(self):
        """特殊 case 应得到预期指标。"""
        from evals.phase7.phase7_eval_dataset import load_phase7_eval_dataset
        from evals.phase7.phase7_eval_runner import run_deterministic_evaluation

        path = Path(__file__).parent.parent.parent.parent / "evals/phase7/phase7_eval_cases.jsonl"
        dataset = load_phase7_eval_dataset(str(path))
        result = run_deterministic_evaluation(dataset)

        by_id = {r.case_id: r for r in result.results}

        # p7-06: 模拟 citation 不完整
        c6 = by_id["p7-06-incomplete-citation"]
        assert c6.metrics.citation_completeness == 0.0

        # p7-20: 模拟 schema 异常
        c20 = by_id["p7-20-schema-edge"]
        assert c20.metrics.schema_valid is False

        # p7-09: HITL case
        c9 = by_id["p7-09-hitl-high-risk"]
        assert c9.metrics.human_decision_match is True


class TestBaselineReport:
    def test_report_schema(self):
        """baseline report 应包含所有必需字段。"""
        from evals.phase7.phase7_eval_dataset import load_phase7_eval_dataset
        from evals.phase7.phase7_eval_runner import (
            build_baseline_report,
            run_deterministic_evaluation,
        )

        path = Path(__file__).parent.parent.parent.parent / "evals/phase7/phase7_eval_cases.jsonl"
        dataset = load_phase7_eval_dataset(str(path))
        run_result = run_deterministic_evaluation(dataset)
        report = build_baseline_report([run_result], dataset)

        required_keys = [
            "report_version",
            "generated_at",
            "dataset_version",
            "total_cases",
            "executed_cases",
            "failed_cases",
            "configurations",
            "aggregate_metrics",
            "per_case_results",
            "errors",
            "real_model_used",
            "recommendation",
        ]
        for key in required_keys:
            assert key in report, f"Missing key: {key}"

        assert report["total_cases"] >= 20
        assert report["real_model_used"] is False
        assert isinstance(report["configurations"], list)
        assert len(report["configurations"]) >= 1

    def test_report_json_serializable(self):
        """报告应可序列化为 JSON。"""
        from evals.phase7.phase7_eval_dataset import load_phase7_eval_dataset
        from evals.phase7.phase7_eval_runner import (
            build_baseline_report,
            run_deterministic_evaluation,
        )

        path = Path(__file__).parent.parent.parent.parent / "evals/phase7/phase7_eval_cases.jsonl"
        dataset = load_phase7_eval_dataset(str(path))
        run_result = run_deterministic_evaluation(dataset)
        report = build_baseline_report([run_result], dataset)

        serialized = json.dumps(report, ensure_ascii=False, indent=2)
        assert len(serialized) > 0
        re_read = json.loads(serialized)
        assert re_read["total_cases"] == report["total_cases"]
