"""Phase 3 B6 检索评估指标——Precision@K 与 Recall@K。

纯函数，不依赖外部服务。
"""

from __future__ import annotations

import math
from uuid import UUID


def _validate_k(k: object) -> int:
    """k 必须为严格正整数，拒绝 bool。"""
    if isinstance(k, bool):
        raise ValueError("k 不允许 bool")
    if not isinstance(k, int):
        raise ValueError("k 必须为 int")
    if k <= 0:
        raise ValueError("k 必须 > 0")
    return k


def _validate_prediction(predicted: list[UUID]) -> None:
    if len(set(predicted)) != len(predicted):
        raise ValueError("prediction 不允许重复")


def _validate_relevant(relevant: set[UUID]) -> None:
    if not relevant:
        raise ValueError("relevant set 不能为空")


def _validate_score(value: float) -> None:
    if isinstance(value, bool):
        raise ValueError("score 不允许 bool")
    if not isinstance(value, (int, float)):
        raise ValueError(f"score 必须为数值，实际 {type(value).__name__}")
    if not math.isfinite(value):
        raise ValueError(f"score 必须为有限数值，实际 {value}")
    if value < 0.0 or value > 1.0:
        raise ValueError(f"score 必须在 0..1，实际 {value}")


def precision_at_k(
    predicted: list[UUID],
    relevant: set[UUID],
    k: int,
) -> float:
    """top-K predicted 中 relevant 的比例。

    k 必须 > 0；relevant 必须非空；prediction 不允许重复。
    """
    k = _validate_k(k)
    _validate_relevant(relevant)
    _validate_prediction(predicted)
    top_k = predicted[:k]
    if not top_k:
        return 0.0
    hits = sum(1 for cid in top_k if cid in relevant)
    return hits / len(top_k)


def recall_at_k(
    predicted: list[UUID],
    relevant: set[UUID],
    k: int,
) -> float:
    """relevant 中被 top-K predicted 覆盖的比例。

    k 必须 > 0；relevant 必须非空；prediction 不允许重复。
    """
    k = _validate_k(k)
    _validate_relevant(relevant)
    _validate_prediction(predicted)
    top_k = predicted[:k]
    if not top_k:
        return 0.0
    hits = sum(1 for cid in top_k if cid in relevant)
    return hits / len(relevant)


def macro_average(values: list[float]) -> float:
    """等权重算术平均。输入非空；所有值必须为 0..1 有限数值。"""
    if not values:
        raise ValueError("macro_average 输入不能为空")
    for v in values:
        _validate_score(v)
    return sum(values) / len(values)
