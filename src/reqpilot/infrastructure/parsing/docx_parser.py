"""DocxParser：使用 python-docx，先做 OOXML 安全检查。"""

from __future__ import annotations

from collections.abc import Iterator
from io import BytesIO

from docx import Document as open_docx
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table
from docx.text.paragraph import Paragraph

from reqpilot.application.ingestion.models import ParsedBlock, ParsedDocument
from reqpilot.application.ports.document_parser import ParseError, ParseErrorCode
from reqpilot.infrastructure.parsing.limits import ParserLimits
from reqpilot.infrastructure.parsing.ooxml_safety import check_ooxml


def _iter_block_items(doc: object) -> Iterator[Paragraph | Table]:
    """按文档顺序遍历段落与表格。"""
    body = doc.element.body  # type: ignore[attr-defined]
    for child in body.iterchildren():
        if isinstance(child, CT_P):
            yield Paragraph(child, doc)  # type: ignore[arg-type]
        elif isinstance(child, CT_Tbl):
            yield Table(child, doc)  # type: ignore[arg-type]


def _heading_level(style_name: str) -> int | None:
    """从 'heading 1' 等样式名提取层级。"""
    parts = style_name.lower().split()
    if len(parts) >= 2 and parts[0] == "heading":
        try:
            return int(parts[1])
        except ValueError:
            return None
    return None


class DocxParser:
    """DOCX 解析器：提取标题、段落与表格行，维护 heading_path。"""

    def __init__(self, limits: ParserLimits | None = None) -> None:
        self._limits = limits or ParserLimits()

    def parse(self, data: bytes) -> ParsedDocument:
        check_ooxml(data, "word/", self._limits)
        try:
            doc = open_docx(BytesIO(data))
        except ParseError:
            raise
        except Exception:
            raise ParseError(ParseErrorCode.CORRUPT, "docx read failed") from None

        blocks: list[ParsedBlock] = []
        heading_path: list[str] = []
        try:
            for block in _iter_block_items(doc):
                if isinstance(block, Paragraph):
                    text = block.text.strip()
                    if not text:
                        continue
                    style_name = block.style.name if block.style else ""
                    level = _heading_level(style_name)
                    if level is not None:
                        heading_path = heading_path[: level - 1] + [text]
                        blocks.append(
                            ParsedBlock(
                                text=text,
                                source_type="heading",
                                heading_path=tuple(heading_path),
                            )
                        )
                    else:
                        blocks.append(
                            ParsedBlock(
                                text=text,
                                source_type="paragraph",
                                heading_path=tuple(heading_path),
                            )
                        )
                elif isinstance(block, Table):
                    for row in block.rows:
                        cells = [c.text.strip() for c in row.cells]
                        row_text = " | ".join(cells)
                        if row_text.strip():
                            blocks.append(
                                ParsedBlock(
                                    text=row_text,
                                    source_type="table_row",
                                    heading_path=tuple(heading_path),
                                )
                            )
        except ParseError:
            raise
        except Exception:
            raise ParseError(ParseErrorCode.CORRUPT, "docx read failed") from None

        if not blocks:
            raise ParseError(ParseErrorCode.EMPTY, "empty docx")
        return ParsedDocument(blocks=tuple(blocks))
