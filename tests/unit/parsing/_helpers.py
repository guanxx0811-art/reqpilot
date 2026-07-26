"""B2 测试 helper：运行时生成小型 DOCX/PPTX/XLSX/PDF fixture，不引入 reportlab。"""

from __future__ import annotations

from io import BytesIO
from typing import Any

from docx import Document as DocxDocument  # type: ignore[import-untyped]
from openpyxl import Workbook  # type: ignore[import-untyped]
from pptx import Presentation  # type: ignore[import-untyped]
from pptx.util import Inches  # type: ignore[import-untyped]


def _escape_pdf(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def make_pdf(pages_text: list[str]) -> bytes:
    """构造最小可被 pypdf 提取的 PDF，每页一段文本。"""
    num_pages = len(pages_text)
    font_id = 1
    catalog_id = 2
    pages_id = 3
    page_ids = [4 + i * 2 for i in range(num_pages)]
    content_ids = [5 + i * 2 for i in range(num_pages)]

    objects: dict[int, bytes] = {}
    objects[font_id] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[pages_id] = f"<< /Type /Pages /Kids [{kids}] /Count {num_pages} >>".encode()
    objects[catalog_id] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode()
    for i, text in enumerate(pages_text):
        pid = page_ids[i]
        cid = content_ids[i]
        content = f"BT /F1 12 Tf 50 700 Td ({_escape_pdf(text)}) Tj ET".encode("latin-1")
        objects[cid] = (
            f"<< /Length {len(content)} >>".encode() + b"\nstream\n" + content + b"\nendstream"
        )
        objects[pid] = (
            f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 612 792] "
            f"/Contents {cid} 0 R /Resources << /Font << /F1 {font_id} 0 R >> >> >>"
        ).encode()

    out = b"%PDF-1.4\n"
    offsets: dict[int, int] = {}
    max_id = max(objects)
    for num in range(1, max_id + 1):
        offsets[num] = len(out)
        out += f"{num} 0 obj\n".encode() + objects[num] + b"\nendobj\n"
    xref_offset = len(out)
    out += b"xref\n"
    out += f"0 {max_id + 1}\n".encode()
    out += b"0000000000 65535 f \n"
    for num in range(1, max_id + 1):
        out += f"{offsets[num]:010d} 00000 n \n".encode()
    out += b"trailer\n"
    out += f"<< /Size {max_id + 1} /Root {catalog_id} 0 R >>\n".encode()
    out += b"startxref\n"
    out += f"{xref_offset}\n".encode()
    out += b"%%EOF"
    return out


def make_docx(
    *,
    headings: list[tuple[int, str]] | None = None,
    paragraphs: list[str] | None = None,
    table: list[list[str]] | None = None,
) -> bytes:
    doc = DocxDocument()
    for level, text in headings or []:
        doc.add_heading(text, level=level)
    for text in paragraphs or []:
        doc.add_paragraph(text)
    if table:
        rows = len(table)
        cols = max(len(r) for r in table)
        t = doc.add_table(rows=rows, cols=cols)
        for r, row in enumerate(table):
            for c, val in enumerate(row):
                t.cell(r, c).text = val
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def make_pptx(slides: list[dict[str, Any]]) -> bytes:
    prs = Presentation()
    for slide_spec in slides:
        slide = prs.slides.add_slide(prs.slide_layouts[1])
        if "title" in slide_spec and slide.shapes.title is not None:
            slide.shapes.title.text = slide_spec["title"]
        if "body" in slide_spec:
            slide.placeholders[1].text = slide_spec["body"]
        if "table" in slide_spec:
            data = slide_spec["table"]
            rows, cols = len(data), len(data[0])
            graphic = slide.shapes.add_table(rows, cols, Inches(1), Inches(2), Inches(5), Inches(2))
            tbl = graphic.table
            for r, row in enumerate(data):
                for c, val in enumerate(row):
                    tbl.cell(r, c).text = val
    buf = BytesIO()
    prs.save(buf)
    return buf.getvalue()


def make_xlsx(sheets: dict[str, list[list[Any]]]) -> bytes:
    wb = Workbook()
    first = True
    for name, rows in sheets.items():
        if first:
            ws = wb.active
            assert ws is not None
            ws.title = name
            first = False
        else:
            ws = wb.create_sheet(name)
        for row in rows:
            ws.append(row)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
