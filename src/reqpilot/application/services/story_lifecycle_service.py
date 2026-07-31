"""StoryLifecycleService——显式 adopt、confirm、discard。"""

from __future__ import annotations

from collections.abc import Callable
from uuid import UUID

from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.domain.brainstorm.story_entity import UserStory
from reqpilot.domain.brainstorm.story_state import can_confirm, can_discard
from reqpilot.domain.errors import (
    StoryAdoptedVersionRequiredError,
    StoryAlreadyConfirmedError,
    StoryDiscardedError,
    StoryNotFoundError,
    StoryVersionRowConflictError,
    StoryVersionWrongStoryError,
)


class StoryLifecycleService:
    """User Story 生命周期服务——adopt、confirm、discard。"""

    def __init__(self, uow_factory: Callable[[], UnitOfWork]) -> None:
        self._uow_factory = uow_factory

    def adopt_version(
        self,
        story_id: UUID,
        version_id: UUID,
        *,
        expected_row_version: int,
    ) -> UserStory:
        """显式采用版本——更新 UserStory.adopted_version_id。不修改 UserStoryVersion。"""
        with self._uow_factory() as uow:
            story = uow.user_stories.get_by_id(story_id)
            if story is None:
                raise StoryNotFoundError(f"UserStory {story_id} 不存在")
            if story.discarded_at is not None:
                raise StoryDiscardedError(f"UserStory {story_id} 已废弃")

            # Verify version belongs to story
            version = uow.user_story_versions.get_version_for_story(story_id, version_id)
            if version is None:
                raise StoryVersionWrongStoryError(
                    f"Version {version_id} 不属于 Story {story_id} 或不存在"
                )

            # Already adopted → no-op
            if story.adopted_version_id == version_id:
                uow.commit()
                return story

            # CAS
            if story.row_version != expected_row_version:
                raise StoryVersionRowConflictError(
                    f"Story {story_id} row_version {story.row_version} "
                    f"!= expected {expected_row_version}"
                )

            # Update story only — do not modify version
            story.adopt_version(version_id)
            updated = uow.user_stories.update(story, expected_row_version=expected_row_version)
            uow.commit()
            return updated

    def confirm_story(self, story_id: UUID, *, expected_row_version: int) -> UserStory:
        """确认 Story——需要存在 adopted version。"""
        with self._uow_factory() as uow:
            story = uow.user_stories.get_by_id(story_id)
            if story is None:
                raise StoryNotFoundError(f"UserStory {story_id} 不存在")
            if story.adopted_version_id is None:
                raise StoryAdoptedVersionRequiredError(
                    f"UserStory {story_id} 无 adopted version"
                )
            if not can_confirm(story.status, has_adopted_version=True):
                raise StoryAlreadyConfirmedError(
                    f"UserStory {story_id} 状态为 {story.status.value}，不可 confirm"
                )
            if story.row_version != expected_row_version:
                raise StoryVersionRowConflictError(
                    f"Story {story_id} row_version {story.row_version} "
                    f"!= expected {expected_row_version}"
                )

            story.confirm()
            updated = uow.user_stories.update(story, expected_row_version=expected_row_version)
            uow.commit()
            return updated

    def discard_story(self, story_id: UUID, *, expected_row_version: int) -> UserStory:
        """软废弃 Story——历史版本保留。"""
        with self._uow_factory() as uow:
            story = uow.user_stories.get_by_id(story_id)
            if story is None:
                raise StoryNotFoundError(f"UserStory {story_id} 不存在")
            if not can_discard(story.status):
                raise StoryDiscardedError(
                    f"UserStory {story_id} 状态为 {story.status.value}，不可 discard"
                )
            if story.row_version != expected_row_version:
                raise StoryVersionRowConflictError(
                    f"Story {story_id} row_version {story.row_version} "
                    f"!= expected {expected_row_version}"
                )

            story.discard()
            updated = uow.user_stories.update(story, expected_row_version=expected_row_version)
            uow.commit()
            return updated
