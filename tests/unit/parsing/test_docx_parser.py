"""DocxParser 单元测试。"""

from __future__ import annotations

import zipfile
from io import BytesIO

import pytest

from reqpilot.application.ports.document_parser import ParseError, ParseErrorCode
from reqpilot.infrastructure.parsing.docx_parser import DocxParser
from tests.unit.parsing._helpers import make_docx


def test_heading_path_and_paragraph() -> None:
    data = make_docx(
        headings=[(1, "第一章"), (2, "1.1 概述")],
        paragraphs=["正文内容"],
    )
    doc = DocxParser().parse(data)
    assert doc.needs_ocr is False
    types = [b.source_type for b in doc.blocks]
    assert "heading" in types
    assert "paragraph" in types
    para = next(b for b in doc.blocks if b.source_type == "paragraph")
    assert para.text == "正文内容"
    assert para.heading_path == ("第一章", "1.1 概述")


def test_table_rows() -> None:
    data = make_docx(table=[["a", "b"], ["c", "d"]])
    doc = DocxParser().parse(data)
    rows = [b for b in doc.blocks if b.source_type == "table_row"]
    assert len(rows) == 2
    assert "a" in rows[0].text
    assert "c" in rows[1].text


def test_empty_docx() -> None:
    data = make_docx()
    with pytest.raises(ParseError) as exc:
        DocxParser().parse(data)
    assert exc.value.code is ParseErrorCode.EMPTY


def test_corrupt_docx() -> None:
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("[Content_Types].xml", b"<types/>")
        zf.writestr("word/document.xml", b"not valid xml")
    with pytest.raises(ParseError) as exc:
        DocxParser().parse(buf.getvalue())
    assert exc.value.code is ParseErrorCode.CORRUPT


def test_bad_ooxml_container() -> None:
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("[Content_Types].xml", b"<types/>")
        zf.writestr("ppt/presentation.xml", b"<p/>")
    with pytest.raises(ParseError) as exc:
        DocxParser().parse(buf.getvalue())
    assert exc.value.code is ParseErrorCode.OOXML_UNSAFE


def test_docx_iter_corrupt(monkeypatch: pytest.MonkeyPatch) -> None:
    import reqpilot.infrastructure.parsing.docx_parser as dp

    data = make_docx(paragraphs=["x"])

    def boom(doc: object) -> object:
        raise RuntimeError("boom")

    monkeypatch.setattr(dp, "_iter_block_items", boom)
    with pytest.raises(ParseError) as exc:
        DocxParser().parse(data)
    assert exc.value.code is ParseErrorCode.CORRUPT
