"""中文纯文本 User Story 导出 Renderer。"""

from __future__ import annotations

from reqpilot.application.exports.renderer import RenderedExport
from reqpilot.domain.brainstorm.export_document import (
    UserStoryExportDocument,
    UserStoryExportItem,
)


class TextUserStoryExportRenderer:
    """中文纯文本导出 Renderer——去除 Markdown 标记。"""

    def render(self, document: UserStoryExportDocument) -> RenderedExport:
        lines: list[str] = []
        lines.append("REQPILOT 用户故事导出")
        lines.append("=" * 40)
        lines.append("")
        lines.append("导出信息")
        lines.append("-" * 40)
        lines.append(f"会话：{document.session_display}")
        if document.project_id is not None:
            lines.append(f"项目：{document.project_display}")
        else:
            lines.append("项目：（临时会话，未绑定项目）")
        lines.append(f"导出时间：{document.generated_at.strftime('%Y-%m-%d %H:%M:%S UTC')}")
        scope_display = "已选 Story" if document.export_scope == "selected" else "全部已采用 Story"
        lines.append(f"导出范围：{scope_display}")
        lines.append(f"Story 数量：{document.story_count}")
        lines.append("")

        for item in document.stories:
            lines.extend(self._render_story(item))

        content = "\n".join(lines).encode("utf-8")
        bom = "﻿".encode()
        return RenderedExport(
            content=content,
            media_type="text/plain; charset=utf-8",
            extension=".txt",
            bom=bom,
        )

    def _render_story(self, item: UserStoryExportItem) -> list[str]:
        lines: list[str] = []
        lines.append(f"用户故事 {item.user_story_label}：{item.title}")
        lines.append("=" * 40)
        lines.append("")
        lines.append(f"状态：{item.status_display}")
        lines.append(f"采用版本：{item.version_number}")
        lines.append(f"用户角色：{item.user_role}")
        lines.append(f"目标：{item.goal}")
        lines.append(f"业务价值：{item.business_value}")
        if item.priority:
            lines.append(f"优先级：{item.priority}")
        if item.contains_assumptions:
            lines.append("包含假设：是")
        lines.append("")
        if item.description:
            lines.append("描述：")
            lines.append(item.description)
            lines.append("")
        lines.append("验收标准：")
        for i, ac in enumerate(item.acceptance_criteria, 1):
            lines.append(f"{i}. {ac}")
        lines.append("")
        if item.business_rules:
            lines.append("业务规则：")
            for br in item.business_rules:
                lines.append(f"- {br}")
            lines.append("")
        lines.append("假设：")
        if item.assumptions:
            for a in item.assumptions:
                lines.append(f"- {a}")
        else:
            lines.append("无")
        lines.append("")
        lines.append("依赖：")
        if item.dependencies:
            for d in item.dependencies:
                lines.append(f"- {d}")
        else:
            lines.append("无")
        lines.append("")
        lines.append("风险：")
        if item.risks:
            for r in item.risks:
                lines.append(f"- {r}")
        else:
            lines.append("无")
        lines.append("")
        if item.source_refs:
            lines.append("来源追溯：")
            for ref in item.source_refs:
                marker = " [AI 推断]" if ref.is_inference else ""
                lines.append(
                    f"  {ref.field_name_display}：{ref.source_type_display}{marker}"
                    f" — {ref.display_label}"
                )
            lines.append("")
        return lines
