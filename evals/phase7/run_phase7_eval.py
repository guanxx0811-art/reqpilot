#!/usr/bin/env python3
"""Phase 7 Evaluation CLI runner。

命令：
- validate：验证 Dataset 格式与交叉校验
- run-deterministic：加载 predictions 文件，计算 metrics
- run-real-model：逐 Case 调用模型（需 --real-model）
- import-manual-scores：导入人工评分
- aggregate：合并多个 report
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT / "src"))
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))


def _default_dataset_path() -> str:
    return str(Path(__file__).resolve().parent / "phase7_eval_cases.jsonl")


def _default_predictions_path() -> str:
    return str(Path(__file__).resolve().parent / "phase7_deterministic_predictions.jsonl")


def _default_output_path() -> str:
    return str(Path(__file__).resolve().parent / "phase7_baseline_report.json")


# ------------------------------------------------------------------ #
# validate
# ------------------------------------------------------------------ #


def cmd_validate(args: argparse.Namespace) -> int:
    from evals.phase7.phase7_eval_dataset import load_phase7_eval_dataset

    try:
        dataset = load_phase7_eval_dataset(args.dataset)
        print(f"[OK] Dataset valid: {len(dataset.cases)} cases")
        for case in dataset.cases:
            ev_count = len(case.evidence)
            print(f"  [{case.case_id}] {case.title} ({case.category}, {ev_count} evidence items)")
        return 0
    except (ValueError, FileNotFoundError) as e:
        print(f"[FAIL] Dataset validation failed: {e}", file=sys.stderr)
        return 1


# ------------------------------------------------------------------ #
# run-deterministic
# ------------------------------------------------------------------ #


def cmd_run_deterministic(args: argparse.Namespace) -> int:
    from evals.phase7.phase7_eval_dataset import load_phase7_eval_dataset
    from evals.phase7.phase7_eval_runner import (
        EvalConfiguration,
        build_baseline_report,
        load_predictions,
        run_deterministic_evaluation,
    )

    try:
        dataset = load_phase7_eval_dataset(args.dataset)
        predictions = load_predictions(args.predictions)

        # 交叉校验 predictions 与 dataset
        pred_ids = set(predictions.keys())
        case_ids = {c.case_id for c in dataset.cases}
        missing_preds = case_ids - pred_ids
        unknown_preds = pred_ids - case_ids
        errors: list[str] = []
        if missing_preds:
            errors.append(
                f"Predictions missing for cases: {sorted(missing_preds)}"
            )
        if unknown_preds:
            errors.append(
                f"Predictions contain unknown case_ids: {sorted(unknown_preds)}"
            )
        if errors:
            for err in errors:
                print(f"[FAIL] {err}", file=sys.stderr)
            return 1

        configs: list[EvalConfiguration] = [
            EvalConfiguration(
                model_role="standard",
                prompt_version="requirement_extraction_v1",
                evidence_max_items=10,
                evidence_max_chars=4000,
            ),
        ]

        run_results = []
        for config in configs:
            result = run_deterministic_evaluation(dataset, config, predictions=predictions)
            run_results.append(result)
            label = f"{config.model_role}/{config.prompt_version}"
            print(
                f"  {label}: {result.aggregate.get('all_correct_rate', 0):.2%} all_correct "
                f"({len(result.results)} cases, {len(result.failed_cases)} failed)"
            )

        report = build_baseline_report(run_results, dataset)
        _write_report(report, args.output)
        print(f"[OK] Report written to {args.output}")
        return 0

    except (ValueError, FileNotFoundError) as e:
        print(f"[FAIL] Evaluation failed: {e}", file=sys.stderr)
        return 1


# ------------------------------------------------------------------ #
# run-real-model
# ------------------------------------------------------------------ #


def cmd_run_real_model(args: argparse.Namespace) -> int:
    if not args.real_model:
        print(
            "ERROR: Real model evaluation requires --real-model flag.\n"
            "This will make actual API calls to GLM-5.2 and may incur costs.",
            file=sys.stderr,
        )
        return 1

    from evals.phase7.phase7_eval_dataset import load_phase7_eval_dataset
    from evals.phase7.phase7_eval_runner import (
        EvalConfiguration,
        build_baseline_report,
        run_real_model_evaluation,
    )

    try:
        dataset = load_phase7_eval_dataset(args.dataset)

        from apps.api.dependencies import build_model_gateway

        model_gateway = build_model_gateway()

        configs: list[EvalConfiguration] = [
            EvalConfiguration(
                model_role="standard",
                prompt_version="requirement_extraction_v1",
                evidence_max_items=args.evidence_max_items,
                evidence_max_chars=args.evidence_max_chars,
            ),
        ]

        if args.reasoning:
            configs.append(
                EvalConfiguration(
                    model_role="reasoning",
                    prompt_version="requirement_extraction_v1",
                    evidence_max_items=args.evidence_max_items,
                    evidence_max_chars=args.evidence_max_chars,
                )
            )

        if args.prompt_v2:
            configs.append(
                EvalConfiguration(
                    model_role="standard",
                    prompt_version="requirement_extraction_v2",
                    evidence_max_items=args.evidence_max_items,
                    evidence_max_chars=args.evidence_max_chars,
                )
            )

        run_results = []
        for config in configs:
            print(f"Running {config.model_role}/{config.prompt_version}...")
            result = run_real_model_evaluation(
                dataset, model_gateway, config, continue_on_failure=True,
            )
            run_results.append(result)
            ag = result.aggregate
            print(
                f"  {config.model_role}/{config.prompt_version}: "
                f"{ag.get('all_correct_rate', 0):.2%} all_correct "
                f"({len(result.results)} cases, {len(result.failed_cases)} failed, "
                f"{result.latency_ms_total:.0f}ms)"
            )

        report = build_baseline_report(run_results, dataset)
        _write_report(report, args.output)
        print(f"[OK] Report written to {args.output}")
        return 0

    except (ValueError, FileNotFoundError) as e:
        print(f"[FAIL] Evaluation failed: {e}", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"[FAIL] Unexpected error: {type(e).__name__}: {e}", file=sys.stderr)
        return 2


# ------------------------------------------------------------------ #
# import-manual-scores
# ------------------------------------------------------------------ #


def cmd_import_manual_scores(args: argparse.Namespace) -> int:
    from evals.phase7.phase7_eval_dataset import load_phase7_eval_dataset
    from evals.phase7.phase7_manual_score import load_manual_scores, merge_manual_scores_into_report

    try:
        dataset = load_phase7_eval_dataset(args.dataset)
        valid_ids = frozenset(c.case_id for c in dataset.cases)
        scores = load_manual_scores(args.scores, valid_case_ids=valid_ids)
        print(f"[OK] Loaded {len(scores.records)} manual scores")

        if args.report:
            with open(args.report, encoding="utf-8") as f:
                report = json.load(f)
            merged = merge_manual_scores_into_report(report, scores)
            _write_report(merged, args.output or args.report)
            print(f"[OK] Merged report written to {args.output or args.report}")
        else:
            print("Scores loaded. Use --report to merge with an existing report.")

        return 0

    except (ValueError, FileNotFoundError) as e:
        print(f"[FAIL] Manual score import failed: {e}", file=sys.stderr)
        return 1


# ------------------------------------------------------------------ #
# aggregate
# ------------------------------------------------------------------ #


def cmd_aggregate(args: argparse.Namespace) -> int:
    """合并多个 report JSON 文件为一个聚合报告。"""
    if not args.reports:
        print("[FAIL] --reports is required", file=sys.stderr)
        return 1

    reports: list[dict] = []
    for path in args.reports:
        try:
            with open(path, encoding="utf-8") as f:
                r = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError) as e:
            print(f"[FAIL] Cannot read report {path}: {e}", file=sys.stderr)
            return 1
        if not isinstance(r, dict):
            print(f"[FAIL] Report {path} is not a JSON object", file=sys.stderr)
            return 1
        reports.append(r)

    total_cases = 0
    total_executed = 0
    total_failed = 0
    all_configs: list[dict] = []
    merged_errors: list[dict] = []
    merged_per_case: list[dict] = []

    for r in reports:
        total_cases = max(total_cases, r.get("total_cases", 0))
        total_executed += r.get("executed_cases", 0)
        total_failed += r.get("failed_cases", 0)
        all_configs.extend(r.get("configurations", []))
        merged_errors.extend(r.get("errors", []))
        merged_per_case.extend(r.get("per_case_results", []))

    # 从 per_case_results 重新计算 aggregate metrics
    n = len(merged_per_case)
    if n == 0:
        aggregate_metrics: dict[str, float] = {}
    else:
        schema_valid_count = 0
        citation_sum = 0.0
        cat_match_count = 0
        field_sum = 0.0
        human_match_count = 0
        human_total = 0
        all_correct_count = 0

        for cr in merged_per_case:
            m = cr.get("metrics")
            if not isinstance(m, dict):
                raise ValueError(f"case {cr.get('case_id', '?')}: metrics 不是 dict")

            try:
                if m.get("schema_valid") is True:
                    schema_valid_count += 1
                citation_sum += float(m.get("citation_completeness", 0))
                if m.get("category_match") is True:
                    cat_match_count += 1
                field_sum += float(m.get("required_field_completeness", 0))
                if m.get("human_decision_match") is not None:
                    human_total += 1
                    if m.get("human_decision_match") is True:
                        human_match_count += 1
                if m.get("all_correct") is True:
                    all_correct_count += 1
            except (TypeError, ValueError) as e:
                raise ValueError(
                    f"case {cr.get('case_id', '?')}: invalid metric value: {e}"
                ) from e

        aggregate_metrics = {
            "schema_valid_rate": schema_valid_count / n,
            "avg_citation_completeness": citation_sum / n,
            "category_match_rate": cat_match_count / n,
            "avg_field_completeness": field_sum / n,
            "human_decision_match_rate": (
                human_match_count / human_total if human_total > 0 else 1.0
            ),
            "all_correct_rate": all_correct_count / n,
        }

    recommendation = "review_failed_cases" if total_failed > 0 else "ready_for_demo"

    output: dict = {
        "aggregate_version": "1.0.0",
        "generated_at": _now_utc_simple(),
        "source_reports": [str(p) for p in args.reports],
        "total_cases": total_cases,
        "executed_cases": total_executed,
        "failed_cases": total_failed,
        "configurations": all_configs,
        "aggregate_metrics": aggregate_metrics,
        "per_case_results": merged_per_case,
        "errors": merged_errors,
        "recommendation": recommendation,
    }

    _write_report(output, args.output)
    print(f"[OK] Aggregate report written to {args.output}")
    return 0


def _now_utc_simple() -> str:
    from datetime import UTC, datetime
    return datetime.now(UTC).isoformat()


# ------------------------------------------------------------------ #
# Helpers
# ------------------------------------------------------------------ #


def _write_report(report: dict, output_path: str) -> None:
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Phase 7 Evaluation Runner")
    sub = parser.add_subparsers(dest="command", help="Commands")

    # validate
    p_val = sub.add_parser("validate", help="Validate dataset")
    p_val.add_argument("--dataset", default=_default_dataset_path())

    # run-deterministic
    p_det = sub.add_parser("run-deterministic", help="Deterministic evaluation")
    p_det.add_argument("--dataset", default=_default_dataset_path())
    p_det.add_argument("--predictions", default=_default_predictions_path())
    p_det.add_argument("--output", default=_default_output_path())

    # run-real-model
    p_real = sub.add_parser("run-real-model", help="Real model evaluation")
    p_real.add_argument("--real-model", action="store_true",
                        help="Explicit opt-in [REQUIRED]")
    p_real.add_argument("--dataset", default=_default_dataset_path())
    p_real.add_argument("--output", default=_default_output_path())
    p_real.add_argument("--reasoning", action="store_true")
    p_real.add_argument("--prompt-v2", action="store_true")
    p_real.add_argument("--evidence-max-items", type=int, default=10)
    p_real.add_argument("--evidence-max-chars", type=int, default=4000)

    # import-manual-scores
    p_ms = sub.add_parser("import-manual-scores", help="Import manual scores")
    p_ms.add_argument("--dataset", default=_default_dataset_path())
    p_ms.add_argument("--scores", required=True)
    p_ms.add_argument("--report")
    p_ms.add_argument("--output")

    # aggregate
    p_agg = sub.add_parser("aggregate", help="Aggregate reports")
    p_agg.add_argument("--reports", nargs="+", required=True)
    p_agg.add_argument("--output", required=True)

    args = parser.parse_args()

    if args.command == "validate":
        sys.exit(cmd_validate(args))
    elif args.command == "run-deterministic":
        sys.exit(cmd_run_deterministic(args))
    elif args.command == "run-real-model":
        sys.exit(cmd_run_real_model(args))
    elif args.command == "import-manual-scores":
        sys.exit(cmd_import_manual_scores(args))
    elif args.command == "aggregate":
        sys.exit(cmd_aggregate(args))
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
