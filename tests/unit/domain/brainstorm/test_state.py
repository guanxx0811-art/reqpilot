"""Brainstorm 状态规则单元测试。"""

from __future__ import annotations

from reqpilot.domain.brainstorm.state import (
    ACTIVE_RUN_STATUSES,
    ARCHIVABLE_STATUSES,
    CANCELLABLE_STATUSES,
    RESTORABLE_STATUSES,
    TERMINAL_RUN_STATUSES,
    can_transition_run,
)
from reqpilot.domain.enums import BrainstormSessionStatus, SkillRunStatus


class TestSessionStatusRules:
    """会话状态规则。"""

    def test_active_is_archivable(self) -> None:
        assert BrainstormSessionStatus.ACTIVE in ARCHIVABLE_STATUSES

    def test_archived_is_not_archivable(self) -> None:
        assert BrainstormSessionStatus.ARCHIVED not in ARCHIVABLE_STATUSES

    def test_archived_is_restorable(self) -> None:
        assert BrainstormSessionStatus.ARCHIVED in RESTORABLE_STATUSES

    def test_active_is_not_restorable(self) -> None:
        assert BrainstormSessionStatus.ACTIVE not in RESTORABLE_STATUSES


class TestSkillRunStatusRules:
    """SkillRun 状态转换规则。"""

    def test_queued_and_running_are_active(self) -> None:
        assert SkillRunStatus.QUEUED in ACTIVE_RUN_STATUSES
        assert SkillRunStatus.RUNNING in ACTIVE_RUN_STATUSES

    def test_queued_and_running_are_cancellable(self) -> None:
        assert SkillRunStatus.QUEUED in CANCELLABLE_STATUSES
        assert SkillRunStatus.RUNNING in CANCELLABLE_STATUSES

    def test_terminal_not_cancellable(self) -> None:
        for status in TERMINAL_RUN_STATUSES:
            assert status not in CANCELLABLE_STATUSES

    def test_queued_to_running_valid(self) -> None:
        assert can_transition_run(SkillRunStatus.QUEUED, SkillRunStatus.RUNNING)

    def test_running_to_succeeded_valid(self) -> None:
        assert can_transition_run(SkillRunStatus.RUNNING, SkillRunStatus.SUCCEEDED)

    def test_running_to_failed_valid(self) -> None:
        assert can_transition_run(SkillRunStatus.RUNNING, SkillRunStatus.FAILED)

    def test_queued_to_cancellation_requested_valid(self) -> None:
        assert can_transition_run(
            SkillRunStatus.QUEUED, SkillRunStatus.CANCELLATION_REQUESTED
        )

    def test_running_to_cancelled_valid(self) -> None:
        assert can_transition_run(SkillRunStatus.RUNNING, SkillRunStatus.CANCELLED)

    def test_cancellation_requested_to_cancelled_valid(self) -> None:
        assert can_transition_run(
            SkillRunStatus.CANCELLATION_REQUESTED, SkillRunStatus.CANCELLED
        )

    def test_succeeded_is_terminal(self) -> None:
        assert not can_transition_run(
            SkillRunStatus.SUCCEEDED, SkillRunStatus.RUNNING
        )

    def test_failed_is_terminal(self) -> None:
        assert not can_transition_run(SkillRunStatus.FAILED, SkillRunStatus.RUNNING)

    def test_cancelled_is_terminal(self) -> None:
        assert not can_transition_run(
            SkillRunStatus.CANCELLED, SkillRunStatus.RUNNING
        )

    def test_queued_to_succeeded_invalid(self) -> None:
        assert not can_transition_run(
            SkillRunStatus.QUEUED, SkillRunStatus.SUCCEEDED
        )
