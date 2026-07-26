"""Parser 限制配置，超限整次解析失败，不返回部分结果。"""

from __future__ import annotations

from dataclasses import dataclass, fields


@dataclass(frozen=True, slots=True)
class ParserLimits:
    """解析限制，本轮通过构造函数注入，不增加 Settings 字段。"""

    max_pdf_pages: int = 500
    max_pptx_slides: int = 500
    max_xlsx_sheets: int = 100
    max_xlsx_non_empty_rows: int = 50_000
    max_xlsx_rows_scanned: int = 100_000
    max_archive_entries: int = 10_000
    max_archive_uncompressed_bytes: int = 209_715_200
    max_archive_single_entry_bytes: int = 52_428_800
    max_archive_compression_ratio: int = 100

    def __post_init__(self) -> None:
        for f in fields(self):
            value = getattr(self, f.name)
            if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
                raise ValueError(f"{f.name} 必须为正整数")
