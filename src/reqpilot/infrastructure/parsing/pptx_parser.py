"""PptxParser：使用 python-pptx，先做 OOXML 安全检查。"""

from __future__ import annotations

from io import BytesIO

from pptx import Presentation

from reqpilot.application.ingestion.models import ParsedBlock, ParsedDocument
from reqpilot.application.ports.document_parser import ParseError, ParseErrorCode
from reqpilot.infrastructure.parsing.limits import ParserLimits
from reqpilot.infrastructure.parsing.ooxml_safety import check_ooxml


class PptxParser:
    """PPTX 解析器：按幻灯片、shape 顺序提取，不跨幻灯片合并。"""

    def __init__(self, limits: ParserLimits | None = None) -> None:
        self._limits = limits or ParserLimits()

    def parse(self, data: bytes) -> ParsedDocument:
        check_ooxml(data, "ppt/", self._limits)
        try:
            prs = Presentation(BytesIO(data))
            slides = list(prs.slides)
        except ParseError:
            raise
        except Exception:
            raise ParseError(ParseErrorCode.CORRUPT, "pptx read failed") from None

        if len(slides) > self._limits.max_pptx_slides:
            raise ParseError(ParseErrorCode.LIMIT_EXCEEDED, "too many slides")

        blocks: list[ParsedBlock] = []
        try:
            for index, slide in enumerate(slides, start=1):
                title_shape = slide.shapes.title
                title_shape_id = title_shape.shape_id if title_shape is not None else None
                for shape in slide.shapes:
                    if shape.has_text_frame:
                        source_type = (
                            "slide_title"
                            if title_shape_id is not None and shape.shape_id == title_shape_id
                            else "slide_text"
                        )
                        for para in shape.text_frame.paragraphs:
                            text = para.text.strip()
                            if text:
                                blocks.append(
                                    ParsedBlock(
                                        text=text,
                                        source_type=source_type,
                                        slide_number=index,
                                    )
                                )
                    if shape.has_table:
                        for row in shape.table.rows:
                            cells = [c.text.strip() for c in row.cells]
                            row_text = " | ".join(cells)
                            if row_text.strip():
                                blocks.append(
                                    ParsedBlock(
                                        text=row_text,
                                        source_type="table_row",
                                        slide_number=index,
                                    )
                                )
        except ParseError:
            raise
        except Exception:
            raise ParseError(ParseErrorCode.CORRUPT, "pptx read failed") from None

        if not blocks:
            raise ParseError(ParseErrorCode.EMPTY, "empty pptx")
        return ParsedDocument(blocks=tuple(blocks))
