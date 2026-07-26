"""XlsxParser 单元测试。"""

from __future__ import annotations

import pytest

from reqpilot.application.ports.document_parser import ParseError, ParseErrorCode
from reqpilot.infrastructure.parsing.limits import ParserLimits
from reqpilot.infrastructure.parsing.xlsx_parser import XlsxParser
from tests.unit.parsing._helpers import make_xlsx


class _FakeCell:
    """模拟 openpyxl cell，只暴露 coordinate 与 value。"""

    def __init__(self, coordinate: str, value: object) -> None:
        self.coordinate = coordinate
        self.value = value


def _make_fake_wb(
    *,
    rows: list[list[_FakeCell]] | None = None,
    iter_error: BaseException | None = None,
    close_error: BaseException | None = None,
    close_calls: list[bool] | None = None,
) -> object:
    """构造可控 FakeWb，用于 close 错误边界测试。"""

    class _FakeWs:
        def iter_rows(self) -> object:
            if iter_error is not None:
                raise iter_error
            return iter(rows or [])

    class _FakeWb:
        sheetnames = ["S"]

        def __getitem__(self, name: str) -> object:
            return _FakeWs()

        def close(self) -> None:
            if close_calls is not None:
                close_calls.append(True)
            if close_error is not None:
                raise close_error

    return _FakeWb()


def test_sheet_name_and_cell_range() -> None:
    data = make_xlsx({"Sheet1": [["name", "age"], ["alice", "30"]]})
    doc = XlsxParser().parse(data)
    assert all(b.sheet_name == "Sheet1" for b in doc.blocks)
    assert all(b.source_type == "sheet_row" for b in doc.blocks)
    assert doc.blocks[0].cell_range == "A1:B1"
    assert doc.blocks[1].cell_range == "A2:B2"


def test_coordinate_text_with_formula() -> None:
    data = make_xlsx({"S": [["=A1+1", "val"]]})
    doc = XlsxParser().parse(data)
    assert doc.blocks[0].text == "A1==A1+1 | B1=val"


def test_empty_column_keeps_coordinates() -> None:
    data = make_xlsx({"S": [["a", None, "c"]]})
    doc = XlsxParser().parse(data)
    assert doc.blocks[0].text == "A1=a | C1=c"
    assert doc.blocks[0].cell_range == "A1:C1"


def test_empty_rows_skipped() -> None:
    data = make_xlsx({"S": [["a", "b"], [None, None], ["c", "d"]]})
    doc = XlsxParser().parse(data)
    assert len(doc.blocks) == 2
    assert "A1=a" in doc.blocks[0].text
    assert "A3=c" in doc.blocks[1].text


def test_empty_workbook() -> None:
    data = make_xlsx({"S": []})
    with pytest.raises(ParseError) as exc:
        XlsxParser().parse(data)
    assert exc.value.code is ParseErrorCode.EMPTY


def test_non_empty_row_limit_exceeded() -> None:
    data = make_xlsx({"S": [[f"r{i}"] for i in range(3)]})
    with pytest.raises(ParseError) as exc:
        XlsxParser(ParserLimits(max_xlsx_non_empty_rows=2, max_xlsx_rows_scanned=100)).parse(data)
    assert exc.value.code is ParseErrorCode.LIMIT_EXCEEDED


def test_scanned_row_limit_exceeded() -> None:
    # 含空行：空行计入 scanned 但不计 non_empty。
    rows = [["a"], [None], ["b"], [None], ["c"]]
    data = make_xlsx({"S": rows})
    with pytest.raises(ParseError) as exc:
        XlsxParser(ParserLimits(max_xlsx_rows_scanned=3, max_xlsx_non_empty_rows=100)).parse(data)
    assert exc.value.code is ParseErrorCode.LIMIT_EXCEEDED


def test_multiple_sheets_not_merged() -> None:
    data = make_xlsx({"S1": [["a"]], "S2": [["b"]]})
    doc = XlsxParser().parse(data)
    sheets = {b.sheet_name for b in doc.blocks}
    assert sheets == {"S1", "S2"}


def test_parser_limits_rejects_non_positive() -> None:
    with pytest.raises(ValueError):
        ParserLimits(max_pdf_pages=0)
    with pytest.raises(ValueError):
        ParserLimits(max_xlsx_rows_scanned=-1)


def test_xlsx_iter_corrupt_and_closes(monkeypatch: pytest.MonkeyPatch) -> None:
    import reqpilot.infrastructure.parsing.xlsx_parser as xp

    data = make_xlsx({"S": [["a"]]})
    closed: list[bool] = []

    class _FakeWs:
        def iter_rows(self) -> object:
            raise RuntimeError("boom")

    class _FakeWb:
        sheetnames = ["S"]

        def __getitem__(self, name: str) -> _FakeWs:
            return _FakeWs()

        def close(self) -> None:
            closed.append(True)

    monkeypatch.setattr(xp, "load_workbook", lambda stream, **kw: _FakeWb())
    with pytest.raises(ParseError) as exc:
        XlsxParser().parse(data)
    assert exc.value.code is ParseErrorCode.CORRUPT
    assert closed == [True]


def test_close_failure_after_normal_iter(monkeypatch: pytest.MonkeyPatch) -> None:
    import reqpilot.infrastructure.parsing.xlsx_parser as xp

    data = make_xlsx({"S": [["a"]]})
    fake_wb = _make_fake_wb(
        rows=[[_FakeCell("A1", "a")]],
        close_error=RuntimeError("close boom"),
    )
    monkeypatch.setattr(xp, "load_workbook", lambda stream, **kw: fake_wb)
    with pytest.raises(ParseError) as exc:
        XlsxParser().parse(data)
    assert exc.value.code is ParseErrorCode.CORRUPT
    assert "close boom" not in exc.value.message


def test_limit_exceeded_preserved_on_close_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    import reqpilot.infrastructure.parsing.xlsx_parser as xp

    data = make_xlsx({"S": [["a"]]})
    fake_wb = _make_fake_wb(
        iter_error=ParseError(ParseErrorCode.LIMIT_EXCEEDED, "too many rows scanned"),
        close_error=RuntimeError("close boom"),
    )
    monkeypatch.setattr(xp, "load_workbook", lambda stream, **kw: fake_wb)
    with pytest.raises(ParseError) as exc:
        XlsxParser().parse(data)
    assert exc.value.code is ParseErrorCode.LIMIT_EXCEEDED


def test_generic_exception_corrupt_on_close_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    import reqpilot.infrastructure.parsing.xlsx_parser as xp

    data = make_xlsx({"S": [["a"]]})
    fake_wb = _make_fake_wb(
        iter_error=RuntimeError("iter boom"),
        close_error=RuntimeError("close boom"),
    )
    monkeypatch.setattr(xp, "load_workbook", lambda stream, **kw: fake_wb)
    with pytest.raises(ParseError) as exc:
        XlsxParser().parse(data)
    assert exc.value.code is ParseErrorCode.CORRUPT
    assert "iter boom" not in exc.value.message
    assert "close boom" not in exc.value.message


def test_close_called_once_on_normal_path(monkeypatch: pytest.MonkeyPatch) -> None:
    import reqpilot.infrastructure.parsing.xlsx_parser as xp

    data = make_xlsx({"S": [["a"]]})
    closed: list[bool] = []
    fake_wb = _make_fake_wb(rows=[[_FakeCell("A1", "a")]], close_calls=closed)
    monkeypatch.setattr(xp, "load_workbook", lambda stream, **kw: fake_wb)
    doc = XlsxParser().parse(data)
    assert len(doc.blocks) == 1
    assert closed == [True]
