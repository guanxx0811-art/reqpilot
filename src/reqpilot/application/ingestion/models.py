"""ParsedDocument / ParsedBlock / Chunk 不可变模型。

这些是应用层 DTO，不依赖文件系统、Parser 库、SQLAlchemy、Qdrant。
不保存 Parser 库对象、文件句柄或绝对路径。
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType
from uuid import UUID, uuid5

#: Chunk ID 固定 UUIDv5 namespace。
CHUNK_NAMESPACE = UUID("3e97d0f8-74b7-4a4b-9d5a-6c0c0a8d3e12")


def make_chunk_id(document_version_id: UUID, chunk_index: int) -> UUID:
    """按固定 namespace + document_version_id + chunk_index 确定性生成 Chunk ID。"""
    return uuid5(CHUNK_NAMESPACE, f"{document_version_id}:{chunk_index}")


#: 可被 json.dumps 直接序列化的 JSON 值类型（递归别名）。
type JSONValue = None | bool | int | float | str | list[JSONValue] | dict[str, JSONValue]


def _freeze_json(value: object) -> object:
    """递归校验并冻结为 JSON 兼容的不可变结构。

    允许 None/bool/int/有限 float/str/由这些组成的 list-tuple/Mapping。
    拒绝非 str key、bytes、set、datetime、自定义对象、NaN/Infinity。
    """
    if value is None or isinstance(value, bool | int | str):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("metadata 不允许 NaN/Infinity")
        return value
    if isinstance(value, bytes | bytearray):
        raise ValueError("metadata 不允许 bytes")
    if isinstance(value, Mapping):
        frozen: dict[str, object] = {}
        for k, v in value.items():
            if not isinstance(k, str):
                raise ValueError("metadata key 必须为 str")
            frozen[k] = _freeze_json(v)
        return MappingProxyType(frozen)
    if isinstance(value, Sequence):
        return tuple(_freeze_json(v) for v in value)
    raise ValueError(f"metadata 不允许类型: {type(value).__name__}")


def to_json_compatible(value: object) -> JSONValue:
    """把冻结的 metadata 结构转为可直接 json.dumps 的可变 JSON 值。

    Mapping / MappingProxyType 递归转为新 dict，tuple 递归转为新 list，
    None/bool/int/有限 float/str 原样返回；其他类型抛 ValueError。
    每次调用返回独立容器，修改返回值不影响模型内部冻结结构，也不修改传入对象。
    """
    if value is None or isinstance(value, bool | int | str):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("metadata 不允许 NaN/Infinity")
        return value
    if isinstance(value, bytes | bytearray):
        raise ValueError("metadata 不允许 bytes")
    if isinstance(value, Mapping):
        result: dict[str, JSONValue] = {}
        for k, v in value.items():
            if not isinstance(k, str):
                raise ValueError("metadata key 必须为 str")
            result[k] = to_json_compatible(v)
        return result
    if isinstance(value, Sequence):
        return [to_json_compatible(v) for v in value]
    raise ValueError(f"metadata 不允许类型: {type(value).__name__}")


def _validate_heading_path(heading_path: object) -> tuple[str, ...]:
    if not isinstance(heading_path, Sequence) or isinstance(heading_path, str):
        raise ValueError("heading_path 必须为序列")
    result: list[str] = []
    for item in heading_path:
        if not isinstance(item, str) or not item.strip():
            raise ValueError("heading_path 每项必须为非空白字符串")
        result.append(item)
    return tuple(result)


@dataclass(frozen=True, slots=True)
class ParsedBlock:
    """解析后的最小结构化文本块，携带来源定位信息。"""

    text: str
    source_type: str
    page_number: int | None = None
    slide_number: int | None = None
    sheet_name: str | None = None
    cell_range: str | None = None
    heading_path: tuple[str, ...] = ()
    source_metadata: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.text or not self.text.strip():
            raise ValueError("ParsedBlock.text 不能为空白")
        if not self.source_type or not self.source_type.strip():
            raise ValueError("source_type 不能为空白")
        if self.page_number is not None and self.page_number <= 0:
            raise ValueError("page_number 必须 > 0")
        if self.slide_number is not None and self.slide_number <= 0:
            raise ValueError("slide_number 必须 > 0")
        object.__setattr__(self, "heading_path", _validate_heading_path(self.heading_path))
        object.__setattr__(self, "source_metadata", _freeze_json(self.source_metadata))


@dataclass(frozen=True, slots=True)
class ParsedDocument:
    """一份文档的解析结果：blocks 与 needs_ocr 标记。

    needs_ocr=True 时 blocks 可为空；needs_ocr=False 且 blocks 为空是非法的
    （Parser 应在解析阶段抛 parse_empty，不构造空 ParsedDocument）。
    """

    blocks: tuple[ParsedBlock, ...]
    needs_ocr: bool = False
    document_metadata: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.needs_ocr and not self.blocks:
            raise ValueError("非 needs_ocr 的 ParsedDocument 不能没有 blocks")
        object.__setattr__(self, "document_metadata", _freeze_json(self.document_metadata))


@dataclass(frozen=True, slots=True)
class Chunk:
    """切分后的 Chunk，定位信息继承自来源 ParsedBlock。"""

    id: UUID
    project_id: UUID
    document_id: UUID
    document_version_id: UUID
    chunk_index: int
    text: str
    source_type: str
    char_count: int
    page_number: int | None = None
    slide_number: int | None = None
    sheet_name: str | None = None
    cell_range: str | None = None
    heading_path: tuple[str, ...] = ()
    source_metadata: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.text or not self.text.strip():
            raise ValueError("Chunk.text 不能为空白")
        if not self.source_type or not self.source_type.strip():
            raise ValueError("source_type 不能为空白")
        if self.char_count != len(self.text):
            raise ValueError("char_count 必须等于 len(text)")
        if self.chunk_index < 0:
            raise ValueError("chunk_index 必须 >= 0")
        if self.page_number is not None and self.page_number <= 0:
            raise ValueError("page_number 必须 > 0")
        if self.slide_number is not None and self.slide_number <= 0:
            raise ValueError("slide_number 必须 > 0")
        if self.id != make_chunk_id(self.document_version_id, self.chunk_index):
            raise ValueError("Chunk.id 与 document_version_id/chunk_index 不匹配")
        object.__setattr__(self, "heading_path", _validate_heading_path(self.heading_path))
        object.__setattr__(self, "source_metadata", _freeze_json(self.source_metadata))
