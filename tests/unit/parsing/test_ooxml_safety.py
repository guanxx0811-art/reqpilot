"""OOXML 安全检查单元测试。"""

from __future__ import annotations

import zipfile
from io import BytesIO

import pytest

from reqpilot.application.ports.document_parser import ParseError, ParseErrorCode
from reqpilot.infrastructure.parsing.limits import ParserLimits
from reqpilot.infrastructure.parsing.ooxml_safety import check_ooxml


def _make_zip(entries: dict[str, bytes]) -> bytes:
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


def _valid_docx_zip() -> bytes:
    return _make_zip({"[Content_Types].xml": b"<types/>", "word/document.xml": b"<doc/>"})


def _patch_central_flag(data: bytes, target_name: str, flag: int) -> bytes:
    """手动设置中央目录 entry 的 flag_bits。

    zipfile.writestr 会清除加密位，需直接改写中央目录。
    """
    buf = bytearray(data)
    name = target_name.encode()
    sig = b"PK\x01\x02"
    pos = 0
    while True:
        pos = buf.find(sig, pos)
        if pos == -1:
            break
        name_len = int.from_bytes(buf[pos + 28 : pos + 30], "little")
        extra_len = int.from_bytes(buf[pos + 30 : pos + 32], "little")
        comment_len = int.from_bytes(buf[pos + 32 : pos + 34], "little")
        name_bytes = bytes(buf[pos + 46 : pos + 46 + name_len])
        if name_bytes == name:
            buf[pos + 8 : pos + 10] = flag.to_bytes(2, "little")
            break
        pos += 46 + name_len + extra_len + comment_len
    return bytes(buf)


def test_valid_docx_passes() -> None:
    check_ooxml(_valid_docx_zip(), "word/", ParserLimits())  # 不抛


def test_invalid_zip() -> None:
    with pytest.raises(ParseError) as exc:
        check_ooxml(b"not a zip", "word/", ParserLimits())
    assert exc.value.code is ParseErrorCode.OOXML_UNSAFE


def test_too_many_entries() -> None:
    entries = {"[Content_Types].xml": b"x", "word/document.xml": b"y"}
    for i in range(10):
        entries[f"word/p{i}.xml"] = b"z"
    with pytest.raises(ParseError) as exc:
        check_ooxml(_make_zip(entries), "word/", ParserLimits(max_archive_entries=5))
    assert exc.value.code is ParseErrorCode.OOXML_UNSAFE


def test_single_entry_too_large() -> None:
    entries = {
        "[Content_Types].xml": b"x",
        "word/document.xml": b"a" * 200,
    }
    with pytest.raises(ParseError) as exc:
        check_ooxml(_make_zip(entries), "word/", ParserLimits(max_archive_single_entry_bytes=100))
    assert exc.value.code is ParseErrorCode.OOXML_UNSAFE


def test_total_uncompressed_too_large() -> None:
    entries = {
        "[Content_Types].xml": b"a" * 60,
        "word/document.xml": b"b" * 60,
    }
    with pytest.raises(ParseError) as exc:
        check_ooxml(
            _make_zip(entries),
            "word/",
            ParserLimits(max_archive_uncompressed_bytes=100, max_archive_single_entry_bytes=80),
        )
    assert exc.value.code is ParseErrorCode.OOXML_UNSAFE


def test_compression_ratio_exceeded() -> None:
    entries = {
        "[Content_Types].xml": b"x",
        "word/document.xml": b"\x00" * 100_000,
    }
    with pytest.raises(ParseError) as exc:
        check_ooxml(_make_zip(entries), "word/", ParserLimits())
    assert exc.value.code is ParseErrorCode.OOXML_UNSAFE


def test_encrypted_entry() -> None:
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("[Content_Types].xml", b"x")
        zf.writestr("word/document.xml", b"secret")
    data = _patch_central_flag(buf.getvalue(), "word/document.xml", 0x1)
    with pytest.raises(ParseError) as exc:
        check_ooxml(data, "word/", ParserLimits())
    assert exc.value.code is ParseErrorCode.OOXML_UNSAFE


def test_traversal_entry_path() -> None:
    entries = {"[Content_Types].xml": b"x", "word/../evil.xml": b"y"}
    with pytest.raises(ParseError) as exc:
        check_ooxml(_make_zip(entries), "word/", ParserLimits())
    assert exc.value.code is ParseErrorCode.OOXML_UNSAFE


def test_missing_content_types() -> None:
    entries = {"word/document.xml": b"<doc/>"}
    with pytest.raises(ParseError) as exc:
        check_ooxml(_make_zip(entries), "word/", ParserLimits())
    assert exc.value.code is ParseErrorCode.OOXML_UNSAFE


def test_format_directory_mismatch() -> None:
    entries = {"[Content_Types].xml": b"<types/>", "ppt/presentation.xml": b"<p/>"}
    with pytest.raises(ParseError) as exc:
        check_ooxml(_make_zip(entries), "word/", ParserLimits())
    assert exc.value.code is ParseErrorCode.OOXML_UNSAFE
