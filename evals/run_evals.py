#!/usr/bin/env python3
"""Phase 3 B6 检索评估 CLI runner。

不依赖 pandas、numpy 或外部模型。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Allow running from repo root without installing evals package
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from reqpilot.evaluation.dataset import (  # noqa: E402
    RetrievalPredictionRecord,
    load_dataset,
)
from reqpilot.evaluation.metrics import (  # noqa: E402
    macro_average,
    precision_at_k,
    recall_at_k,
)


def _load_predictions(path: Path) -> list[RetrievalPredictionRecord]:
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
    return records


def _validate_prediction_coverage(
    cases: list[str], predictions: list[RetrievalPredictionRecord]
) -> None:
    pred_ids = {p.case_id for p in predictions}
    case_ids = set(cases)
    missing = case_ids - pred_ids
    extra = pred_ids - case_ids
    if missing:
        raise ValueError(f"predictions 缺失 case: {sorted(missing)}")
    if extra:
        raise ValueError(f"predictions 多余 case: {sorted(extra)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="ReqPilot 检索评估")
    parser.add_argument("--corpus", required=True, help="corpus JSONL 路径")
    parser.add_argument("--cases", required=True, help="evaluation cases JSONL 路径")
    parser.add_argument("--predictions", required=True, help="predictions JSONL 路径")
    parser.add_argument("--k", type=int, action="append", help="K 值（可重复）")
    parser.add_argument("--output", help="可选 JSON 输出路径")
    args = parser.parse_args()

    ks = args.k if args.k else [5, 10]
    for k in ks:
        if k <= 0:
            print(f"k 必须 > 0，实际 {k}", file=sys.stderr)
            sys.exit(1)

    dataset = load_dataset(args.corpus, args.cases)
    predictions = _load_predictions(Path(args.predictions))
    _validate_prediction_coverage([c.case_id for c in dataset.cases], predictions)

    pred_by_case = {p.case_id: list(p.predicted_chunk_ids) for p in predictions}

    report: dict[str, object] = {
        "dataset": "phase3_retrieval",
        "corpus_count": len(dataset.corpus),
        "case_count": len(dataset.cases),
        "project_count": len({r.project_id for r in dataset.corpus}),
        "k_values": ks,
        "per_k": {},
    }

    for k in ks:
        precisions: list[float] = []
        recalls: list[float] = []
        for case in dataset.cases:
            relevant = set(case.relevant_chunk_ids)
            pred = pred_by_case[case.case_id]
            precisions.append(precision_at_k(pred, relevant, k))
            recalls.append(recall_at_k(pred, relevant, k))
        report["per_k"][str(k)] = {
            "macro_precision": round(macro_average(precisions), 6),
            "macro_recall": round(macro_average(recalls), 6),
        }

    output = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True)
    print(output)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(output)
            f.write("\n")


if __name__ == "__main__":
    main()
