"""TXT Renderer 单元测试。"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from reqpilot.application.exports.text_renderer import TextUserStoryExportRenderer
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


class TestTextRenderer:
    def test_single_story_plain_text_fields(self) -> None:
        item = _make_item(title="登录功能", user_role="管理员")
        doc = _make_document([item])
        renderer = TextUserStoryExportRenderer()
        result = renderer.render(doc)
        content = result.content.decode("utf-8")
        assert "登录功能" in content
        assert "管理员" in content
        assert "用户角色" in content

    def test_multiple_stories_all_present(self) -> None:
        items = [
            _make_item(story_number=1, title="故事A"),
            _make_item(story_number=2, title="故事B"),
        ]
        doc = _make_document(items)
        renderer = TextUserStoryExportRenderer()
        result = renderer.render(doc)
        content = result.content.decode("utf-8")
        assert "故事A" in content
        assert "故事B" in content

    def test_no_markdown_formatting(self) -> None:
        item = _make_item(title="测试")
        doc = _make_document([item])
        renderer = TextUserStoryExportRenderer()
        result = renderer.render(doc)
        content = result.content.decode("utf-8")
        assert "**" not in content
        assert content.count("#") <= 20  # 可能有少量 # 用于分隔线等

    def test_empty_fields_show_none(self) -> None:
        item = _make_item()
        doc = _make_document([item])
        renderer = TextUserStoryExportRenderer()
        result = renderer.render(doc)
        content = result.content.decode("utf-8")
        assert "无" in content

    def test_utf8_bom_present(self) -> None:
        item = _make_item()
        doc = _make_document([item])
        renderer = TextUserStoryExportRenderer()
        result = renderer.render(doc)
        assert result.bom is not None
        # BOM should be UTF-8 BOM bytes
        assert result.bom == "﻿".encode()

    def test_media_type_correct(self) -> None:
        item = _make_item()
        doc = _make_document([item])
        renderer = TextUserStoryExportRenderer()
        result = renderer.render(doc)
        assert result.media_type == "text/plain; charset=utf-8"
        assert result.extension == ".txt"

    def test_content_is_utf8_bytes(self) -> None:
        item = _make_item(title="中文标题")
        doc = _make_document([item])
        renderer = TextUserStoryExportRenderer()
        result = renderer.render(doc)
        assert isinstance(result.content, bytes)
        result.content.decode("utf-8")

    def test_source_refs_display(self) -> None:
        ref = UserStoryExportSourceRef(
            field_name="user_role",
            source_type="user_message",
            display_label="用户消息 #1",
            locator="msg-1",
            is_inference=False,
            unavailable=False,
        )
        item = _make_item(source_refs=[ref])
        doc = _make_document([item])
        renderer = TextUserStoryExportRenderer()
        result = renderer.render(doc)
        content = result.content.decode("utf-8")
        assert "用户角色" in content
        assert "用户消息" in content

    def test_ai_inference_marker_in_text(self) -> None:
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
        renderer = TextUserStoryExportRenderer()
        result = renderer.render(doc)
        content = result.content.decode("utf-8")
        assert "[AI 推断]" in content
