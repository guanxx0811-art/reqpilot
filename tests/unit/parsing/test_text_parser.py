"""TextParser 单元测试。"""

from __future__ import annotations

import pytest

from reqpilot.application.ports.document_parser import ParseError, ParseErrorCode
from reqpilot.infrastructure.parsing.text_parser import TextParser


def test_utf8() -> None:
    result = TextParser().parse("你好\nworld\n\n第二段".encode())
    assert [b.text for b in result.blocks] == ["你好\nworld", "第二段"]
    assert all(b.source_type == "paragraph" for b in result.blocks)


def test_utf8_sig_bom() -> None:
    result = TextParser().parse("﻿hello".encode())
    assert result.blocks[0].text == "hello"


def test_gb18030() -> None:
    result = TextParser().parse("你好世界".encode("gb18030"))
    assert result.blocks[0].text == "你好世界"


def test_crlf_cr_normalized() -> None:
    result = TextParser().parse(b"a\r\nb\rc")
    assert result.blocks[0].text == "a\nb\nc"


def test_unsupported_encoding_rejected() -> None:
    with pytest.raises(ParseError) as exc:
        TextParser().parse("hello".encode("utf-16"))
    assert exc.value.code is ParseErrorCode.ENCODING_UNSUPPORTED


def test_blank_text_rejected() -> None:
    with pytest.raises(ParseError) as exc:
        TextParser().parse(b"   \n  ")
    assert exc.value.code is ParseErrorCode.EMPTY


def test_leading_indent_preserved() -> None:
    result = TextParser().parse(b"  indented")
    assert result.blocks[0].text == "  indented"


def test_trailing_space_preserved() -> None:
    result = TextParser().parse(b"trailing  ")
    assert result.blocks[0].text == "trailing  "


def test_internal_newline_preserved() -> None:
    result = TextParser().parse(b"line1\nline2")
    assert result.blocks[0].text == "line1\nline2"


def test_blank_separator_no_empty_block() -> None:
    result = TextParser().parse(b"a\n\n\n\nb")
    assert [b.text for b in result.blocks] == ["a", "b"]


def test_space_only_line_separates() -> None:
    result = TextParser().parse("第一段\n   \n第二段".encode())
    assert [b.text for b in result.blocks] == ["第一段", "第二段"]


def test_tab_only_line_separates() -> None:
    result = TextParser().parse(b"a\n\t\nb")
    assert [b.text for b in result.blocks] == ["a", "b"]


def test_multiple_blank_separator_lines() -> None:
    result = TextParser().parse(b"a\n   \n\t\n\nb")
    assert [b.text for b in result.blocks] == ["a", "b"]


def test_leading_blank_lines_no_empty_block() -> None:
    result = TextParser().parse(b"\n   \na")
    assert [b.text for b in result.blocks] == ["a"]


def test_trailing_blank_lines_no_empty_block() -> None:
    result = TextParser().parse(b"a\n   \n\t")
    assert [b.text for b in result.blocks] == ["a"]


def test_paragraph_surrounding_spaces_preserved() -> None:
    result = TextParser().parse(b"  leading  \n\n  trailing  ")
    assert [b.text for b in result.blocks] == ["  leading  ", "  trailing  "]
