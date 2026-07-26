"""XlsxParser：使用 openpyxl read_only + data_only=False，保留公式文本。"""

from __future__ import annotations

from io import BytesIO
from typing import Any

from openpyxl import load_workbook  # type: ignore[import-untyped]
from openpyxl.worksheet.worksheet import Worksheet  # type: ignore[import-untyped]

from reqpilot.application.ingestion.models import ParsedBlock, ParsedDocument
from reqpilot.application.ports.document_parser import ParseError, ParseErrorCode
from reqpilot.infrastructure.parsing.limits import ParserLimits
from reqpilot.infrastructure.parsing.ooxml_safety import check_ooxml


def _cell_value(value: Any) -> str:
    """稳定可读的单元格值转换，公式以 '=' 开头保留为文本。"""
    if value is None:
        return ""
    if isinstance(value, str) and value.startswith("="):
        return value
    return str(value)


class XlsxParser:
    """XLSX 解析器：每个非空行生成带坐标文本的 ParsedBlock。"""

    def __init__(self, limits: ParserLimits | None = None) -> None:
        self._limits = limits or ParserLimits()

    def parse(self, data: bytes) -> ParsedDocument:
        check_ooxml(data, "xl/", self._limits)
        try:
            wb = load_workbook(BytesIO(data), read_only=True, data_only=False)
        except ParseError:
            raise
        except Exception:
            raise ParseError(ParseErrorCode.CORRUPT, "xlsx read failed") from None

        blocks: list[ParsedBlock] = []
        traversal_error: ParseError | None = None
        try:
            sheet_names = wb.sheetnames
            if len(sheet_names) > self._limits.max_xlsx_sheets:
                raise ParseError(ParseErrorCode.LIMIT_EXCEEDED, "too many sheets")

            non_empty_rows = 0
            rows_scanned = 0
            for name in sheet_names:
                ws: Worksheet = wb[name]
                for row in ws.iter_rows():
                    rows_scanned += 1
                    if rows_scanned > self._limits.max_xlsx_rows_scanned:
                        raise ParseError(ParseErrorCode.LIMIT_EXCEEDED, "too many rows scanned")
                    non_empty = [c for c in row if c.value is not None]
                    if not non_empty:
                        continue
                    non_empty_rows += 1
                    if non_empty_rows > self._limits.max_xlsx_non_empty_rows:
                        raise ParseError(ParseErrorCode.LIMIT_EXCEEDED, "too many rows")
                    first = non_empty[0]
                    last = non_empty[-1]
                    cell_range = f"{first.coordinate}:{last.coordinate}"
                    parts = [f"{c.coordinate}={_cell_value(c.value)}" for c in non_empty]
                    row_text = " | ".join(parts)
                    if row_text.strip():
                        blocks.append(
                            ParsedBlock(
                                text=row_text,
                                source_type="sheet_row",
                                sheet_name=name,
                                cell_range=cell_range,
                            )
                        )
        except ParseError as exc:
            traversal_error = exc
        except Exception:
            traversal_error = ParseError(ParseErrorCode.CORRUPT, "xlsx read failed")
        finally:
            # workbook 正常路径最多 close 一次；close 失败不得覆盖已有解析错误。
            try:
                wb.close()
            except Exception:
                if traversal_error is None:
                    traversal_error = ParseError(ParseErrorCode.CORRUPT, "xlsx close failed")

        if traversal_error is not None:
            raise traversal_error
        if not blocks:
            raise ParseError(ParseErrorCode.EMPTY, "empty xlsx")
        return ParsedDocument(blocks=tuple(blocks))
