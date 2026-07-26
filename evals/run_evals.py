#!/usr/bin/env python3
"""Phase 3 B6 检索评估 CLI runner。

不依赖 pandas、numpy 或外部模型。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from datetime import UTC

from reqpilot.evaluation.dataset import (  # noqa: E402
    RetrievalPredictionRecord,
    load_dataset,
)
from reqpilot.evaluation.metrics import (  # noqa: E402
    macro_average,
    precision_at_k,
    recall_at_k,
)


def load_predictions(path: Path) -> list[RetrievalPredictionRecord]:
    """加载 predictions JSONL 文件，严格校验。"""
    if not path.exists():
        raise FileNotFoundError(f"predictions 文件不存在: {path}")
    records: list[RetrievalPredictionRecord] = []
    seen: set[str] = set()
    with open(path, encoding="utf-8") as f:
        for lineno, line in enumerate(f, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                obj = json.loads(stripped)
            except json.JSONDecodeError as e:
                raise ValueError(f"predictions 第 {lineno} 行 JSON 解析失败: {e}") from e
            if not isinstance(obj, dict):
                raise ValueError(f"predictions 第 {lineno} 行不是 JSON 对象")
            rec = RetrievalPredictionRecord.model_validate(obj)
            if rec.case_id in seen:
                raise ValueError(f"predictions case_id 重复: {rec.case_id}")
            seen.add(rec.case_id)
            if len(set(rec.predicted_chunk_ids)) != len(rec.predicted_chunk_ids):
                raise ValueError(f"predictions case {rec.case_id}: predicted_chunk_ids 不允许重复")
            records.append(rec)
    if not records:
        raise ValueError("predictions 文件不能为空")
    return records


def validate_prediction_coverage(
    cases: list[str], predictions: list[RetrievalPredictionRecord]
) -> None:
    """验证 predictions 完整覆盖所有 cases，不多不少。"""
    pred_ids = {p.case_id for p in predictions}
    case_ids = set(cases)
    missing = case_ids - pred_ids
    extra = pred_ids - case_ids
    if missing:
        raise ValueError(f"predictions 缺失 case: {sorted(missing)}")
    if extra:
        raise ValueError(f"predictions 多余 case: {sorted(extra)}")


def _parse_ks(raw_ks: list[int] | None) -> list[int]:
    """解析 K 值列表，去重并稳定排序，拒绝非法值。"""
    if not raw_ks:
        return [5, 10]
    seen: set[int] = set()
    ks: list[int] = []
    for k in raw_ks:
        if isinstance(k, bool):
            raise ValueError(f"k 不允许 bool，实际 {k}")
        if not isinstance(k, int):
            raise ValueError(f"k 必须为 int，实际 {type(k).__name__}")
        if k <= 0:
            raise ValueError(f"k 必须 > 0，实际 {k}")
        if k not in seen:
            seen.add(k)
            ks.append(k)
    if not ks:
        return [5, 10]
    ks.sort()
    return ks


def build_evaluation_report(
    dataset_path_pair: tuple[str, str],
    predictions_path: str,
    ks: list[int] | None,
) -> dict[str, object]:
    """加载数据、计算指标、构建报告 dict。纯函数，不写文件。"""
    corpus_path, cases_path = dataset_path_pair
    dataset = load_dataset(corpus_path, cases_path)
    predictions = load_predictions(Path(predictions_path))
    validate_prediction_coverage([c.case_id for c in dataset.cases], predictions)

    k_values = _parse_ks(ks)
    pred_by_case = {p.case_id: list(p.predicted_chunk_ids) for p in predictions}

    per_k: dict[str, dict[str, float]] = {}
    for k in k_values:
        precisions: list[float] = []
        recalls: list[float] = []
        for case in dataset.cases:
            relevant = set(case.relevant_chunk_ids)
            pred = pred_by_case[case.case_id]
            precisions.append(precision_at_k(pred, relevant, k))
            recalls.append(recall_at_k(pred, relevant, k))
        per_k[str(k)] = {
            "macro_precision": round(macro_average(precisions), 6),
            "macro_recall": round(macro_average(recalls), 6),
        }

    report: dict[str, object] = {
        "dataset_name": "phase3_retrieval",
        "dataset_version": "1.0.0",
        "generated_at": "",
        "corpus_count": len(dataset.corpus),
        "case_count": len(dataset.cases),
        "project_count": len({r.project_id for r in dataset.corpus}),
        "k_values": k_values,
        **{f"macro_precision_at_{k}": per_k[str(k)]["macro_precision"] for k in k_values},
        **{f"macro_recall_at_{k}": per_k[str(k)]["macro_recall"] for k in k_values},
        "per_k": per_k,
        "pipeline_mode": (
            "deterministic fake embedding + deterministic query rewrite fake + "
            "deterministic order-preserving rerank fake + real Qdrant + "
            "production Retrieval API"
        ),
        "real_model_used": False,
        "thresholds_enforced": False,
    }
    return report


def run_evaluation(
    corpus: str,
    cases: str,
    predictions: str,
    output: str | None = None,
    ks: list[int] | None = None,
) -> dict[str, object]:
    """加载数据、计算指标、构建并写入/输出报告。"""
    from datetime import datetime

    report = build_evaluation_report((corpus, cases), predictions, ks)
    report["generated_at"] = datetime.now(UTC).isoformat()

    output_json = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True)
    print(output_json)

    if output:
        with open(output, "w", encoding="utf-8") as f:
            f.write(output_json)
            f.write("\n")

    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="ReqPilot 检索评估")
    parser.add_argument("--corpus", required=True, help="corpus JSONL 路径")
    parser.add_argument("--cases", required=True, help="evaluation cases JSONL 路径")
    parser.add_argument("--predictions", required=True, help="predictions JSONL 路径")
    parser.add_argument("--k", type=int, action="append", help="K 值（可重复）")
    parser.add_argument("--output", help="可选 JSON 输出路径")
    args = parser.parse_args()

    try:
        run_evaluation(
            corpus=args.corpus,
            cases=args.cases,
            predictions=args.predictions,
            output=args.output,
            ks=args.k,
        )
    except (ValueError, FileNotFoundError) as e:
        print(f"错误: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"未预期错误: {e}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
