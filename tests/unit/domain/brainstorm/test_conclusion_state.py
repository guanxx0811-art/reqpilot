"""结构化结论状态规则单元测试。"""

from __future__ import annotations

from reqpilot.domain.brainstorm.conclusion_state import (
    can_ai_overwrite,
    can_confirm,
    can_discard,
    can_user_edit,
)
from reqpilot.domain.enums import ConclusionItemStatus


class TestCanAIOverwrite:
    def test_ai_suggested_overwritable(self) -> None:
        assert can_ai_overwrite(ConclusionItemStatus.AI_SUGGESTED) is True

    def test_confirmed_not_overwritable(self) -> None:
        assert can_ai_overwrite(ConclusionItemStatus.CONFIRMED) is False

    def test_needs_clarification_not_overwritable(self) -> None:
        assert can_ai_overwrite(ConclusionItemStatus.NEEDS_CLARIFICATION) is False


class TestCanConfirm:
    def test_ai_suggested_confirmable(self) -> None:
        assert can_confirm(ConclusionItemStatus.AI_SUGGESTED) is True

    def test_needs_clarification_confirmable(self) -> None:
        assert can_confirm(ConclusionItemStatus.NEEDS_CLARIFICATION) is True

    def test_confirmed_not_confirmable(self) -> None:
        assert can_confirm(ConclusionItemStatus.CONFIRMED) is False


class TestCanUserEdit:
    def test_all_statuses_editable(self) -> None:
        for status in ConclusionItemStatus:
            assert can_user_edit(status) is True


class TestCanDiscard:
    def test_all_statuses_discardable(self) -> None:
        for status in ConclusionItemStatus:
            assert can_discard(status) is True
