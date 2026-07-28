#!/usr/bin/env python3
"""Phase 5 Evaluation CLI runner——加载 dataset 并运行确定性评估。

默认不调用任何模型。提供 --run-fake 模式使用确定性 fake 输出验证指标框架。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Allow running from project root
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT / "src"))
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from evals.phase5.phase5_eval_dataset import load_phase5_eval_dataset  # noqa: E402
from evals.phase5.phase5_eval_metrics import (  # noqa: E402
    build_metrics_for_case,
)


def _run_fake_metric_for_case(case) -> dict:
    """使用确定性 fake 值生成评估指标，验证框架可用。"""
    if case.case_id == "case-01-normal":
        return {
            "output_valid": True,
            "requirements_extracted": True,
            "detected_issue_categories": set(),
            "actual_risk_level": "low",
            "actual_human_review": False,
            "all_handles_resolvable": True,
            "first_run_count": 1,
            "second_run_count": 1,
            "results_identical": True,
        }
    elif case.case_id == "case-02-conflict":
        return {
            "output_valid": True,
            "requirements_extracted": True,
            "detected_issue_categories": {"direct_conflict"},
            "actual_risk_level": "high",
            "actual_human_review": True,
            "all_handles_resolvable": True,
            "first_run_count": 2,
            "second_run_count": 2,
            "results_identical": True,
        }
    elif case.case_id == "case-03-insufficient-evidence":
        return {
            "output_valid": True,
            "requirements_extracted": True,
            "detected_issue_categories": {"insufficient_evidence"},
            "actual_risk_level": "high",
            "actual_human_review": True,
            "all_handles_resolvable": True,
            "first_run_count": 1,
            "second_run_count": 1,
            "results_identical": True,
        }
    else:
        return {
            "output_valid": False,
            "requirements_extracted": False,
            "detected_issue_categories": set(),
            "actual_risk_level": None,
            "actual_human_review": False,
            "all_handles_resolvable": False,
            "first_run_count": 0,
            "second_run_count": 0,
            "results_identical": False,
        }


def run_fake_evaluation(dataset_path: str) -> list[dict]:
    """对每个 case 使用 fake 值运行指标，返回结果列表。"""
    dataset = load_phase5_eval_dataset(dataset_path)
    results: list[dict] = []

    for case in dataset.cases:
        fake = _run_fake_metric_for_case(case)
        metrics = build_metrics_for_case(
            output_valid=fake["output_valid"],
            requirements_extracted=fake["requirements_extracted"],
            expected_requirement_present=case.expected_requirement_present,
            detected_issue_categories=fake["detected_issue_categories"],
            expected_issue_categories=case.expected_issue_categories,
            actual_risk_level=fake["actual_risk_level"],
            expected_risk_levels=case.expected_risk_level,
            actual_human_review=fake["actual_human_review"],
            expected_human_review=case.expected_human_review,
            all_handles_resolvable=fake["all_handles_resolvable"],
            first_run_count=fake["first_run_count"],
            second_run_count=fake["second_run_count"],
            results_identical=fake["results_identical"],
        )
        results.append(
            {
                "case_id": case.case_id,
                "all_correct": metrics.all_correct,
                "metrics": {
                    "structured_output_valid": metrics.structured_output_valid,
                    "requirement_present": metrics.requirement_present,
                    "expected_issue_categories_found": metrics.expected_issue_categories_found,
                    "risk_hitl_routing_correct": metrics.risk_hitl_routing_correct,
                    "citation_handles_valid": metrics.citation_handles_valid,
                    "idempotent": metrics.idempotent,
                },
            }
        )

    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Phase 5 Evaluation Runner")
    parser.add_argument(
        "--dataset",
        default=str(Path(__file__).resolve().parent / "phase5_eval_cases.jsonl"),
        help="Phase 5 eval cases JSONL path",
    )
    parser.add_argument(
        "--run-fake", action="store_true", help="Run with deterministic fake outputs"
    )
    parser.add_argument("--output", help="Optional JSON output path")
    args = parser.parse_args()

    try:
        if args.run_fake:
            results = run_fake_evaluation(args.dataset)
        else:
            # 加载并验证 dataset 格式
            dataset = load_phase5_eval_dataset(args.dataset)
            print(f"Dataset loaded: {len(dataset.cases)} cases")
            print("Run with --run-fake to exercise deterministic metrics.")
            results = []

        if results:
            output_json = json.dumps(results, ensure_ascii=False, indent=2, sort_keys=True)
            print(output_json)
            if args.output:
                with open(args.output, "w", encoding="utf-8") as f:
                    f.write(output_json)
                    f.write("\n")
    except (ValueError, FileNotFoundError) as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
