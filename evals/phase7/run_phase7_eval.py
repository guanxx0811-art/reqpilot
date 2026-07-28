#!/usr/bin/env python3
"""Phase 7 Evaluation CLI runner。

支持命令：
- validate：验证 Dataset 格式
- run-deterministic：确定性评估（默认，不调用模型）
- import-manual-scores：导入人工评分
- run-real-model：真实模型评估（显式 opt-in，需要 --real-model）
- aggregate：生成完整报告

默认不调用真实模型。使用 --real-model 显式 opt-in。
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


def _default_dataset_path() -> str:
    return str(Path(__file__).resolve().parent / "phase7_eval_cases.jsonl")


def _default_output_path() -> str:
    return str(Path(__file__).resolve().parent / "phase7_baseline_report.json")


def cmd_validate(args: argparse.Namespace) -> int:
    """验证 Dataset 格式。"""
    from evals.phase7.phase7_eval_dataset import load_phase7_eval_dataset

    try:
        dataset = load_phase7_eval_dataset(args.dataset)
        print(f"[OK] Dataset valid: {len(dataset.cases)} cases")
        for case in dataset.cases:
            print(f"  [{case.case_id}] {case.title} ({case.category})")
        return 0
    except (ValueError, FileNotFoundError) as e:
        print(f"[FAIL] Dataset validation failed: {e}", file=sys.stderr)
        return 1


def cmd_run_deterministic(args: argparse.Namespace) -> int:
    """确定性评估——使用 fake 预测值。"""
    from evals.phase7.phase7_eval_dataset import load_phase7_eval_dataset
    from evals.phase7.phase7_eval_runner import (
        EvalConfiguration,
        build_baseline_report,
        run_deterministic_evaluation,
    )

    try:
        dataset = load_phase7_eval_dataset(args.dataset)

        configs: list[EvalConfiguration] = [
            EvalConfiguration(
                model_role="standard",
                prompt_version="requirement_extraction_v1",
                evidence_max_items=10,
                evidence_max_chars=4000,
            ),
            EvalConfiguration(
                model_role="reasoning",
                prompt_version="requirement_extraction_v1",
                evidence_max_items=10,
                evidence_max_chars=4000,
            ),
        ]

        if args.prompt_v2:
            configs.append(
                EvalConfiguration(
                    model_role="standard",
                    prompt_version="requirement_extraction_v2",
                    evidence_max_items=10,
                    evidence_max_chars=4000,
                )
            )

        run_results = []
        for config in configs:
            result = run_deterministic_evaluation(dataset, config)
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


def cmd_run_real_model(args: argparse.Namespace) -> int:
    """真实模型评估——需要 --real-model 显式 opt-in。"""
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

        # Build ModelGateway
        from apps.api.dependencies import build_model_gateway

        model_gateway = build_model_gateway()

        configs: list[EvalConfiguration] = [
            EvalConfiguration(
                model_role="standard",
                prompt_version="requirement_extraction_v1",
                evidence_max_items=10,
                evidence_max_chars=4000,
            ),
        ]

        if args.reasoning:
            configs.append(
                EvalConfiguration(
                    model_role="reasoning",
                    prompt_version="requirement_extraction_v1",
                    evidence_max_items=10,
                    evidence_max_chars=4000,
                )
            )

        if args.prompt_v2:
            configs.append(
                EvalConfiguration(
                    model_role="standard",
                    prompt_version="requirement_extraction_v2",
                    evidence_max_items=10,
                    evidence_max_chars=4000,
                )
            )

        run_results = []
        for config in configs:
            print(f"Running {config.model_role}/{config.prompt_version}...")
            result = run_real_model_evaluation(
                dataset,
                model_gateway,
                config,
                continue_on_failure=True,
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


def cmd_import_manual_scores(args: argparse.Namespace) -> int:
    """导入人工评分并合并到报告。"""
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


def cmd_aggregate(args: argparse.Namespace) -> int:
    """从多个 report 生成聚合报告（当前为占位——单 report 场景）。"""
    print("Aggregate: use --report to specify input report for manual score merge.")
    return 0


def _write_report(report: dict, output_path: str) -> None:
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Phase 7 Evaluation Runner")
    sub = parser.add_subparsers(dest="command", help="Evaluation commands")

    # validate
    p_validate = sub.add_parser("validate", help="Validate dataset format")
    p_validate.add_argument("--dataset", default=_default_dataset_path(), help="Dataset JSONL path")

    # run-deterministic
    p_det = sub.add_parser("run-deterministic", help="Run deterministic evaluation (no model)")
    p_det.add_argument("--dataset", default=_default_dataset_path(), help="Dataset JSONL path")
    p_det.add_argument("--output", default=_default_output_path(), help="Output JSON path")
    p_det.add_argument("--prompt-v2", action="store_true", help="Include prompt v2 config")

    # run-real-model
    p_real = sub.add_parser("run-real-model", help="Run real model evaluation")
    p_real.add_argument(
        "--real-model", action="store_true", help="Explicit opt-in for real model calls [REQUIRED]"
    )
    p_real.add_argument("--dataset", default=_default_dataset_path(), help="Dataset JSONL path")
    p_real.add_argument("--output", default=_default_output_path(), help="Output JSON path")
    p_real.add_argument("--reasoning", action="store_true", help="Include REASONING config")
    p_real.add_argument("--prompt-v2", action="store_true", help="Include prompt v2 config")

    # import-manual-scores
    p_ms = sub.add_parser("import-manual-scores", help="Import manual scores")
    p_ms.add_argument("--dataset", default=_default_dataset_path(), help="Dataset JSONL path")
    p_ms.add_argument("--scores", required=True, help="Manual scores JSON path")
    p_ms.add_argument("--report", help="Existing report to merge with")
    p_ms.add_argument("--output", help="Output path (defaults to --report)")

    # aggregate
    p_agg = sub.add_parser("aggregate", help="Aggregate reports")
    p_agg.add_argument("--report", help="Input report path")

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
