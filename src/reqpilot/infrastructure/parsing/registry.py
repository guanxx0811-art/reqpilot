"""Parser Registry：按 DocumentType 选择 Parser，不提供默认 fallback。"""

from __future__ import annotations

from reqpilot.application.ports.document_parser import DocumentParser, ParseError, ParseErrorCode
from reqpilot.domain.enums import DocumentType
from reqpilot.infrastructure.parsing.docx_parser import DocxParser
from reqpilot.infrastructure.parsing.limits import ParserLimits
from reqpilot.infrastructure.parsing.pdf_parser import PdfParser
from reqpilot.infrastructure.parsing.pptx_parser import PptxParser
from reqpilot.infrastructure.parsing.text_parser import TextParser
from reqpilot.infrastructure.parsing.xlsx_parser import XlsxParser


class ParserRegistry:
    """按 DocumentType 返回对应 Parser；未支持类型抛 parse_unsupported。"""

    def __init__(self, limits: ParserLimits | None = None) -> None:
        limits = limits or ParserLimits()
        text_parser = TextParser()
        self._parsers: dict[DocumentType, DocumentParser] = {
            DocumentType.PDF: PdfParser(limits),
            DocumentType.DOCX: DocxParser(limits),
            DocumentType.PPTX: PptxParser(limits),
            DocumentType.XLSX: XlsxParser(limits),
            DocumentType.TXT: text_parser,
            DocumentType.PASTED: text_parser,
        }

    def get(self, document_type: DocumentType) -> DocumentParser:
        parser = self._parsers.get(document_type)
        if parser is None:
            raise ParseError(ParseErrorCode.UNSUPPORTED, f"unsupported: {document_type.value}")
        return parser
