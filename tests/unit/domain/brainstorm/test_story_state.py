"""User Story state rules 单元测试。"""

from __future__ import annotations

from uuid import uuid4

from reqpilot.domain.brainstorm.story_state import (
    can_confirm,
    can_create_new_version,
    can_discard,
    is_version_adopted,
    is_version_readonly,
)
from reqpilot.domain.enums import StoryStatus


class TestCanConfirm:
    def test_draft_with_adopted(self) -> None:
        assert can_confirm(StoryStatus.DRAFT, has_adopted_version=True) is True

    def test_draft_without_adopted(self) -> None:
        assert can_confirm(StoryStatus.DRAFT, has_adopted_version=False) is False

    def test_confirmed(self) -> None:
        assert can_confirm(StoryStatus.CONFIRMED, has_adopted_version=True) is False


class TestCanDiscard:
    def test_draft(self) -> None:
        assert can_discard(StoryStatus.DRAFT) is True

    def test_confirmed(self) -> None:
        assert can_discard(StoryStatus.CONFIRMED) is True

    def test_discarded(self) -> None:
        assert can_discard(StoryStatus.DISCARDED) is False


class TestCanCreateNewVersion:
    def test_draft(self) -> None:
        assert can_create_new_version(StoryStatus.DRAFT) is True

    def test_confirmed(self) -> None:
        assert can_create_new_version(StoryStatus.CONFIRMED) is True

    def test_discarded(self) -> None:
        assert can_create_new_version(StoryStatus.DISCARDED) is False


class TestIsVersionAdopted:
    def test_matching_version(self) -> None:
        vid = uuid4()
        assert is_version_adopted(vid, vid) is True

    def test_non_matching_version(self) -> None:
        assert is_version_adopted(uuid4(), uuid4()) is False

    def test_no_adopted_version(self) -> None:
        assert is_version_adopted(uuid4(), None) is False


class TestIsVersionReadonly:
    def test_always_readonly(self) -> None:
        assert is_version_readonly() is True
