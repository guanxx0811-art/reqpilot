"""Parser Registry 单元测试。"""

from __future__ import annotations

import pytest

from reqpilot.application.ports.document_parser import ParseError, ParseErrorCode
from reqpilot.domain.enums import DocumentType
from reqpilot.infrastructure.parsing.docx_parser import DocxParser
from reqpilot.infrastructure.parsing.pdf_parser import PdfParser
from reqpilot.infrastructure.parsing.pptx_parser import PptxParser
from reqpilot.infrastructure.parsing.registry import ParserRegistry
from reqpilot.infrastructure.parsing.text_parser import TextParser
from reqpilot.infrastructure.parsing.xlsx_parser import XlsxParser


def test_registry_maps_each_type() -> None:
    reg = ParserRegistry()
    assert isinstance(reg.get(DocumentType.PDF), PdfParser)
    assert isinstance(reg.get(DocumentType.DOCX), DocxParser)
    assert isinstance(reg.get(DocumentType.PPTX), PptxParser)
    assert isinstance(reg.get(DocumentType.XLSX), XlsxParser)
    assert isinstance(reg.get(DocumentType.TXT), TextParser)
    assert isinstance(reg.get(DocumentType.PASTED), TextParser)


def test_registry_unsupported_raises() -> None:
    reg = ParserRegistry()
    reg._parsers.pop(DocumentType.XLSX)  # type: ignore[attr-defined]
    with pytest.raises(ParseError) as exc:
        reg.get(DocumentType.XLSX)
    assert exc.value.code is ParseErrorCode.UNSUPPORTED


def test_txt_and_pasted_share_text_parser() -> None:
    reg = ParserRegistry()
    assert reg.get(DocumentType.TXT) is reg.get(DocumentType.PASTED)
