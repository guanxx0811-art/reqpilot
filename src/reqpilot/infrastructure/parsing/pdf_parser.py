"""PdfParser：使用 pypdf，不写临时文件。"""

from __future__ import annotations

from io import BytesIO

import pypdf

from reqpilot.application.ingestion.models import ParsedBlock, ParsedDocument
from reqpilot.application.ports.document_parser import ParseError, ParseErrorCode
from reqpilot.infrastructure.parsing.limits import ParserLimits


class PdfParser:
    """PDF 解析器，仅提取文本，不实现 OCR，不解析表格结构。"""

    def __init__(self, limits: ParserLimits | None = None) -> None:
        self._limits = limits or ParserLimits()

    def parse(self, data: bytes) -> ParsedDocument:
        try:
            reader = pypdf.PdfReader(BytesIO(data))
            pages = reader.pages
        except ParseError:
            raise
        except Exception:
            raise ParseError(ParseErrorCode.CORRUPT, "pdf read failed") from None

        if len(pages) == 0:
            raise ParseError(ParseErrorCode.EMPTY, "no pages")
        if len(pages) > self._limits.max_pdf_pages:
            raise ParseError(ParseErrorCode.LIMIT_EXCEEDED, "too many pages")

        blocks: list[ParsedBlock] = []
        for index, page in enumerate(pages, start=1):
            try:
                raw = page.extract_text() or ""
            except ParseError:
                raise
            except Exception:
                raise ParseError(ParseErrorCode.CORRUPT, "page extract failed") from None
            text = raw.strip()
            if not text:
                continue
            blocks.append(ParsedBlock(text=text, source_type="page_text", page_number=index))

        if not blocks:
            return ParsedDocument(blocks=(), needs_ocr=True)
        return ParsedDocument(blocks=tuple(blocks))
