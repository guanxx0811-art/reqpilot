"""Markdown Renderer 单元测试。"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from reqpilot.application.exports.markdown_renderer import MarkdownUserStoryExportRenderer
from reqpilot.domain.brainstorm.export_document import (
    UserStoryExportDocument,
    UserStoryExportItem,
    UserStoryExportSourceRef,
)


def _make_item(
    story_number: int = 1,
    story_status: str = "draft",
    title: str = "测试故事",
    user_role: str = "用户",
    goal: str = "目标",
    business_value: str = "价值",
    description: str = "描述文字",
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
        user_role=user_role,
        goal=goal,
        business_value=business_value,
        description=description,
        acceptance_criteria=acceptance_criteria or ["AC1"],
        business_rules=[],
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


class TestMarkdownRenderer:
    def test_single_story_basic_fields(self) -> None:
        item = _make_item(title="登录功能")
        doc = _make_document([item])
        renderer = MarkdownUserStoryExportRenderer()
        result = renderer.render(doc)
        content = result.content.decode("utf-8")
        assert "登录功能" in content
        assert "用户角色" in content
        assert "目标" in content
        assert "业务价值" in content

    def test_multiple_stories_all_present(self) -> None:
        items = [
            _make_item(story_number=1, title="故事A"),
            _make_item(story_number=2, title="故事B"),
        ]
        doc = _make_document(items)
        renderer = MarkdownUserStoryExportRenderer()
        result = renderer.render(doc)
        content = result.content.decode("utf-8")
        assert "故事A" in content
        assert "故事B" in content
        # 按 story_number 升序
        pos_a = content.index("故事A")
        pos_b = content.index("故事B")
        assert pos_a < pos_b

    def test_acceptance_criteria_ordered_list(self) -> None:
        item = _make_item(acceptance_criteria=["条件一", "条件二"])
        doc = _make_document([item])
        renderer = MarkdownUserStoryExportRenderer()
        result = renderer.render(doc)
        content = result.content.decode("utf-8")
        assert "1. 条件一" in content
        assert "2. 条件二" in content

    def test_empty_fields_show_none(self) -> None:
        item = _make_item()
        doc = _make_document([item])
        renderer = MarkdownUserStoryExportRenderer()
        result = renderer.render(doc)
        content = result.content.decode("utf-8")
        assert "无" in content

    def test_source_refs_with_ai_inference_marker(self) -> None:
        ref = UserStoryExportSourceRef(
            field_name="title",
            source_type="ai_inference",
            display_label="AI 生成",
            locator=None,
            is_inference=True,
            unavailable=False,
        )
        item = _make_item(source_refs=[ref])
        doc = _make_document([item])
        renderer = MarkdownUserStoryExportRenderer()
        result = renderer.render(doc)
        content = result.content.decode("utf-8")
        assert "🤖" in content
        assert "AI 推断" in content

    def test_export_info_section(self) -> None:
        item = _make_item()
        doc = _make_document([item])
        renderer = MarkdownUserStoryExportRenderer()
        result = renderer.render(doc)
        content = result.content.decode("utf-8")
        assert "导出信息" in content
        assert "测试会话" in content
        assert "测试项目" in content
        assert "2026-07-31" in content

    def test_content_is_utf8_bytes(self) -> None:
        item = _make_item(title="中文标题")
        doc = _make_document([item])
        renderer = MarkdownUserStoryExportRenderer()
        result = renderer.render(doc)
        assert isinstance(result.content, bytes)
        result.content.decode("utf-8")  # 不抛异常

    def test_media_type_correct(self) -> None:
        item = _make_item()
        doc = _make_document([item])
        renderer = MarkdownUserStoryExportRenderer()
        result = renderer.render(doc)
        assert result.media_type == "text/markdown; charset=utf-8"
        assert result.extension == ".md"

    def test_story_status_displayed(self) -> None:
        item = _make_item(story_status="draft")
        doc = _make_document([item])
        renderer = MarkdownUserStoryExportRenderer()
        result = renderer.render(doc)
        content = result.content.decode("utf-8")
        assert "草稿" in content

    def test_markdown_escape_title_hash(self) -> None:
        item = _make_item(title="# 危险标题")
        doc = _make_document([item])
        renderer = MarkdownUserStoryExportRenderer()
        result = renderer.render(doc)
        content = result.content.decode("utf-8")
        assert "&#35;" in content
