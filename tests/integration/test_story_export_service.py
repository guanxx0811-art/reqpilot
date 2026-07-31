"""StoryExportService 集成测试——真实 PostgreSQL。"""

from __future__ import annotations

from collections.abc import Callable
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session, sessionmaker

from reqpilot.application.services.story_export_service import StoryExportService
from reqpilot.domain.brainstorm.entity import BrainstormSession
from reqpilot.domain.brainstorm.story_entity import (
    UserStory,
    UserStorySourceRef,
    UserStoryVersion,
)
from reqpilot.domain.enums import (
    BrainstormSessionMode,
    StoryChangeSource,
    StoryStatus,
)
from reqpilot.domain.errors import (
    SessionNotFoundError,
    StoryExportAdoptedVersionRequiredError,
    StoryExportDiscardedStoryError,
    StoryExportEmptySelectionError,
    StoryExportInvalidFormatError,
    StoryExportInvalidScopeError,
    StoryExportNoStoriesError,
    StoryExportStoryNotFoundError,
)
from reqpilot.infrastructure.database.repositories.brainstorm_session_repository import (
    SqlAlchemyBrainstormSessionRepository,
)
from reqpilot.infrastructure.database.repositories.user_story_repository import (
    SqlAlchemyUserStoryRepository,
)
from reqpilot.infrastructure.database.repositories.user_story_source_ref_repository import (
    SqlAlchemyUserStorySourceRefRepository,
)
from reqpilot.infrastructure.database.repositories.user_story_version_repository import (
    SqlAlchemyUserStoryVersionRepository,
)
from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork


def _make_session(db_session: object) -> BrainstormSession:
    repo = SqlAlchemyBrainstormSessionRepository(db_session)  # type: ignore[arg-type]
    return repo.create(BrainstormSession(title="导出测试会话"))


def _make_exploratory_session(db_session: object) -> BrainstormSession:
    repo = SqlAlchemyBrainstormSessionRepository(db_session)  # type: ignore[arg-type]
    return repo.create(
        BrainstormSession(title="临时探索会话", mode=BrainstormSessionMode.EXPLORATORY)
    )


def _make_story(
    db_session: object,
    session: BrainstormSession,
    story_number: int,
    status: str = "draft",
) -> UserStory:
    story_repo = SqlAlchemyUserStoryRepository(db_session)  # type: ignore[arg-type]
    return story_repo.create(
        UserStory(
            session_id=session.id,
            origin_batch_id=None,
            story_number=story_number,
            status=StoryStatus(status),
        )
    )


def _make_version(
    db_session: object,
    story: UserStory,
    version_number: int = 1,
    title: str = "测试故事",
) -> UserStoryVersion:
    version_repo = SqlAlchemyUserStoryVersionRepository(db_session)  # type: ignore[arg-type]
    return version_repo.create(
        UserStoryVersion(
            story_id=story.id,
            version_number=version_number,
            title=title,
            user_role="用户",
            goal="目标",
            business_value="价值",
            acceptance_criteria=["AC1"],
            change_source=StoryChangeSource.AI_GENERATION,
        )
    )


def _make_source_ref(
    db_session: object, version: UserStoryVersion, field_name: str = "title"
) -> None:
    ref_repo = SqlAlchemyUserStorySourceRefRepository(db_session)  # type: ignore[arg-type]
    ref_repo.create_batch(
        [
            UserStorySourceRef(
                story_version_id=version.id,
                field_name=field_name,
                source_type="ai_inference",
                source_id=uuid4(),
                display_label="AI 生成",
                is_inference=True,
            )
        ]
    )


def _adopt_story(db_session: object, story: UserStory, version: UserStoryVersion) -> UserStory:
    story_repo = SqlAlchemyUserStoryRepository(db_session)  # type: ignore[arg-type]
    story.adopt_version(version.id)
    return story_repo.update(story)


def _make_uow_factory(db_session: object) -> Callable[[], SqlAlchemyUnitOfWork]:
    """构造 UoW factory——绑定 db_session 的连接。"""
    bind = db_session.get_bind()  # type: ignore[attr-defined]
    factory = sessionmaker(
        bind=bind,
        class_=Session,
        future=True,
        join_transaction_mode="create_savepoint",
    )
    return lambda: SqlAlchemyUnitOfWork(factory)


# ── scope / format validation ──


def test_invalid_format(db_session: object) -> None:
    svc = StoryExportService(_make_uow_factory(db_session))
    with pytest.raises(StoryExportInvalidFormatError):
        svc.build_export_document(uuid4(), scope="all_adopted", format="pdf")


def test_invalid_scope(db_session: object) -> None:
    svc = StoryExportService(_make_uow_factory(db_session))
    with pytest.raises(StoryExportInvalidScopeError):
        svc.build_export_document(uuid4(), scope="invalid", format="markdown")


# ── session not found ──


def test_session_not_found(db_session: object) -> None:
    svc = StoryExportService(_make_uow_factory(db_session))
    with pytest.raises(SessionNotFoundError):
        svc.build_export_document(uuid4(), scope="all_adopted", format="markdown")


# ── selected scope ──


def test_selected_empty_story_ids(db_session: object) -> None:
    session = _make_session(db_session)
    svc = StoryExportService(_make_uow_factory(db_session))
    with pytest.raises(StoryExportEmptySelectionError):
        svc.build_export_document(session.id, scope="selected", format="markdown", story_ids=[])


def test_selected_story_not_found(db_session: object) -> None:
    session = _make_session(db_session)
    svc = StoryExportService(_make_uow_factory(db_session))
    with pytest.raises(StoryExportStoryNotFoundError):
        svc.build_export_document(
            session.id, scope="selected", format="markdown", story_ids=[uuid4()]
        )


def test_selected_story_cross_session(db_session: object) -> None:
    session_a = _make_session(db_session)
    session_b = _make_session(db_session)
    story = _make_story(db_session, session_b, story_number=1)
    version = _make_version(db_session, story)
    _adopt_story(db_session, story, version)
    svc = StoryExportService(_make_uow_factory(db_session))
    with pytest.raises(StoryExportStoryNotFoundError):
        svc.build_export_document(
            session_a.id, scope="selected", format="markdown", story_ids=[story.id]
        )


def test_selected_discarded_story(db_session: object) -> None:
    session = _make_session(db_session)
    story = _make_story(db_session, session, story_number=1)
    story.discard()
    SqlAlchemyUserStoryRepository(db_session).update(story)  # type: ignore[arg-type]
    svc = StoryExportService(_make_uow_factory(db_session))
    with pytest.raises(StoryExportDiscardedStoryError):
        svc.build_export_document(
            session.id, scope="selected", format="markdown", story_ids=[story.id]
        )


def test_selected_no_adopted_version(db_session: object) -> None:
    session = _make_session(db_session)
    story = _make_story(db_session, session, story_number=1)
    svc = StoryExportService(_make_uow_factory(db_session))
    with pytest.raises(StoryExportAdoptedVersionRequiredError):
        svc.build_export_document(
            session.id, scope="selected", format="markdown", story_ids=[story.id]
        )


def test_selected_two_stories(db_session: object) -> None:
    session = _make_session(db_session)
    s1 = _make_story(db_session, session, story_number=2)
    v1 = _make_version(db_session, s1, title="故事A")
    _make_source_ref(db_session, v1)
    _adopt_story(db_session, s1, v1)

    s2 = _make_story(db_session, session, story_number=1)
    v2 = _make_version(db_session, s2, title="故事B")
    _make_source_ref(db_session, v2)
    _adopt_story(db_session, s2, v2)

    svc = StoryExportService(_make_uow_factory(db_session))
    doc = svc.build_export_document(
        session.id,
        scope="selected",
        format="markdown",
        story_ids=[s1.id, s2.id],
    )
    assert doc.story_count == 2
    assert len(doc.stories) == 2
    # 稳定排序：按 story_number ASC
    assert doc.stories[0].story_number == 1
    assert doc.stories[0].title == "故事B"
    assert doc.stories[1].story_number == 2
    assert doc.stories[1].title == "故事A"
    # source refs 已物化
    assert len(doc.stories[0].source_refs) == 1
    assert doc.stories[0].source_refs[0].is_inference is True
    assert doc.stories[0].source_refs[0].source_type_display == "AI 推断"


def test_selected_adopted_version_not_latest(db_session: object) -> None:
    """验证导出的是 adopted version 而不是 latest version。"""
    session = _make_session(db_session)
    story = _make_story(db_session, session, story_number=1)
    v1 = _make_version(db_session, story, version_number=1, title="版本1")
    _adopt_story(db_session, story, v1)
    # 创建未采用的 v2（作为 latest）
    _make_version(db_session, story, version_number=2, title="版本2（未采用）")

    svc = StoryExportService(_make_uow_factory(db_session))
    doc = svc.build_export_document(
        session.id, scope="selected", format="markdown", story_ids=[story.id]
    )
    assert doc.stories[0].title == "版本1"
    assert doc.stories[0].version_number == 1


def test_selected_export_no_side_effects(db_session: object) -> None:
    """导出前后 story row_version 和 adopted_version_id 不变。"""
    session = _make_session(db_session)
    story = _make_story(db_session, session, story_number=1)
    version = _make_version(db_session, story)
    adopted = _adopt_story(db_session, story, version)
    orig_row = adopted.row_version
    orig_avid = adopted.adopted_version_id

    svc = StoryExportService(_make_uow_factory(db_session))
    svc.build_export_document(session.id, scope="selected", format="markdown", story_ids=[story.id])

    story_repo = SqlAlchemyUserStoryRepository(db_session)  # type: ignore[arg-type]
    after = story_repo.get_by_id(story.id)
    assert after is not None
    assert after.row_version == orig_row
    assert after.adopted_version_id == orig_avid


# ── all_adopted scope ──


def test_all_adopted_no_stories(db_session: object) -> None:
    session = _make_session(db_session)
    svc = StoryExportService(_make_uow_factory(db_session))
    with pytest.raises(StoryExportNoStoriesError):
        svc.build_export_document(session.id, scope="all_adopted", format="markdown")


def test_all_adopted_some_unadopted(db_session: object) -> None:
    session = _make_session(db_session)
    s1 = _make_story(db_session, session, story_number=1)
    v1 = _make_version(db_session, s1)
    _adopt_story(db_session, s1, v1)
    # s2 无 adopted version
    s2 = _make_story(db_session, session, story_number=2)

    svc = StoryExportService(_make_uow_factory(db_session))
    with pytest.raises(StoryExportAdoptedVersionRequiredError) as exc_info:
        svc.build_export_document(session.id, scope="all_adopted", format="markdown")
    # 错误消息包含未采用 Story ID
    assert str(s2.id) in str(exc_info.value)


def test_all_adopted_all_have_versions(db_session: object) -> None:
    session = _make_session(db_session)
    s1 = _make_story(db_session, session, story_number=1)
    v1 = _make_version(db_session, s1, title="故事1")
    _adopt_story(db_session, s1, v1)
    s2 = _make_story(db_session, session, story_number=2)
    v2 = _make_version(db_session, s2, title="故事2")
    _adopt_story(db_session, s2, v2)

    svc = StoryExportService(_make_uow_factory(db_session))
    doc = svc.build_export_document(session.id, scope="all_adopted", format="markdown")
    assert doc.story_count == 2
    assert doc.export_scope == "all_adopted"


def test_all_adopted_respects_include_discarded(db_session: object) -> None:
    """all_adopted 不包含已废弃 story。"""
    session = _make_session(db_session)
    s1 = _make_story(db_session, session, story_number=1)
    v1 = _make_version(db_session, s1)
    _adopt_story(db_session, s1, v1)
    # 废弃 story
    s2 = _make_story(db_session, session, story_number=2)
    s2.discard()
    SqlAlchemyUserStoryRepository(db_session).update(s2)  # type: ignore[arg-type]

    svc = StoryExportService(_make_uow_factory(db_session))
    doc = svc.build_export_document(session.id, scope="all_adopted", format="markdown")
    assert doc.story_count == 1


# ── exploratory session ──


def test_exploratory_session_export(db_session: object) -> None:
    session = _make_exploratory_session(db_session)
    story = _make_story(db_session, session, story_number=1)
    version = _make_version(db_session, story)
    _adopt_story(db_session, story, version)

    svc = StoryExportService(_make_uow_factory(db_session))
    doc = svc.build_export_document(
        session.id, scope="selected", format="markdown", story_ids=[story.id]
    )
    assert doc.session_mode == "exploratory"
    assert doc.project_id is None
    assert doc.project_display == "（临时会话，未绑定项目）"


# ── UoW 事务边界 ──


def test_document_contains_no_orm_entities(db_session: object) -> None:
    """ExportDocument 中的 item 不包含 ORM entity。"""
    session = _make_session(db_session)
    story = _make_story(db_session, session, story_number=1)
    version = _make_version(db_session, story)
    _adopt_story(db_session, story, version)

    svc = StoryExportService(_make_uow_factory(db_session))
    doc = svc.build_export_document(
        session.id, scope="selected", format="markdown", story_ids=[story.id]
    )
    item = doc.stories[0]
    assert isinstance(item.title, str)
    assert isinstance(item.story_number, int)
    assert isinstance(item.user_story_label, str)
    # 不是 ORM entity
    assert not hasattr(item, "_sa_instance_state")


def test_renderer_works_after_uow_closed(db_session: object) -> None:
    """UoW 关闭后 Renderer 仍可渲染 ExportDocument。"""
    session = _make_session(db_session)
    story = _make_story(db_session, session, story_number=1)
    version = _make_version(db_session, story)
    _adopt_story(db_session, story, version)

    svc = StoryExportService(_make_uow_factory(db_session))
    doc = svc.build_export_document(
        session.id, scope="selected", format="markdown", story_ids=[story.id]
    )
    # UoW 已退出——验证 document 可独立使用
    assert doc.stories[0].title == "测试故事"
    assert doc.stories[0].user_story_label == "US-001"
    assert doc.stories[0].status_display in ("草稿", "已确认")
