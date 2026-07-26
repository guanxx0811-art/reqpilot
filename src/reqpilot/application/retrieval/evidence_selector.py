"""EvidenceSelector：确定性 Evidence 选择器。

纯 application 层，无状态，不访问 PostgreSQL、Qdrant 或外部服务。
输入：RRF 融合后的 Sequence[ScoredChunk]。
输出：list[EvidenceCandidate]，每个携带稳定 reference。
"""

from __future__ import annotations

import math
import unicodedata
from collections.abc import Sequence
from uuid import UUID

from reqpilot.domain.errors import ValidationError
from reqpilot.domain.retrieval import EvidenceCandidate, ScoredChunk

DEFAULT_EVIDENCE_MAX_ITEMS = 10
DEFAULT_EVIDENCE_MAX_CHARS = 4000


def _validate_positive_int(value: object, name: str) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{name} 不允许 bool")
    if not isinstance(value, int):
        raise ValueError(f"{name} 必须为 int")
    if value <= 0:
        raise ValueError(f"{name} 必须 > 0")
    return value


def _validate_min_score(value: object) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError("min_score 不允许 bool")
    if not isinstance(value, int | float):
        raise ValueError("min_score 必须为数值或 None")
    f = float(value)
    if not math.isfinite(f):
        raise ValueError("min_score 必须为有限数值")
    if f < 0.0:
        raise ValueError("min_score 必须 >= 0")
    return f


# ------------------------------------------------------------------ #
# 文本标准化（仅用于去重键，不修改 Evidence 文本）
# ------------------------------------------------------------------ #


def _normalize_text(text: str) -> str:
    """NFKC + casefold + collapse whitespace + strip。"""
    nfkc = unicodedata.normalize("NFKC", text)
    folded = nfkc.casefold()
    collapsed = " ".join(folded.split())
    return collapsed.strip()


# ------------------------------------------------------------------ #
# 去重键
# ------------------------------------------------------------------ #


def _dedup_key(chunk: ScoredChunk) -> tuple[object, ...]:
    """生成保守来源位置去重键。

    仅同一 document_version 内可能去重；跨 document_version 永不因文本相同而去重。
    """
    return (
        chunk.document_version_id,
        _normalize_text(chunk.text),
        chunk.source_type,
        chunk.page_number,
        chunk.slide_number,
        chunk.sheet_name,
        chunk.cell_range,
        chunk.heading_path,
    )


def _check_dedup_conflict(a: ScoredChunk, b: ScoredChunk) -> None:
    """对去重键相同的两个候选检查实质 metadata 是否冲突。"""
    fields: list[tuple[str, object, object]] = [
        ("project_id", a.project_id, b.project_id),
        ("document_id", a.document_id, b.document_id),
        ("document_version_id", a.document_version_id, b.document_version_id),
        ("text_normalized", _normalize_text(a.text), _normalize_text(b.text)),
        ("source_type", a.source_type, b.source_type),
        ("page_number", a.page_number, b.page_number),
        ("slide_number", a.slide_number, b.slide_number),
        ("sheet_name", a.sheet_name, b.sheet_name),
        ("cell_range", a.cell_range, b.cell_range),
        ("heading_path", a.heading_path, b.heading_path),
    ]
    for name, va, vb in fields:
        if va != vb:
            raise ValidationError(f"去重键相同但 {name} 冲突: {va!r} vs {vb!r}")


# ------------------------------------------------------------------ #
# Reference 生成
# ------------------------------------------------------------------ #


def build_evidence_reference(chunk: ScoredChunk) -> str:
    """从 ScoredChunk 已有字段生成稳定、可引用的 reference 字符串。

    确定性，不访问数据库、文件系统或外部服务。
    """
    display = _display_name(chunk)
    parts: list[str] = [f"{display} · version:{chunk.document_version_id}"]
    parts.extend(_position_parts(chunk))
    return " · ".join(parts)


def _display_name(chunk: ScoredChunk) -> str:
    """从 source_metadata 提取显示名称，或回退到 UUID。"""
    meta = chunk.source_metadata
    filename = None
    try:
        filename = meta.get("filename")
    except (AttributeError, TypeError):
        pass
    if isinstance(filename, str) and filename.strip():
        return filename.strip()
    return f"document:{chunk.document_id}"


def _position_parts(chunk: ScoredChunk) -> list[str]:
    """按优先级提取位置信息片段。"""
    parts: list[str] = []
    if chunk.page_number is not None:
        parts.append(f"page:{chunk.page_number}")
    if chunk.slide_number is not None:
        parts.append(f"slide:{chunk.slide_number}")
    if chunk.sheet_name is not None and chunk.sheet_name.strip():
        parts.append(f"sheet:{chunk.sheet_name.strip()}")
    if chunk.cell_range is not None and chunk.cell_range.strip():
        parts.append(f"cell:{chunk.cell_range.strip()}")
    if chunk.heading_path:
        parts.append(f"heading:{' > '.join(chunk.heading_path)}")
    if not parts:
        parts.append(f"chunk:{chunk.chunk_index}")
    return parts


# ------------------------------------------------------------------ #
# 输入校验
# ------------------------------------------------------------------ #


def _validate_candidates(candidates: Sequence[ScoredChunk]) -> None:
    """对输入列表逐项校验，检查重复 chunk_id、非法字段。"""
    if not isinstance(candidates, Sequence) or isinstance(candidates, str):
        raise ValidationError("candidates 必须为序列")
    seen: set[UUID] = set()
    for item in candidates:
        if not isinstance(item, ScoredChunk):
            raise ValidationError("候选元素必须为 ScoredChunk")
        if item.chunk_id in seen:
            raise ValidationError(f"输入中 chunk_id 重复: {item.chunk_id}")
        seen.add(item.chunk_id)
        if isinstance(item.score, bool) or not isinstance(item.score, int | float):
            raise ValidationError(f"score 类型非法: {item.chunk_id}")
        if not math.isfinite(float(item.score)):
            raise ValidationError(f"score 非有限数值: {item.chunk_id}")
        if isinstance(item.char_count, bool) or not isinstance(item.char_count, int):
            raise ValidationError(f"char_count 非法: {item.chunk_id}")
        if item.char_count <= 0:
            raise ValidationError(f"char_count 必须 > 0: {item.chunk_id}")
        if item.char_count != len(item.text):
            raise ValidationError(f"char_count 与 text 长度不一致: {item.chunk_id}")
        if not item.text.strip():
            raise ValidationError(f"text 不能为空白: {item.chunk_id}")


# ------------------------------------------------------------------ #
# EvidenceSelector
# ------------------------------------------------------------------ #


class EvidenceSelector:
    """确定性 Evidence Selector。

    消费 RRF 融合后的 ScoredChunk 列表，产出有序、去重、受预算约束的
    EvidenceCandidate 列表。

    流水线：validate → stable sort → threshold → dedup → greedy selection。
    """

    def __init__(
        self,
        *,
        max_items: int = DEFAULT_EVIDENCE_MAX_ITEMS,
        max_chars: int = DEFAULT_EVIDENCE_MAX_CHARS,
        min_score: float | None = None,
    ) -> None:
        self._max_items = _validate_positive_int(max_items, "max_items")
        self._max_chars = _validate_positive_int(max_chars, "max_chars")
        self._min_score = _validate_min_score(min_score)

    @property
    def max_items(self) -> int:
        return self._max_items

    @property
    def max_chars(self) -> int:
        return self._max_chars

    @property
    def min_score(self) -> float | None:
        return self._min_score

    def select(
        self,
        candidates: Sequence[ScoredChunk],
    ) -> list[EvidenceCandidate]:
        """从候选中选择不超过 max_items 条、累计 char_count ≤ max_chars 的证据。"""
        _validate_candidates(candidates)
        if not candidates:
            return []

        # 1. stable sort: score desc → chunk_id str asc
        sorted_candidates = sorted(
            candidates,
            key=lambda sc: (-sc.score, str(sc.chunk_id)),
        )

        # 2. threshold
        if self._min_score is not None:
            filtered = [sc for sc in sorted_candidates if sc.score >= self._min_score]
        else:
            filtered = list(sorted_candidates)

        if not filtered:
            return []

        # 3. dedup
        deduped = self._dedup(filtered)
        if not deduped:
            return []

        # 4. greedy selection with max_items + max_chars
        selected_chunks = self._greedy_select(deduped)

        # 5. build EvidenceCandidate
        result: list[EvidenceCandidate] = []
        for sc in selected_chunks:
            reference = build_evidence_reference(sc)
            result.append(EvidenceCandidate(chunk=sc, reference=reference))
        return result

    # ------------------------------------------------------------------ #
    # 内部方法
    # ------------------------------------------------------------------ #

    @staticmethod
    def _dedup(
        candidates: list[ScoredChunk],
    ) -> list[ScoredChunk]:
        """按 (document_version_id + normalized_text + source_position) 去重。

        保留最高分；同分时保留 chunk_id 字符串较小者。
        去重键相同但实质 metadata 冲突时抛 ValidationError。
        """
        kept: dict[tuple[object, ...], ScoredChunk] = {}
        for sc in candidates:
            key = _dedup_key(sc)
            existing = kept.get(key)
            if existing is None:
                kept[key] = sc
            else:
                _check_dedup_conflict(existing, sc)
                # 保留最高分；同分时保留 chunk_id 较小者
                if sc.score > existing.score:
                    kept[key] = sc
                elif sc.score == existing.score and str(sc.chunk_id) < str(existing.chunk_id):
                    kept[key] = sc

        # 按原稳定排序输出
        deduped: list[ScoredChunk] = []
        for sc in candidates:
            key = _dedup_key(sc)
            if kept.get(key) is sc:
                deduped.append(sc)
        return deduped

    def _greedy_select(
        self,
        candidates: list[ScoredChunk],
    ) -> list[ScoredChunk]:
        """Greedy 选择：按序扫描，累计 char_count 不超过 max_chars 且不超过 max_items。"""
        selected: list[ScoredChunk] = []
        used_chars = 0
        for sc in candidates:
            if len(selected) >= self._max_items:
                break
            new_total = used_chars + sc.char_count
            if new_total <= self._max_chars:
                selected.append(sc)
                used_chars = new_total
        return selected
