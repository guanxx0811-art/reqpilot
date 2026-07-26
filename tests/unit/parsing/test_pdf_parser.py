"""PdfParser 单元测试。"""

from __future__ import annotations

import pytest

from reqpilot.application.ports.document_parser import ParseError, ParseErrorCode
from reqpilot.infrastructure.parsing.limits import ParserLimits
from reqpilot.infrastructure.parsing.pdf_parser import PdfParser
from tests.unit.parsing._helpers import make_pdf


def test_pdf_with_text() -> None:
    result = PdfParser().parse(make_pdf(["Hello PDF"]))
    assert result.needs_ocr is False
    assert len(result.blocks) == 1
    assert "Hello PDF" in result.blocks[0].text
    assert result.blocks[0].source_type == "page_text"
    assert result.blocks[0].page_number == 1


def test_pdf_multi_page_position() -> None:
    result = PdfParser().parse(make_pdf(["page one", "page two", "page three"]))
    assert [b.page_number for b in result.blocks] == [1, 2, 3]
    assert "page two" in result.blocks[1].text


def test_pdf_corrupt() -> None:
    with pytest.raises(ParseError) as exc:
        PdfParser().parse(b"not a pdf")
    assert exc.value.code is ParseErrorCode.CORRUPT


def test_pdf_all_blank_pages_needs_ocr() -> None:
    # 构造一个结构合法但文本提取为空的多页 PDF：用空字符串页。
    result = PdfParser().parse(make_pdf(["", ""]))
    assert result.needs_ocr is True
    assert result.blocks == ()


def test_pdf_page_limit_exceeded_no_partial() -> None:
    limits = ParserLimits(max_pdf_pages=2)
    pages = [f"p{i}" for i in range(3)]
    with pytest.raises(ParseError) as exc:
        PdfParser(limits).parse(make_pdf(pages))
    assert exc.value.code is ParseErrorCode.LIMIT_EXCEEDED


def test_pdf_zero_pages_empty() -> None:
    from io import BytesIO

    import pypdf  # type: ignore[import-untyped]

    writer = pypdf.PdfWriter()
    buf = BytesIO()
    writer.write(buf)
    with pytest.raises(ParseError) as exc:
        PdfParser().parse(buf.getvalue())
    assert exc.value.code is ParseErrorCode.EMPTY


def test_pdf_page_extract_corrupt(monkeypatch: pytest.MonkeyPatch) -> None:
    import pypdf

    data = make_pdf(["hello"])

    class _BoomPage:
        def extract_text(self) -> str:
            raise RuntimeError("boom")

    class _BoomReader:
        def __init__(self) -> None:
            self.pages = [_BoomPage()]

    monkeypatch.setattr(pypdf, "PdfReader", lambda stream: _BoomReader())
    with pytest.raises(ParseError) as exc:
        PdfParser().parse(data)
    assert exc.value.code is ParseErrorCode.CORRUPT
