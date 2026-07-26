"""ParseError 清洗单元测试。"""

from __future__ import annotations

from reqpilot.application.ports.document_parser import ParseError, ParseErrorCode


def test_message_truncated_to_256() -> None:
    err = ParseError(ParseErrorCode.CORRUPT, "x" * 1000)
    assert len(err.message) == 256


def test_str_does_not_contain_truncated_part() -> None:
    err = ParseError(ParseErrorCode.CORRUPT, "abcdefghij" * 100)
    s = str(err)
    assert "abcdefghij" * 100 not in s
    assert ParseErrorCode.CORRUPT.value in s


def test_args_contain_cleaned_only() -> None:
    err = ParseError(ParseErrorCode.CORRUPT, "hello\nworld")
    assert len(err.args) == 1
    assert "hello\nworld" not in err.args[0]


def test_multiline_folded_to_single_line() -> None:
    err = ParseError(ParseErrorCode.CORRUPT, "line1\nline2\tline3")
    assert "\n" not in err.message
    assert "\t" not in err.message
    assert err.message == "line1 line2 line3"


def test_no_message_stable() -> None:
    err = ParseError(ParseErrorCode.EMPTY)
    assert err.message == ""
    assert str(err) == ParseErrorCode.EMPTY.value
