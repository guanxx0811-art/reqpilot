"""Chunker 单元测试。"""

from __future__ import annotations

from uuid import uuid4

import pytest

from reqpilot.application.ingestion.models import ParsedBlock, ParsedDocument, make_chunk_id
from reqpilot.infrastructure.chunking.chunker import Chunker, ChunkingError

_PID = uuid4()
_DID = uuid4()
_VID = uuid4()


def _chunk(parsed: ParsedDocument, chunker: Chunker | None = None) -> list:
    c = chunker or Chunker()
    return c.chunk(parsed, project_id=_PID, document_id=_DID, document_version_id=_VID)


def _one(text: str, chunker: Chunker) -> list:
    parsed = ParsedDocument(blocks=(ParsedBlock(text=text, source_type="paragraph"),))
    return _chunk(parsed, chunker)


def test_short_block_single_chunk() -> None:
    chunks = _one("hello", Chunker())
    assert len(chunks) == 1
    assert chunks[0].text == "hello"
    assert chunks[0].chunk_index == 0
    assert chunks[0].char_count == 5


def test_no_overlap_exact_rebuild() -> None:
    text = "abcdefghij"
    chunks = _one(text, Chunker(chunk_size=4, chunk_overlap=0))
    assert "".join(c.text for c in chunks) == text


def test_overlap_exact_rebuild() -> None:
    text = "abcdefghij"
    chunks = _one(text, Chunker(chunk_size=4, chunk_overlap=1))
    # 去除每片首字符（除第一片）后拼接应还原原文。
    rebuilt = chunks[0].text + "".join(c.text[1:] for c in chunks[1:])
    assert rebuilt == text


def test_boundaryless_exact_rebuild() -> None:
    text = "aaaaaaaaaa"
    chunks = _one(text, Chunker(chunk_size=4, chunk_overlap=0))
    assert "".join(c.text for c in chunks) == text


def test_each_chunk_len_le_size() -> None:
    text = "a" * 1000
    chunks = _one(text, Chunker(chunk_size=400, chunk_overlap=50))
    assert all(len(c.text) <= 400 for c in chunks)


def test_non_tail_chunk_len_gt_overlap() -> None:
    text = "a" * 1000
    chunks = _one(text, Chunker(chunk_size=400, chunk_overlap=50))
    assert all(len(c.text) > 50 for c in chunks[:-1])


def test_punctuation_does_not_crawl_one_char() -> None:
    text = "a。b。c。d。e"
    chunks = _one(text, Chunker(chunk_size=4, chunk_overlap=1))
    # 不应每片都恰好前进 1：至少存在一片长度 > overlap+1。
    assert any(len(c.text) > 2 for c in chunks)


def test_continuous_punctuation() -> None:
    text = "。。。。"
    chunks = _one(text, Chunker(chunk_size=10, chunk_overlap=2))
    assert len(chunks) == 1
    assert chunks[0].text == "。。。。"


def test_multibyte_chinese() -> None:
    text = "你好世界测试"
    chunks = _one(text, Chunker(chunk_size=4, chunk_overlap=1))
    rebuilt = chunks[0].text + "".join(c.text[1:] for c in chunks[1:])
    assert rebuilt == text


def test_blank_region_raises_chunking_error() -> None:
    # 长空白区间在小 chunk_size 下无法生成非空片段，显式报错。
    text = "a\n\n\n\n\nb"
    with pytest.raises(ChunkingError):
        _one(text, Chunker(chunk_size=2, chunk_overlap=0))


def test_no_cross_block_or_page() -> None:
    b1 = ParsedBlock(text="first", source_type="paragraph", page_number=1)
    b2 = ParsedBlock(text="second", source_type="paragraph", page_number=2)
    chunks = _chunk(ParsedDocument(blocks=(b1, b2)))
    assert len(chunks) == 2
    assert chunks[0].text == "first"
    assert chunks[0].page_number == 1
    assert chunks[1].text == "second"
    assert chunks[1].page_number == 2


def test_continuous_chunk_index() -> None:
    blocks = tuple(ParsedBlock(text=f"b{i}", source_type="paragraph") for i in range(5))
    chunks = _chunk(ParsedDocument(blocks=blocks))
    assert [c.chunk_index for c in chunks] == [0, 1, 2, 3, 4]


def test_uuidv5_matches_index() -> None:
    text = "hello world " * 100
    chunks = _one(text, Chunker(chunk_size=100, chunk_overlap=20))
    for c in chunks:
        assert c.id == make_chunk_id(_VID, c.chunk_index)


def test_deterministic_same_input() -> None:
    text = "hello world " * 100
    chunker = Chunker(chunk_size=100, chunk_overlap=20)
    c1 = _one(text, chunker)
    c2 = _one(text, chunker)
    assert len(c1) == len(c2)
    for a, b in zip(c1, c2, strict=True):
        assert a.id == b.id
        assert a.text == b.text
        assert a.chunk_index == b.chunk_index


def test_invalid_chunk_size() -> None:
    with pytest.raises(ValueError):
        Chunker(chunk_size=0)


def test_invalid_overlap_negative() -> None:
    with pytest.raises(ValueError):
        Chunker(chunk_size=100, chunk_overlap=-1)


def test_invalid_overlap_not_less_than_size() -> None:
    with pytest.raises(ValueError):
        Chunker(chunk_size=100, chunk_overlap=100)


def test_inherits_heading_path_and_metadata() -> None:
    block = ParsedBlock(
        text="content",
        source_type="paragraph",
        heading_path=("第一章", "1.1"),
        source_metadata={"k": "v"},
    )
    chunks = _chunk(ParsedDocument(blocks=(block,)))
    assert chunks[0].heading_path == ("第一章", "1.1")
    assert chunks[0].source_metadata == {"k": "v"}
