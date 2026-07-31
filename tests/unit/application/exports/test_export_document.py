"""Export Document 模型单元测试。"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from reqpilot.domain.brainstorm.export_document import (
    UserStoryExportDocument,
    UserStoryExportItem,
    UserStoryExportSourceRef,
)


def _make_ref(
    field_name: str = "title",
    source_type: str = "user_message",
    display_label: str = "用户消息 #1",
    locator: str | None = "msg-1",
    is_inference: bool = False,
    unavailable: bool = False,
) -> UserStoryExportSourceRef:
    return UserStoryExportSourceRef(
        field_name=field_name,
        source_type=source_type,
        display_label=display_label,
        locator=locator,
        is_inference=is_inference,
        unavailable=unavailable,
    )


def _make_item(
    story_id: UUID | None = None,
    story_number: int = 1,
    story_status: str = "draft",
    version_id: UUID | None = None,
    version_number: int = 1,
    title: str = "Test Story",
    user_role: str = "用户",
    goal: str = "完成测试",
    business_value: str = "确保质量",
    refs: list[UserStoryExportSourceRef] | None = None,
) -> UserStoryExportItem:
    return UserStoryExportItem(
        story_id=story_id if story_id is not None else uuid4(),
        story_number=story_number,
        story_status=story_status,
        version_id=version_id if version_id is not None else uuid4(),
        version_number=version_number,
        title=title,
        user_role=user_role,
        goal=goal,
        business_value=business_value,
        description="测试描述",
        acceptance_criteria=["AC1"],
        business_rules=[],
        assumptions=[],
        dependencies=[],
        risks=[],
        priority=None,
        contains_assumptions=False,
        source_refs=refs or [],
    )


def _make_document(
    stories: list[UserStoryExportItem] | None = None,
    session_mode: str = "project_bound",
    project_id: UUID | None = None,
    project_name: str | None = "测试项目",
    export_scope: str = "all_adopted",
) -> UserStoryExportDocument:
    sid = uuid4()
    return UserStoryExportDocument(
        export_title="ReqPilot 用户故事导出",
        session_id=sid,
        session_title="测试会话",
        session_mode=session_mode,
        project_id=project_id if project_id is not None else uuid4(),
        project_name=project_name,
        generated_at=datetime(2026, 7, 31, 12, 0, 0, tzinfo=UTC),
        export_scope=export_scope,
        story_count=len(stories or []),
        stories=stories or [],
    )


class TestUserStoryExportItem:
    def test_status_display_draft(self) -> None:
        item = _make_item(story_status="draft")
        assert item.status_display == "草稿"

    def test_status_display_confirmed(self) -> None:
        item = _make_item(story_status="confirmed")
        assert item.status_display == "已确认"

    def test_user_story_label_single_digit(self) -> None:
        item = _make_item(story_number=5)
        assert item.user_story_label == "US-005"

    def test_user_story_label_three_digits(self) -> None:
        item = _make_item(story_number=123)
        assert item.user_story_label == "US-123"

    def test_standard_form(self) -> None:
        item = _make_item(user_role="管理员", goal="管理用户", business_value="提高效率")
        expected = "As a 管理员\nI want 管理用户\nSo that 提高效率"
        assert item.standard_form == expected


class TestUserStoryExportSourceRef:
    def test_source_type_display_user_message(self) -> None:
        ref = _make_ref(source_type="user_message")
        assert ref.source_type_display == "用户消息"

    def test_source_type_display_project_document(self) -> None:
        ref = _make_ref(source_type="project_document")
        assert ref.source_type_display == "项目文档"

    def test_source_type_display_requirement_version(self) -> None:
        ref = _make_ref(source_type="requirement_version")
        assert ref.source_type_display == "正式需求版本"

    def test_source_type_display_ai_inference(self) -> None:
        ref = _make_ref(source_type="ai_inference")
        assert ref.source_type_display == "AI 推断"

    def test_source_type_display_unknown_fallback(self) -> None:
        ref = _make_ref(source_type="custom_source")
        assert ref.source_type_display == "custom_source"

    def test_field_name_display_title(self) -> None:
        ref = _make_ref(field_name="title")
        assert ref.field_name_display == "标题"

    def test_field_name_display_acceptance_criteria(self) -> None:
        ref = _make_ref(field_name="acceptance_criteria")
        assert ref.field_name_display == "验收标准"

    def test_field_name_display_unknown_fallback(self) -> None:
        ref = _make_ref(field_name="custom_field")
        assert ref.field_name_display == "custom_field"


class TestUserStoryExportDocument:
    def test_project_display_with_name(self) -> None:
        doc = _make_document(project_name="我的项目")
        assert doc.project_display == "我的项目"

    def test_project_display_exploratory(self) -> None:
        doc = _make_document(
            session_mode="exploratory",
            project_id=None,
            project_name=None,
        )
        doc.project_id = None
        doc.project_name = None
        assert doc.project_display == "（临时会话，未绑定项目）"

    def test_project_display_no_name(self) -> None:
        doc = _make_document(project_name=None)
        assert doc.project_display == "（未命名项目）"

    def test_session_display_exploratory(self) -> None:
        doc = _make_document(session_mode="exploratory")
        assert "临时探索" in doc.session_display
        assert doc.session_title in doc.session_display

    def test_session_display_project_bound(self) -> None:
        doc = _make_document(session_mode="project_bound")
        assert doc.session_display == doc.session_title

    def test_story_count_matches_stories(self) -> None:
        items = [_make_item(story_number=1), _make_item(story_number=2)]
        doc = _make_document(stories=items)
        assert doc.story_count == 2
        assert len(doc.stories) == 2
