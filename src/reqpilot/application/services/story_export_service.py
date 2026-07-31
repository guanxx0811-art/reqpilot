"""StoryExportService——构建只读 Export Document，选择 Renderer，返回导出结果。"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID

from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.domain.brainstorm.export_document import (
    UserStoryExportDocument,
    UserStoryExportItem,
    UserStoryExportSourceRef,
)
from reqpilot.domain.brainstorm.story_entity import UserStory, UserStoryVersion
from reqpilot.domain.errors import (
    SessionNotFoundError,
    StoryExportAdoptedVersionNotFoundError,
    StoryExportAdoptedVersionRequiredError,
    StoryExportDiscardedStoryError,
    StoryExportEmptySelectionError,
    StoryExportInvalidFormatError,
    StoryExportInvalidScopeError,
    StoryExportNoStoriesError,
    StoryExportStoryNotFoundError,
    StoryExportWrongStoryVersionError,
)


class StoryExportService:
    """User Story 导出服务——构建只读 Export Document。"""

    def __init__(self, uow_factory: Callable[[], UnitOfWork]) -> None:
        self._uow_factory = uow_factory

    def build_export_document(
        self,
        session_id: UUID,
        *,
        scope: str,
        format: str,
        story_ids: list[UUID] | None = None,
    ) -> UserStoryExportDocument:
        """在一次只读事务中构建完整、脱离 ORM 的 Export Document。"""
        if format not in ("markdown", "txt", "xlsx"):
            raise StoryExportInvalidFormatError(f"不支持的导出格式: {format}")
        if scope not in ("selected", "all_adopted"):
            raise StoryExportInvalidScopeError(f"不支持的导出范围: {scope}")

        with self._uow_factory() as uow:
            # ── 全部 DB 读取在同一事务内完成 ──
            session = uow.brainstorm_sessions.get_by_id_any(session_id)
            if session is None:
                raise SessionNotFoundError(f"BrainstormSession {session_id} 不存在")

            project_name: str | None = None
            if session.project_id is not None:
                project = uow.projects.get_by_id(session.project_id)
                if project is not None:
                    project_name = project.name

            # 加载 story + adopted version + source refs（均在事务内）
            if scope == "selected":
                if not story_ids:
                    raise StoryExportEmptySelectionError("selected 模式需要指定 story_ids")
                rows = self._load_selected_stories(uow, session_id, story_ids)
            else:
                rows = self._load_all_adopted_stories(uow, session_id)

            # 在事务内构建完整 Export Document——脱离 ORM Session
            export_items: list[UserStoryExportItem] = []
            for story, version, refs in rows:
                item = UserStoryExportItem(
                    story_id=story.id,
                    story_number=story.story_number,
                    story_status=story.status.value,
                    version_id=version.id,
                    version_number=version.version_number,
                    title=version.title,
                    user_role=version.user_role,
                    goal=version.goal,
                    business_value=version.business_value,
                    description=version.description,
                    acceptance_criteria=version.acceptance_criteria,
                    business_rules=version.business_rules,
                    assumptions=version.assumptions,
                    dependencies=version.dependencies,
                    risks=version.risks,
                    priority=version.priority,
                    contains_assumptions=story.contains_assumptions,
                    source_refs=refs,
                )
                export_items.append(item)

            document = UserStoryExportDocument(
                export_title="ReqPilot 用户故事导出",
                session_id=session.id,
                session_title=session.title or "（未命名会话）",
                session_mode=session.mode.value,
                project_id=session.project_id,
                project_name=project_name,
                generated_at=datetime.now(UTC),
                export_scope=scope,
                story_count=len(export_items),
                stories=export_items,
            )
            # 事务在此退出，document 包含的全部是普通 Python 值
            return document

        # 事务外：调用方将 document 传递给 Renderer
        # Renderer 不访问 repository、不持有 ORM entity

    def _load_selected_stories(
        self, uow: UnitOfWork, session_id: UUID, story_ids: list[UUID]
    ) -> list[tuple[UserStory, UserStoryVersion, list[UserStoryExportSourceRef]]]:
        """加载选定的 Story + adopted version + source refs（均在事务内）。"""
        deduped = list(dict.fromkeys(story_ids))
        result: list[tuple[UserStory, UserStoryVersion, list[UserStoryExportSourceRef]]] = []
        for sid in deduped:
            story = uow.user_stories.get_by_id(sid)
            if story is None or story.session_id != session_id:
                raise StoryExportStoryNotFoundError(
                    f"Story {sid} 不存在或不属于 Session {session_id}"
                )
            if story.discarded_at is not None:
                raise StoryExportDiscardedStoryError(f"Story {sid} 已废弃")
            if story.adopted_version_id is None:
                raise StoryExportAdoptedVersionRequiredError(f"Story {sid} 没有 adopted version")
            version = uow.user_story_versions.get_version_for_story(sid, story.adopted_version_id)
            if version is None:
                raise StoryExportAdoptedVersionNotFoundError(
                    f"Story {sid} 的 adopted version {story.adopted_version_id} 不存在"
                )
            if version.story_id != sid:
                raise StoryExportWrongStoryVersionError(f"Version {version.id} 不属于 Story {sid}")
            # 在事务内加载 source refs，立即物化为导出模型
            refs = self._build_source_refs(uow, version.id)
            result.append((story, version, refs))
        # 稳定排序：按 story_number ASC，story_id 兜底
        result.sort(key=lambda x: (x[0].story_number, x[0].id))
        return result

    def _load_all_adopted_stories(
        self, uow: UnitOfWork, session_id: UUID
    ) -> list[tuple[UserStory, UserStoryVersion, list[UserStoryExportSourceRef]]]:
        """加载所有活动 Story + adopted version + source refs（均在事务内）。"""
        active = uow.user_stories.list_by_session(session_id, include_discarded=False)
        if not active:
            raise StoryExportNoStoriesError(f"Session {session_id} 没有可导出的 Story")

        unadopted_ids: list[str] = []
        result: list[tuple[UserStory, UserStoryVersion, list[UserStoryExportSourceRef]]] = []
        for story in active:
            if story.adopted_version_id is None:
                unadopted_ids.append(str(story.id))
                continue
            version = uow.user_story_versions.get_version_for_story(
                story.id, story.adopted_version_id
            )
            if version is None:
                raise StoryExportAdoptedVersionNotFoundError(
                    f"Story {story.id} adopted version {story.adopted_version_id} 不存在"
                )
            # 在事务内加载 source refs，立即物化为导出模型
            refs = self._build_source_refs(uow, version.id)
            result.append((story, version, refs))

        if unadopted_ids:
            raise StoryExportAdoptedVersionRequiredError(
                f"以下 Story 尚未采用版本，无法完整导出: {', '.join(unadopted_ids)}"
            )

        result.sort(key=lambda x: (x[0].story_number, x[0].id))
        return result

    def _build_source_refs(
        self, uow: UnitOfWork, version_id: UUID
    ) -> list[UserStoryExportSourceRef]:
        """在事务内将 ORM SourceRef 转换为脱离 Session 的导出模型。"""
        refs = uow.user_story_source_refs.list_by_version(version_id)
        return [
            UserStoryExportSourceRef(
                field_name=r.field_name,
                source_type=r.source_type,
                display_label=r.display_label or "（未命名来源）",
                locator=r.locator,
                is_inference=r.is_inference,
                unavailable=False,
            )
            for r in refs
        ]
