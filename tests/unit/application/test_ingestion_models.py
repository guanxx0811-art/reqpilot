"""ParsedDocument / ParsedBlock / Chunk 模型单元测试。"""

from __future__ import annotations

import json
from types import MappingProxyType
from uuid import UUID, uuid4

import pytest

from reqpilot.application.ingestion.models import (
    CHUNK_NAMESPACE,
    Chunk,
    ParsedBlock,
    ParsedDocument,
    make_chunk_id,
    to_json_compatible,
)


def _ids() -> tuple[UUID, UUID, UUID]:
    return uuid4(), uuid4(), uuid4()


def _valid_chunk(vid: UUID, chunk_index: int = 0, **overrides: object) -> Chunk:
    defaults: dict[str, object] = {
        "id": make_chunk_id(vid, chunk_index),
        "project_id": uuid4(),
        "document_id": uuid4(),
        "document_version_id": vid,
        "chunk_index": chunk_index,
        "text": "hello",
        "source_type": "paragraph",
        "char_count": 5,
    }
    defaults.update(overrides)
    return Chunk(**defaults)  # type: ignore[arg-type]


def test_parsed_block_rejects_blank_text() -> None:
    with pytest.raises(ValueError):
        ParsedBlock(text="   ", source_type="paragraph")


def test_parsed_block_rejects_blank_source_type() -> None:
    with pytest.raises(ValueError):
        ParsedBlock(text="x", source_type="  ")


def test_parsed_block_rejects_blank_heading_path_item() -> None:
    with pytest.raises(ValueError):
        ParsedBlock(text="x", source_type="p", heading_path=("ok", "  "))


def test_parsed_block_rejects_non_positive_page() -> None:
    with pytest.raises(ValueError):
        ParsedBlock(text="x", source_type="page_text", page_number=0)


def test_parsed_block_immutable() -> None:
    block = ParsedBlock(text="x", source_type="paragraph")
    with pytest.raises(AttributeError):
        block.text = "y"  # type: ignore[misc]


def test_parsed_document_needs_ocr_allows_empty_blocks() -> None:
    doc = ParsedDocument(blocks=(), needs_ocr=True)
    assert doc.needs_ocr is True
    assert doc.blocks == ()


def test_parsed_document_rejects_empty_without_needs_ocr() -> None:
    with pytest.raises(ValueError):
        ParsedDocument(blocks=(), needs_ocr=False)


# ---- Metadata 深度冻结与 JSON 校验 ----


def test_source_metadata_frozen_against_original() -> None:
    original = {"k": "v", "nested": {"a": [1, 2]}}
    block = ParsedBlock(text="x", source_type="p", source_metadata=original)
    original["k"] = "changed"
    original["nested"]["a"].append(99)  # type: ignore[union-attr]
    assert block.source_metadata["k"] == "v"
    assert block.source_metadata["nested"]["a"] == (1, 2)  # type: ignore[index]


def test_metadata_is_mapping_proxy() -> None:
    block = ParsedBlock(text="x", source_type="p", source_metadata={"a": 1})
    assert isinstance(block.source_metadata, MappingProxyType)
    with pytest.raises(TypeError):
        block.source_metadata["a"] = 2  # type: ignore[index]


def test_nested_metadata_immutable() -> None:
    block = ParsedBlock(text="x", source_type="p", source_metadata={"a": {"b": [1, 2]}})
    nested = block.source_metadata["a"]
    assert isinstance(nested, MappingProxyType)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        nested["b"] = 1  # type: ignore[index]
    assert isinstance(block.source_metadata["a"]["b"], tuple)  # type: ignore[index]


def test_metadata_rejects_bytes() -> None:
    with pytest.raises(ValueError):
        ParsedBlock(text="x", source_type="p", source_metadata={"k": b"v"})


def test_metadata_rejects_set() -> None:
    with pytest.raises(ValueError):
        ParsedBlock(text="x", source_type="p", source_metadata={"k": {1, 2}})


def test_metadata_rejects_nan_and_inf() -> None:
    with pytest.raises(ValueError):
        ParsedBlock(text="x", source_type="p", source_metadata={"k": float("nan")})
    with pytest.raises(ValueError):
        ParsedBlock(text="x", source_type="p", source_metadata={"k": float("inf")})


def test_metadata_rejects_non_str_key() -> None:
    with pytest.raises(ValueError):
        ParsedBlock(text="x", source_type="p", source_metadata={1: "v"})  # type: ignore[dict-item]


def test_document_metadata_frozen() -> None:
    original = {"k": "v"}
    doc = ParsedDocument(
        blocks=(ParsedBlock(text="x", source_type="p"),),
        document_metadata=original,
    )
    original["k"] = "changed"
    assert doc.document_metadata["k"] == "v"


# ---- Chunk ----


def test_chunk_rejects_blank_text() -> None:
    vid = uuid4()
    with pytest.raises(ValueError):
        _valid_chunk(vid, text="  ", char_count=2)


def test_chunk_requires_char_count_equals_len() -> None:
    vid = uuid4()
    with pytest.raises(ValueError):
        _valid_chunk(vid, char_count=3)


def test_chunk_rejects_negative_index() -> None:
    vid = uuid4()
    with pytest.raises(ValueError):
        _valid_chunk(vid, chunk_index=-1, id=make_chunk_id(vid, -1))


def test_chunk_rejects_mismatched_id() -> None:
    vid = uuid4()
    with pytest.raises(ValueError):
        _valid_chunk(vid, id=uuid4())


def test_chunk_source_metadata_frozen() -> None:
    vid = uuid4()
    original = {"k": "v"}
    chunk = _valid_chunk(vid, source_metadata=original)
    original["k"] = "changed"
    assert chunk.source_metadata["k"] == "v"


def test_make_chunk_id_deterministic() -> None:
    vid = uuid4()
    id1 = make_chunk_id(vid, 0)
    id2 = make_chunk_id(vid, 0)
    assert id1 == id2
    assert id1.version == 5


def test_make_chunk_id_differs_by_index() -> None:
    vid = uuid4()
    assert make_chunk_id(vid, 0) != make_chunk_id(vid, 1)


def test_make_chunk_id_differs_by_version() -> None:
    assert make_chunk_id(uuid4(), 0) != make_chunk_id(uuid4(), 0)


def test_chunk_namespace_is_fixed() -> None:
    assert CHUNK_NAMESPACE == UUID("3e97d0f8-74b7-4a4b-9d5a-6c0c0a8d3e12")


def test_chunk_id_matches_make_chunk_id() -> None:
    vid = uuid4()
    chunk = _valid_chunk(vid, chunk_index=2)
    assert chunk.id == make_chunk_id(vid, 2)


# ---- to_json_compatible 序列化出口 ----


def test_block_source_metadata_to_json() -> None:
    block = ParsedBlock(text="x", source_type="p", source_metadata={"a": 1, "b": [1, 2]})
    out = to_json_compatible(block.source_metadata)
    assert json.dumps(out) == '{"a": 1, "b": [1, 2]}'


def test_document_metadata_to_json() -> None:
    doc = ParsedDocument(
        blocks=(ParsedBlock(text="x", source_type="p"),),
        document_metadata={"k": "v"},
    )
    out = to_json_compatible(doc.document_metadata)
    assert json.dumps(out) == '{"k": "v"}'


def test_chunk_source_metadata_to_json() -> None:
    vid = uuid4()
    chunk = _valid_chunk(vid, source_metadata={"n": 3})
    out = to_json_compatible(chunk.source_metadata)
    assert json.dumps(out) == '{"n": 3}'


def test_nested_mapping_proxy_and_tuple_to_dict_list() -> None:
    block = ParsedBlock(
        text="x", source_type="p", source_metadata={"a": {"b": [1, 2]}, "t": (1, 2, 3)}
    )
    out = to_json_compatible(block.source_metadata)
    assert out == {"a": {"b": [1, 2]}, "t": [1, 2, 3]}
    assert isinstance(out, dict)
    assert isinstance(out["a"], dict)  # type: ignore[index]
    assert isinstance(out["t"], list)  # type: ignore[index]
    # 原模型内部仍是 MappingProxyType / tuple，未被可变化。
    assert isinstance(block.source_metadata["a"], MappingProxyType)  # type: ignore[index]
    assert isinstance(block.source_metadata["t"], tuple)  # type: ignore[index]


def test_return_value_mutation_does_not_affect_model() -> None:
    block = ParsedBlock(text="x", source_type="p", source_metadata={"a": {"b": [1, 2]}})
    out = to_json_compatible(block.source_metadata)
    out["a"]["b"].append(99)  # type: ignore[index]
    out["a"]["new"] = "x"  # type: ignore[index]
    assert block.source_metadata["a"]["b"] == (1, 2)  # type: ignore[index]
    with pytest.raises(TypeError):
        block.source_metadata["a"]["new"] = "x"  # type: ignore[index]


def test_chinese_ensure_ascii_false() -> None:
    block = ParsedBlock(text="x", source_type="p", source_metadata={"标题": "需求"})
    out = to_json_compatible(block.source_metadata)
    assert json.dumps(out, ensure_ascii=False) == '{"标题": "需求"}'


def test_to_json_rejects_invalid_object() -> None:
    with pytest.raises(ValueError):
        to_json_compatible(object())


def test_to_json_rejects_nan_and_inf() -> None:
    with pytest.raises(ValueError):
        to_json_compatible({"k": float("nan")})
    with pytest.raises(ValueError):
        to_json_compatible({"k": float("inf")})
