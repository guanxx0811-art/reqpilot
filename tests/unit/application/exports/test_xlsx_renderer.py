"""XLSX Renderer 单元测试。"""

from __future__ import annotations

from datetime import UTC, datetime
from io import BytesIO
from uuid import uuid4

import pytest
from openpyxl import load_workbook  # type: ignore[import-untyped]

from reqpilot.application.exports.xlsx_renderer import (
    XlsxUserStoryExportRenderer,
    _sanitize,
)
from reqpilot.domain.brainstorm.export_document import (
    UserStoryExportDocument,
    UserStoryExportItem,
    UserStoryExportSourceRef,
)
from reqpilot.domain.errors import StoryExportXlsxContentTooLongError


def _make_ref(
    field_name: str = "title",
    source_type: str = "ai_inference",
    display_label: str = "AI 生成",
    is_inference: bool = True,
) -> UserStoryExportSourceRef:
    return UserStoryExportSourceRef(
        field_name=field_name,
        source_type=source_type,
        display_label=display_label,
        locator=None,
        is_inference=is_inference,
        unavailable=False,
    )


def _make_item(
    story_number: int = 1,
    story_status: str = "draft",
    title: str = "测试故事",
    acceptance_criteria: list[str] | None = None,
    source_refs: list[UserStoryExportSourceRef] | None = None,
) -> UserStoryExportItem:
    return UserStoryExportItem(
        story_id=uuid4(),
        story_number=story_number,
        story_status=story_status,
        version_id=uuid4(),
        version_number=1,
        title=title,
        user_role="用户",
        goal="目标",
        business_value="价值",
        description="描述",
        acceptance_criteria=acceptance_criteria or ["AC1", "AC2"],
        business_rules=["BR1"],
        assumptions=[],
        dependencies=[],
        risks=[],
        priority=None,
        contains_assumptions=False,
        source_refs=source_refs or [],
    )


def _make_document(
    stories: list[UserStoryExportItem],
    session_mode: str = "project_bound",
) -> UserStoryExportDocument:
    return UserStoryExportDocument(
        export_title="ReqPilot 用户故事导出",
        session_id=uuid4(),
        session_title="测试会话",
        session_mode=session_mode,
        project_id=uuid4(),
        project_name="测试项目",
        generated_at=datetime(2026, 7, 31, 12, 0, 0, tzinfo=UTC),
        export_scope="all_adopted",
        story_count=len(stories),
        stories=stories,
    )


class TestXlsxRenderer:
    def test_three_sheets(self) -> None:
        items = [_make_item(story_number=1), _make_item(story_number=2)]
        doc = _make_document(items)
        renderer = XlsxUserStoryExportRenderer()
        result = renderer.render(doc)
        wb = load_workbook(BytesIO(result.content))
        sheet_names = wb.sheetnames
        assert "导出信息" in sheet_names
        assert "用户故事" in sheet_names
        assert "来源追溯" in sheet_names
        assert len(sheet_names) == 3

    def test_header_bold(self) -> None:
        items = [_make_item()]
        doc = _make_document(items)
        renderer = XlsxUserStoryExportRenderer()
        result = renderer.render(doc)
        wb = load_workbook(BytesIO(result.content))
        ws = wb["用户故事"]
        header_cell = ws.cell(row=1, column=1)
        assert header_cell.font.bold is True

    def test_story_count_matches(self) -> None:
        items = [_make_item(story_number=1), _make_item(story_number=2)]
        doc = _make_document(items)
        renderer = XlsxUserStoryExportRenderer()
        result = renderer.render(doc)
        wb = load_workbook(BytesIO(result.content))
        ws = wb["用户故事"]
        # row 1 = header, rows 2-3 = data
        assert ws.max_row == 3  # header + 2 stories

    def test_array_fields_newline_joined(self) -> None:
        items = [_make_item(acceptance_criteria=["条件一", "条件二"])]
        doc = _make_document(items)
        renderer = XlsxUserStoryExportRenderer()
        result = renderer.render(doc)
        wb = load_workbook(BytesIO(result.content))
        ws = wb["用户故事"]
        ac_cell = ws.cell(row=2, column=9).value  # 验收标准列
        assert ac_cell is not None
        assert "条件一" in str(ac_cell)
        assert "条件二" in str(ac_cell)
        assert "\n" in str(ac_cell)

    def test_no_formulas(self) -> None:
        items = [_make_item()]
        doc = _make_document(items)
        renderer = XlsxUserStoryExportRenderer()
        result = renderer.render(doc)
        wb = load_workbook(BytesIO(result.content))
        for ws in wb.worksheets:
            for row in ws.iter_rows():
                for cell in row:
                    assert cell.data_type != "f", f"Formula found in {ws.title}:{cell.coordinate}"

    def test_freeze_panes(self) -> None:
        items = [_make_item()]
        doc = _make_document(items)
        renderer = XlsxUserStoryExportRenderer()
        result = renderer.render(doc)
        wb = load_workbook(BytesIO(result.content))
        ws = wb["用户故事"]
        assert ws.freeze_panes is not None
        # freeze_panes should be at row 2 (cell A2 or similar)
        assert "2" in str(ws.freeze_panes)

    def test_auto_filter(self) -> None:
        items = [_make_item()]
        doc = _make_document(items)
        renderer = XlsxUserStoryExportRenderer()
        result = renderer.render(doc)
        wb = load_workbook(BytesIO(result.content))
        ws = wb["用户故事"]
        assert ws.auto_filter.ref is not None

    def test_source_refs_sheet(self) -> None:
        ref = _make_ref(field_name="title")
        items = [_make_item(source_refs=[ref])]
        doc = _make_document(items)
        renderer = XlsxUserStoryExportRenderer()
        result = renderer.render(doc)
        wb = load_workbook(BytesIO(result.content))
        ws = wb["来源追溯"]
        assert ws.max_row >= 2  # header + at least 1 ref

    def test_exploratory_session_export(self) -> None:
        items = [_make_item()]
        doc = _make_document(items, session_mode="exploratory")
        doc.project_id = None
        doc.project_name = None
        renderer = XlsxUserStoryExportRenderer()
        result = renderer.render(doc)
        wb = load_workbook(BytesIO(result.content))
        assert len(wb.sheetnames) == 3


class TestXlsxSanitize:
    def test_equal_sign_prefixed(self) -> None:
        result = _sanitize("=1+1")
        assert result == "'=1+1"

    def test_plus_sign_prefixed(self) -> None:
        result = _sanitize("+SUM(A1:A10)")
        assert result == "'+SUM(A1:A10)"

    def test_minus_sign_prefixed(self) -> None:
        result = _sanitize("-SUM(A1:A10)")
        assert result == "'-SUM(A1:A10)"

    def test_at_sign_prefixed(self) -> None:
        result = _sanitize("@SUM(A1:A10)")
        assert result == "'@SUM(A1:A10)"

    def test_normal_text_unchanged(self) -> None:
        result = _sanitize("普通文本")
        assert result == "普通文本"

    def test_empty_string(self) -> None:
        result = _sanitize("")
        assert result == ""

    def test_too_long_content(self) -> None:
        long_text = "x" * 32768
        with pytest.raises(StoryExportXlsxContentTooLongError):
            _sanitize(long_text)
