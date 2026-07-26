"""ReviewRun 状态机测试。"""

from __future__ import annotations

import pytest

from reqpilot.domain.enums import ReviewRunStatus
from reqpilot.domain.errors import IllegalStateTransitionError
from reqpilot.domain.reviews.state import TERMINAL_STATES, assert_review_run_transition


class TestAllowedTransitions:
    def test_pending_to_running(self) -> None:
        assert_review_run_transition(ReviewRunStatus.PENDING, ReviewRunStatus.RUNNING)

    def test_running_to_awaiting_review(self) -> None:
        assert_review_run_transition(ReviewRunStatus.RUNNING, ReviewRunStatus.AWAITING_REVIEW)

    def test_running_to_completed(self) -> None:
        assert_review_run_transition(ReviewRunStatus.RUNNING, ReviewRunStatus.COMPLETED)

    def test_running_to_failed(self) -> None:
        assert_review_run_transition(ReviewRunStatus.RUNNING, ReviewRunStatus.FAILED)

    def test_awaiting_review_to_running(self) -> None:
        assert_review_run_transition(ReviewRunStatus.AWAITING_REVIEW, ReviewRunStatus.RUNNING)

    def test_awaiting_review_to_failed(self) -> None:
        assert_review_run_transition(ReviewRunStatus.AWAITING_REVIEW, ReviewRunStatus.FAILED)

    def test_failed_to_running(self) -> None:
        assert_review_run_transition(ReviewRunStatus.FAILED, ReviewRunStatus.RUNNING)


class TestForbiddenTransitions:
    def test_completed_to_any(self) -> None:
        for target in ReviewRunStatus:
            if target is ReviewRunStatus.COMPLETED:
                continue
            with pytest.raises(IllegalStateTransitionError):
                assert_review_run_transition(ReviewRunStatus.COMPLETED, target)

    def test_pending_to_completed(self) -> None:
        with pytest.raises(IllegalStateTransitionError):
            assert_review_run_transition(ReviewRunStatus.PENDING, ReviewRunStatus.COMPLETED)

    def test_pending_to_awaiting_review(self) -> None:
        with pytest.raises(IllegalStateTransitionError):
            assert_review_run_transition(ReviewRunStatus.PENDING, ReviewRunStatus.AWAITING_REVIEW)

    def test_failed_to_completed(self) -> None:
        """FAILED 不能直接到 COMPLETED，必须先重新 claim 为 RUNNING。"""
        with pytest.raises(IllegalStateTransitionError):
            assert_review_run_transition(ReviewRunStatus.FAILED, ReviewRunStatus.COMPLETED)

    def test_awaiting_review_to_completed(self) -> None:
        """AWAITING_REVIEW 不能直接到 COMPLETED，必须先 resume 为 RUNNING。"""
        with pytest.raises(IllegalStateTransitionError):
            assert_review_run_transition(ReviewRunStatus.AWAITING_REVIEW, ReviewRunStatus.COMPLETED)

    def test_failed_to_awaiting_review(self) -> None:
        with pytest.raises(IllegalStateTransitionError):
            assert_review_run_transition(ReviewRunStatus.FAILED, ReviewRunStatus.AWAITING_REVIEW)

    def test_running_to_pending(self) -> None:
        with pytest.raises(IllegalStateTransitionError):
            assert_review_run_transition(ReviewRunStatus.RUNNING, ReviewRunStatus.PENDING)

    def test_failed_to_pending(self) -> None:
        with pytest.raises(IllegalStateTransitionError):
            assert_review_run_transition(ReviewRunStatus.FAILED, ReviewRunStatus.PENDING)


class TestInvalidInput:
    def test_non_enum_current_raises(self) -> None:
        with pytest.raises(ValueError, match="ReviewRunStatus"):
            assert_review_run_transition("pending", ReviewRunStatus.RUNNING)  # type: ignore[arg-type]

    def test_non_enum_target_raises(self) -> None:
        with pytest.raises(ValueError, match="ReviewRunStatus"):
            assert_review_run_transition(ReviewRunStatus.PENDING, "running")  # type: ignore[arg-type]


class TestTerminalStates:
    def test_completed_is_terminal(self) -> None:
        assert ReviewRunStatus.COMPLETED in TERMINAL_STATES

    def test_other_states_not_terminal(self) -> None:
        for status in ReviewRunStatus:
            if status is ReviewRunStatus.COMPLETED:
                continue
            assert status not in TERMINAL_STATES
