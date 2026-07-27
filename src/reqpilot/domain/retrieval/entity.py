"""检索领域值对象。

不可变 value object，不依赖 Qdrant、FastAPI、SQLAlchemy、模型供应商 SDK，
也不依赖 application 层 DTO（Chunk 等位于 application 层，domain 不得反向引用）。
ScoredChunk 因此与 Chunk 字段重叠，这是分层边界下的必要重复，而非抽象。
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType
from uuid import UUID

#: 默认检索条数。
DEFAULT_LIMIT = 10


def _coerce_int(value: object) -> int:
    """校验并返回 int，拒绝 bool。"""
    if isinstance(value, bool):
        raise ValueError("不允许 bool")
    if not isinstance(value, int):
        raise ValueError("必须为 int")
    return value


def _coerce_finite_float(value: object) -> float:
    """校验并返回有限 float，拒绝 bool 与 NaN/Infinity。"""
    if isinstance(value, bool):
        raise ValueError("不允许 bool")
    if not isinstance(value, int | float):
        raise ValueError("必须为数值")
    f = float(value)
    if not math.isfinite(f):
        raise ValueError("必须为有限数值")
    return f


def _validate_heading_path(heading_path: object) -> tuple[str, ...]:
    """校验 heading_path 为非空白字符串序列，返回不可变 tuple。"""
    if not isinstance(heading_path, Sequence) or isinstance(heading_path, str):
        raise ValueError("heading_path 必须为序列")
    result: list[str] = []
    for item in heading_path:
        if not isinstance(item, str) or not item.strip():
            raise ValueError("heading_path 每项必须为非空白字符串")
        result.append(item)
    return tuple(result)


@dataclass(frozen=True, slots=True)
class RetrievalQuery:
    """项目隔离边界内的检索查询。

    text 去除首尾空白后存储；limit 为正整数。
    document_version_ids 为空元组表示不限文档版本（project-wide 检索）。
    非法值直接抛错，不静默修正。
    """

    project_id: UUID
    text: str
    limit: int = DEFAULT_LIMIT
    document_version_ids: tuple[UUID, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.project_id, UUID):
            raise ValueError("project_id 必须为 UUID")
        if not isinstance(self.text, str):
            raise ValueError("text 必须为 str")
        stripped = self.text.strip()
        if not stripped:
            raise ValueError("text 不能为空白")
        limit = _coerce_int(self.limit)
        if limit < 1:
            raise ValueError("limit 必须 >= 1")

        doc_ids = self.document_version_ids
        if not isinstance(doc_ids, tuple):
            raise ValueError("document_version_ids 必须为 tuple")
        for did in doc_ids:
            if not isinstance(did, UUID):
                raise ValueError(
                    f"document_version_ids 每项必须为 UUID，实际: {type(did).__name__}"
                )
        if len(doc_ids) != len(set(doc_ids)):
            raise ValueError("document_version_ids 不允许重复")
        object.__setattr__(self, "text", stripped)
        object.__setattr__(self, "limit", limit)
        object.__setattr__(self, "document_version_ids", doc_ids)


@dataclass(frozen=True, slots=True)
class SparseVector:
    """BM25 稀疏向量：indices 与 values 等长的不可变结构。

    indices 为非负且不可重复的整数；values 为有限数值。空向量（长度 0）合法，
    表示零向量，供无有效 token 的查询使用。
    """

    indices: tuple[int, ...]
    values: tuple[float, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.indices, Sequence) or isinstance(self.indices, str):
            raise ValueError("indices 必须为序列")
        if not isinstance(self.values, Sequence) or isinstance(self.values, str):
            raise ValueError("values 必须为序列")
        idx = tuple(_coerce_int(i) for i in self.indices)
        vals = tuple(_coerce_finite_float(v) for v in self.values)
        if len(idx) != len(vals):
            raise ValueError("indices 与 values 长度不一致")
        for i in idx:
            if i < 0:
                raise ValueError("indices 必须非负")
        if len(set(idx)) != len(idx):
            raise ValueError("indices 不可重复")
        object.__setattr__(self, "indices", idx)
        object.__setattr__(self, "values", vals)

    @property
    def is_empty(self) -> bool:
        """是否为零向量。"""
        return len(self.indices) == 0


@dataclass(frozen=True, slots=True)
class ScoredChunk:
    """带分数的 Chunk 命中结果，可唯一回溯 chunk/document/document_version。

    不绑定 Qdrant SDK 类型，也不预设 rerank-pro 响应结构；score 统一为有限
    float，由各检索路径（dense/sparse/rerank）按自身量纲填充。
    """

    project_id: UUID
    document_id: UUID
    document_version_id: UUID
    chunk_id: UUID
    chunk_index: int
    text: str
    source_type: str
    char_count: int
    score: float
    page_number: int | None = None
    slide_number: int | None = None
    sheet_name: str | None = None
    cell_range: str | None = None
    heading_path: tuple[str, ...] = ()
    source_metadata: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.project_id, UUID):
            raise ValueError("project_id 必须为 UUID")
        if not isinstance(self.document_id, UUID):
            raise ValueError("document_id 必须为 UUID")
        if not isinstance(self.document_version_id, UUID):
            raise ValueError("document_version_id 必须为 UUID")
        if not isinstance(self.chunk_id, UUID):
            raise ValueError("chunk_id 必须为 UUID")
        if not isinstance(self.text, str) or not self.text.strip():
            raise ValueError("text 不能为空白")
        if not isinstance(self.source_type, str) or not self.source_type.strip():
            raise ValueError("source_type 不能为空白")
        chunk_index = _coerce_int(self.chunk_index)
        if chunk_index < 0:
            raise ValueError("chunk_index 必须 >= 0")
        char_count = _coerce_int(self.char_count)
        if char_count != len(self.text):
            raise ValueError("char_count 必须等于 len(text)")
        score = _coerce_finite_float(self.score)
        if self.page_number is not None:
            page = _coerce_int(self.page_number)
            if page <= 0:
                raise ValueError("page_number 必须 > 0")
            object.__setattr__(self, "page_number", page)
        if self.slide_number is not None:
            slide = _coerce_int(self.slide_number)
            if slide <= 0:
                raise ValueError("slide_number 必须 > 0")
            object.__setattr__(self, "slide_number", slide)
        object.__setattr__(self, "chunk_index", chunk_index)
        object.__setattr__(self, "char_count", char_count)
        object.__setattr__(self, "score", score)
        object.__setattr__(self, "heading_path", _validate_heading_path(self.heading_path))
        object.__setattr__(self, "source_metadata", _freeze_metadata(self.source_metadata))


def _freeze_metadata(value: object) -> Mapping[str, object]:
    """冻结 metadata 为 MappingProxyType，校验 key 为 str、值 JSON 兼容。"""
    if value is None:
        return MappingProxyType({})
    if not isinstance(value, dict):
        raise ValueError("source_metadata 必须为 dict")
    frozen: dict[str, object] = {}
    for k, v in value.items():
        if not isinstance(k, str):
            raise ValueError("source_metadata key 必须为 str")
        frozen[k] = _freeze_json_value(v)
    return MappingProxyType(frozen)


def _freeze_json_value(value: object) -> object:
    """递归冻结 JSON 兼容值，拒绝 NaN/Infinity、bytes、非 str key。"""
    if value is None or isinstance(value, bool | int | str):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("source_metadata 不允许 NaN/Infinity")
        return value
    if isinstance(value, bytes | bytearray):
        raise ValueError("source_metadata 不允许 bytes")
    if isinstance(value, dict):
        out: dict[str, object] = {}
        for k, v in value.items():
            if not isinstance(k, str):
                raise ValueError("source_metadata key 必须为 str")
            out[k] = _freeze_json_value(v)
        return MappingProxyType(out)
    if isinstance(value, Sequence):
        return tuple(_freeze_json_value(v) for v in value)
    raise ValueError(f"source_metadata 不允许类型: {type(value).__name__}")


@dataclass(frozen=True, slots=True)
class EvidenceCandidate:
    """可引用证据候选，回溯一个 ScoredChunk 并携带可展示引用。

    B1 仅定义结构与校验；筛选、去重和 token 裁剪由后续批次实现。
    """

    chunk: ScoredChunk
    reference: str

    def __post_init__(self) -> None:
        if not isinstance(self.chunk, ScoredChunk):
            raise ValueError("chunk 必须为 ScoredChunk")
        if not isinstance(self.reference, str):
            raise ValueError("reference 必须为 str")
        stripped = self.reference.strip()
        if not stripped:
            raise ValueError("reference 不能为空白")
        object.__setattr__(self, "reference", stripped)
