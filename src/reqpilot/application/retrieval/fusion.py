"""应用层确定性 RRF（Reciprocal Rank Fusion）。

纯函数，不依赖 Qdrant、数据库或外部服务。
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from uuid import UUID

from reqpilot.domain.errors import ValidationError
from reqpilot.domain.retrieval import ScoredChunk

#: RRF 默认 k 值。
DEFAULT_RRF_K = 60


def _validate_finite_float(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError(f"{name} 必须为数值")
    f = float(value)
    if not math.isfinite(f):
        raise ValueError(f"{name} 必须为有限数值")
    return f


def _validate_positive_int(value: object, name: str) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{name} 不允许 bool")
    if not isinstance(value, int):
        raise ValueError(f"{name} 必须为 int")
    if value < 1:
        raise ValueError(f"{name} 必须 >= 1")
    return value


def reciprocal_rank_fusion(
    dense: Sequence[ScoredChunk],
    sparse: Sequence[ScoredChunk],
    rrf_k: int = DEFAULT_RRF_K,
    limit: int = 10,
) -> list[ScoredChunk]:
    """对 dense 与 sparse 两路结果做确定性 RRF 融合。

    公式：每路 rank（从 1 开始）贡献 1/(k+rank)。
    同一 chunk_id 在两路中累加贡献，去重；返回新的 ScoredChunk 列表。
    """
    rrf_k_val = _validate_positive_int(rrf_k, "rrf_k")
    limit_val = _validate_positive_int(limit, "limit")

    # --- 输入校验 ---
    _validate_chunk_sequence(dense, "dense")
    _validate_chunk_sequence(sparse, "sparse")

    # --- 收集 ---
    fused: dict[UUID, tuple[float, ScoredChunk, int]] = {}
    # value: (fused_score, representative_chunk, best_single_rank)

    for rank1, sc in enumerate(dense, start=1):
        contribution = 1.0 / (rrf_k_val + rank1)
        existing = fused.get(sc.chunk_id)
        if existing is None:
            fused[sc.chunk_id] = (contribution, sc, rank1)
        else:
            new_score = existing[0] + contribution
            best_rank = min(existing[2], rank1)
            fused[sc.chunk_id] = (new_score, existing[1], best_rank)

    for rank1, sc in enumerate(sparse, start=1):
        contribution = 1.0 / (rrf_k_val + rank1)
        existing = fused.get(sc.chunk_id)
        if existing is None:
            fused[sc.chunk_id] = (contribution, sc, rank1)
        else:
            _check_consistency(existing[1], sc)
            new_score = existing[0] + contribution
            best_rank = min(existing[2], rank1)
            fused[sc.chunk_id] = (new_score, existing[1], best_rank)

    # --- 排序 ---
    entries = list(fused.values())
    entries.sort(
        key=lambda x: (-x[0], x[2], str(x[1].chunk_id)),
    )

    # --- 返回带 fused score 的 ScoredChunk ---
    result: list[ScoredChunk] = []
    for fused_score, sc, _ in entries[:limit_val]:
        result.append(
            ScoredChunk(
                project_id=sc.project_id,
                document_id=sc.document_id,
                document_version_id=sc.document_version_id,
                chunk_id=sc.chunk_id,
                chunk_index=sc.chunk_index,
                text=sc.text,
                source_type=sc.source_type,
                char_count=sc.char_count,
                score=fused_score,
                page_number=sc.page_number,
                slide_number=sc.slide_number,
                sheet_name=sc.sheet_name,
                cell_range=sc.cell_range,
                heading_path=sc.heading_path,
                source_metadata=dict(sc.source_metadata),
            )
        )
    return result


def _validate_chunk_sequence(
    chunks: Sequence[ScoredChunk],
    label: str,
) -> None:
    seen: set[UUID] = set()
    for sc in chunks:
        if sc.chunk_id in seen:
            raise ValidationError(f"{label} 中 chunk_id 重复: {sc.chunk_id}")
        seen.add(sc.chunk_id)
        _validate_finite_float(sc.score, f"{label}[{sc.chunk_id}].score")


def _check_consistency(
    a: ScoredChunk,
    b: ScoredChunk,
) -> None:
    """验证两路中同一 chunk_id 的 metadata 一致。"""
    fields: list[tuple[str, object, object]] = [
        ("project_id", a.project_id, b.project_id),
        ("document_id", a.document_id, b.document_id),
        ("document_version_id", a.document_version_id, b.document_version_id),
        ("chunk_index", a.chunk_index, b.chunk_index),
        ("text", a.text, b.text),
        ("source_type", a.source_type, b.source_type),
        ("char_count", a.char_count, b.char_count),
        ("page_number", a.page_number, b.page_number),
        ("slide_number", a.slide_number, b.slide_number),
        ("sheet_name", a.sheet_name, b.sheet_name),
        ("cell_range", a.cell_range, b.cell_range),
        ("heading_path", a.heading_path, b.heading_path),
        ("source_metadata", a.source_metadata, b.source_metadata),
    ]
    for name, va, vb in fields:
        if va != vb:
            raise ValidationError(f"RRF chunk {a.chunk_id} 的 {name} 不一致: {va!r} vs {vb!r}")
