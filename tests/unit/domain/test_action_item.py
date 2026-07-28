"""ActionItem 领域实体测试。"""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from reqpilot.domain.action_items.entity import ActionItem
from reqpilot.domain.enums import ActionItemStatus


class TestActionItemConstruction:
    def test_minimal_with_issue_source(self) -> None:
        ai = ActionItem(
            project_id=uuid4(),
            review_run_id=uuid4(),
            origin_key="ai:test:001",
            description="更新认证模块以消除版本冲突。",
            source_issue_id=uuid4(),
        )
        assert ai.status is ActionItemStatus.OPEN
        assert ai.source_issue_id is not None
        assert ai.source_analysis_decision_id is None
        assert isinstance(ai.id, UUID)

    def test_minimal_with_decision_source(self) -> None:
        ai = ActionItem(
            project_id=uuid4(),
            review_run_id=uuid4(),
            origin_key="ai:test:002",
            description="根据分析结论更新文档。",
            source_analysis_decision_id=uuid4(),
        )
        assert ai.source_issue_id is None
        assert ai.source_analysis_decision_id is not None

    def test_both_sources(self) -> None:
        ai = ActionItem(
            project_id=uuid4(),
            review_run_id=uuid4(),
            origin_key="ai:test:003",
            description="同时关联 Issue 和 Decision。",
            source_issue_id=uuid4(),
            source_analysis_decision_id=uuid4(),
        )
        assert ai.source_issue_id is not None
        assert ai.source_analysis_decision_id is not None

    def test_no_source_raises(self) -> None:
        with pytest.raises(ValueError, match="至少一个非 None"):
            ActionItem(
                project_id=uuid4(),
                review_run_id=uuid4(),
                origin_key="ai:test:004",
                description="没有来源的 ActionItem。",
            )

    def test_description_blank_raises(self) -> None:
        with pytest.raises(ValueError, match="description 不能为空白"):
            ActionItem(
                project_id=uuid4(),
                review_run_id=uuid4(),
                origin_key="ai:test:005",
                description="   ",
                source_issue_id=uuid4(),
            )

    def test_description_too_long_raises(self) -> None:
        with pytest.raises(ValueError, match="description 最大 2000"):
            ActionItem(
                project_id=uuid4(),
                review_run_id=uuid4(),
                origin_key="ai:test:006",
                description="a" * 2001,
                source_issue_id=uuid4(),
            )

    def test_origin_key_blank_raises(self) -> None:
        with pytest.raises(ValueError, match="origin_key 不能为空"):
            ActionItem(
                project_id=uuid4(),
                review_run_id=uuid4(),
                origin_key="   ",
                description="desc",
                source_issue_id=uuid4(),
            )

    def test_source_issue_id_not_uuid_raises(self) -> None:
        with pytest.raises(ValueError, match="source_issue_id 必须为 UUID 或 None"):
            ActionItem(
                project_id=uuid4(),
                review_run_id=uuid4(),
                origin_key="ai:test:007",
                description="desc",
                source_issue_id="x",  # type: ignore[arg-type]
            )

    def test_source_decision_id_not_uuid_raises(self) -> None:
        with pytest.raises(ValueError, match="source_analysis_decision_id 必须为 UUID 或 None"):
            ActionItem(
                project_id=uuid4(),
                review_run_id=uuid4(),
                origin_key="ai:test:008",
                description="desc",
                source_analysis_decision_id="x",  # type: ignore[arg-type]
            )

    def test_timezone_naive_created_at_raises(self) -> None:
        with pytest.raises(ValueError, match="timezone-aware"):
            ActionItem(
                project_id=uuid4(),
                review_run_id=uuid4(),
                origin_key="ai:test:009",
                description="desc",
                source_issue_id=uuid4(),
                created_at=datetime(2025, 1, 1),
            )

    def test_timezone_aware_created_at_ok(self) -> None:
        now = datetime.now(UTC)
        ai = ActionItem(
            project_id=uuid4(),
            review_run_id=uuid4(),
            origin_key="ai:test:010",
            description="desc",
            source_issue_id=uuid4(),
            created_at=now,
        )
        assert ai.created_at == now


class TestActionItemStatusTransitions:
    def _make_ai(self) -> ActionItem:
        return ActionItem(
            project_id=uuid4(),
            review_run_id=uuid4(),
            origin_key="ai:status:001",
            description="测试 ActionItem",
            source_issue_id=uuid4(),
        )

    def test_open_to_completed(self) -> None:
        ai = self._make_ai()
        ai.complete()
        assert ai.status is ActionItemStatus.COMPLETED

    def test_open_to_dismissed(self) -> None:
        ai = self._make_ai()
        ai.dismiss()
        assert ai.status is ActionItemStatus.DISMISSED

    def test_completed_is_terminal(self) -> None:
        assert ActionItemStatus.COMPLETED.is_terminal is True

    def test_dismissed_is_terminal(self) -> None:
        assert ActionItemStatus.DISMISSED.is_terminal is True

    def test_open_is_not_terminal(self) -> None:
        assert ActionItemStatus.OPEN.is_terminal is False

    def test_completed_cannot_complete_again(self) -> None:
        ai = self._make_ai()
        ai.complete()
        with pytest.raises(ValueError, match="仅 OPEN 可 complete"):
            ai.complete()

    def test_completed_cannot_dismiss(self) -> None:
        ai = self._make_ai()
        ai.complete()
        with pytest.raises(ValueError, match="仅 OPEN 可 dismiss"):
            ai.dismiss()

    def test_dismissed_cannot_complete(self) -> None:
        ai = self._make_ai()
        ai.dismiss()
        with pytest.raises(ValueError, match="仅 OPEN 可 complete"):
            ai.complete()

    def test_dismissed_cannot_dismiss_again(self) -> None:
        ai = self._make_ai()
        ai.dismiss()
        with pytest.raises(ValueError, match="仅 OPEN 可 dismiss"):
            ai.dismiss()


class TestActionItemImmutable:
    def test_cannot_set_description(self) -> None:
        ai = ActionItem(
            project_id=uuid4(),
            review_run_id=uuid4(),
            origin_key="ai:imm:001",
            description="desc",
            source_issue_id=uuid4(),
        )
        with pytest.raises(FrozenInstanceError):
            ai.description = "new"  # type: ignore[misc]
