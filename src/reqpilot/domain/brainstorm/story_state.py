"""User Story 领域状态规则——纯函数。"""

from __future__ import annotations

from uuid import UUID

from reqpilot.domain.enums import StoryStatus


def can_confirm(story_status: StoryStatus, has_adopted_version: bool) -> bool:
    """是否可以 confirm？draft + 有 adopted version → True。"""
    return story_status == StoryStatus.DRAFT and has_adopted_version


def can_discard(story_status: StoryStatus) -> bool:
    """是否可以 discard？draft 或 confirmed → True。discarded → False。"""
    return story_status in (StoryStatus.DRAFT, StoryStatus.CONFIRMED)


def can_create_new_version(story_status: StoryStatus) -> bool:
    """是否可以为 Story 创建新版本？非 discarded → True。"""
    return story_status != StoryStatus.DISCARDED


def is_version_adopted(version_id: UUID, story_adopted_version_id: UUID | None) -> bool:
    """版本是否为当前 adopted version？通过 version.id == story.adopted_version_id 派生。"""
    return story_adopted_version_id is not None and version_id == story_adopted_version_id


def is_version_readonly() -> bool:
    """版本是否为只读？所有版本一旦创建即不可修改——永远返回 True。"""
    return True
