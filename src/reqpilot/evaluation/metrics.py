"""Phase 3 B6 检索评估指标——Precision@K 与 Recall@K。

纯函数，不依赖外部服务。
"""

from __future__ import annotations

from uuid import UUID


def precision_at_k(
    predicted: list[UUID],
    relevant: set[UUID],
    k: int,
) -> float:
    """top-K predicted 中 relevant 的比例。

    k 必须 > 0；relevant 必须非空；prediction 不允许重复。
    """
    if k <= 0:
        raise ValueError("k 必须 > 0")
    if not relevant:
        raise ValueError("relevant set 不能为空")
    if len(set(predicted)) != len(predicted):
        raise ValueError("prediction 不允许重复")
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
    if k <= 0:
        raise ValueError("k 必须 > 0")
    if not relevant:
        raise ValueError("relevant set 不能为空")
    if len(set(predicted)) != len(predicted):
        raise ValueError("prediction 不允许重复")
    top_k = predicted[:k]
    if not top_k:
        return 0.0
    hits = sum(1 for cid in top_k if cid in relevant)
    return hits / len(relevant)


def macro_average(values: list[float]) -> float:
    """等权重算术平均。空列表返回 0.0。"""
    if not values:
        return 0.0
    return sum(values) / len(values)
