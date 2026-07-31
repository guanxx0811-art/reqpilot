"""中文 XLSX User Story 导出 Renderer——使用 openpyxl。"""

from __future__ import annotations

from io import BytesIO
from typing import Any

from openpyxl import Workbook  # type: ignore[import-untyped]
from openpyxl.styles import Alignment, Font  # type: ignore[import-untyped]
from openpyxl.utils import get_column_letter  # type: ignore[import-untyped]

from reqpilot.application.exports.renderer import RenderedExport
from reqpilot.domain.brainstorm.export_document import (
    UserStoryExportDocument,
)
from reqpilot.domain.errors import StoryExportXlsxContentTooLongError

# Excel 单元格最大字符数
_MAX_CELL_CHARS = 32767
# 固定列宽
_COL_WIDTHS_INFO = [28, 60]
_COL_WIDTHS_STORIES = [
    10,
    38,
    10,
    30,
    16,
    16,
    20,
    40,
    40,
    30,
    30,
    30,
    30,
    12,
    12,
    14,
    38,
]
_COL_WIDTHS_REFS = [10, 38, 12, 14, 14, 30, 30, 14, 14]

_INFO_HEADERS = ["项目", "值"]
_STORY_HEADERS = [
    "Story 编号",
    "Story ID",
    "Story 状态",
    "标题",
    "用户角色",
    "目标",
    "业务价值",
    "描述",
    "验收标准",
    "业务规则",
    "假设",
    "依赖",
    "风险",
    "优先级",
    "是否包含假设",
    "采用版本号",
    "采用版本 ID",
]
_REF_HEADERS = [
    "Story 编号",
    "Story ID",
    "版本号",
    "字段",
    "来源类型",
    "来源名称",
    "定位信息",
    "是否 AI 推断",
    "来源不可用",
]


class XlsxUserStoryExportRenderer:
    """中文 XLSX 导出 Renderer——三个 Sheet。"""

    def render(self, document: UserStoryExportDocument) -> RenderedExport:
        wb = Workbook()
        # Sheet 1: 导出信息
        ws_info = wb.active
        if ws_info is not None:
            ws_info.title = "导出信息"
            self._render_info_sheet(ws_info, document)

        # Sheet 2: 用户故事
        ws_stories = wb.create_sheet("用户故事")
        self._render_stories_sheet(ws_stories, document)

        # Sheet 3: 来源追溯
        ws_refs = wb.create_sheet("来源追溯")
        self._render_refs_sheet(ws_refs, document)

        buf = BytesIO()
        wb.save(buf)
        return RenderedExport(
            content=buf.getvalue(),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            extension=".xlsx",
        )

    def _render_info_sheet(self, ws: Any, document: UserStoryExportDocument) -> None:
        ws.append(_INFO_HEADERS)
        _set_header_style(ws)
        rows = [
            ("导出标题", document.export_title),
            ("会话 ID", str(document.session_id)),
            ("会话名称", document.session_title),
            (
                "会话类型",
                "临时探索" if document.session_mode == "exploratory" else "项目会话",
            ),
            ("项目 ID", str(document.project_id) if document.project_id else "（无）"),
            ("项目名称", document.project_display),
            (
                "导出时间",
                document.generated_at.strftime("%Y-%m-%d %H:%M:%S UTC"),
            ),
            (
                "导出范围",
                "已选 Story" if document.export_scope == "selected" else "全部已采用 Story",
            ),
            ("Story 数量", str(document.story_count)),
        ]
        for row in rows:
            ws.append([_sanitize(r) for r in row])
        ws.column_dimensions[get_column_letter(1)].width = _COL_WIDTHS_INFO[0]
        ws.column_dimensions[get_column_letter(2)].width = _COL_WIDTHS_INFO[1]

    def _render_stories_sheet(self, ws: Any, document: UserStoryExportDocument) -> None:
        ws.append(_STORY_HEADERS)
        _set_header_style(ws)
        for i, item in enumerate(document.stories):
            row = [
                item.user_story_label,
                str(item.story_id),
                item.status_display,
                item.title,
                item.user_role,
                item.goal,
                item.business_value,
                item.description or "",
                _join_array(item.acceptance_criteria),
                _join_array(item.business_rules),
                _join_array(item.assumptions) or "无",
                _join_array(item.dependencies) or "无",
                _join_array(item.risks) or "无",
                item.priority or "",
                "是" if item.contains_assumptions else "否",
                str(item.version_number),
                str(item.version_id),
            ]
            ws.append([_sanitize(c) for c in row])
            # 自动换行
            for col_idx in range(1, len(row) + 1):
                ws.cell(row=i + 2, column=col_idx).alignment = Alignment(
                    wrap_text=True, vertical="top"
                )
        for j, w in enumerate(_COL_WIDTHS_STORIES, 1):
            ws.column_dimensions[get_column_letter(j)].width = w
        ws.freeze_panes = ws.cell(row=2, column=1)
        ws.auto_filter.ref = ws.dimensions

    def _render_refs_sheet(self, ws: Any, document: UserStoryExportDocument) -> None:
        ws.append(_REF_HEADERS)
        _set_header_style(ws)
        row_idx = 2
        for item in document.stories:
            if not item.source_refs:
                continue
            for ref in item.source_refs:
                row = [
                    item.user_story_label,
                    str(item.story_id),
                    str(item.version_number),
                    ref.field_name_display,
                    ref.source_type_display,
                    ref.display_label,
                    ref.locator or "",
                    "是" if ref.is_inference else "否",
                    "是" if ref.unavailable else "否",
                ]
                ws.append([_sanitize(c) for c in row])
                for col_idx in range(1, len(row) + 1):
                    ws.cell(row=row_idx, column=col_idx).alignment = Alignment(
                        wrap_text=True, vertical="top"
                    )
                row_idx += 1
        for j, w in enumerate(_COL_WIDTHS_REFS, 1):
            ws.column_dimensions[get_column_letter(j)].width = w
        ws.freeze_panes = ws.cell(row=2, column=1)
        ws.auto_filter.ref = ws.dimensions


def _sanitize(text: str) -> str:
    """XLSX 公式注入防护——确保文本不会被解释为公式。"""
    if not text:
        return ""
    # 超过单元格最大限制
    if len(text) > _MAX_CELL_CHARS:
        raise StoryExportXlsxContentTooLongError(
            f"文本长度 {len(text)} 超过 XLSX 单元格限制 {_MAX_CELL_CHARS}"
        )
    # 以 = + - @ 开头的前缀一个单引号，强制纯文本
    if text and text[0] in ("=", "+", "-", "@"):
        return "'" + text
    return text


def _join_array(items: list[str]) -> str:
    """将字符串数组转为单元格内换行的文本。"""
    if not items:
        return ""
    return "\n".join(f"{i}. {item}" for i, item in enumerate(items, 1))


def _set_header_style(ws: Any) -> None:
    """设置 Header 行加粗。"""
    for cell in ws[1]:
        cell.font = Font(bold=True)
