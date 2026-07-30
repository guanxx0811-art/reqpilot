"""WorkOrder 状态规则测试。"""

from __future__ import annotations

import pytest

from reqpilot.domain.enums import WorkOrderPhase, WorkOrderStatus
from reqpilot.domain.work_orders.state import (
    INCOMPLETE_STATUSES,
    PHASE_ORDER,
    TERMINAL_STATUSES,
    get_next_phase,
    is_phase_unlocked,
    phase_index,
)


class TestPhaseOrder:
    def test_order_is_fixed(self) -> None:
        assert PHASE_ORDER == (
            WorkOrderPhase.DOCUMENT_PREPARATION,
            WorkOrderPhase.AI_REVIEW,
            WorkOrderPhase.HUMAN_REVIEW,
            WorkOrderPhase.REQUIREMENT_REGISTRATION,
        )

    def test_phase_index(self) -> None:
        assert phase_index(WorkOrderPhase.DOCUMENT_PREPARATION) == 0
        assert phase_index(WorkOrderPhase.AI_REVIEW) == 1
        assert phase_index(WorkOrderPhase.HUMAN_REVIEW) == 2
        assert phase_index(WorkOrderPhase.REQUIREMENT_REGISTRATION) == 3

    def test_phase_index_invalid_raises(self) -> None:
        with pytest.raises(ValueError):
            phase_index("bad")  # type: ignore[arg-type]


class TestPhaseUnlocked:
    def test_same_phase_is_unlocked(self) -> None:
        assert is_phase_unlocked(
            WorkOrderPhase.DOCUMENT_PREPARATION, WorkOrderPhase.DOCUMENT_PREPARATION
        )

    def test_earlier_phase_is_unlocked(self) -> None:
        assert is_phase_unlocked(WorkOrderPhase.DOCUMENT_PREPARATION, WorkOrderPhase.AI_REVIEW)

    def test_later_phase_is_not_unlocked(self) -> None:
        assert not is_phase_unlocked(WorkOrderPhase.AI_REVIEW, WorkOrderPhase.DOCUMENT_PREPARATION)


class TestGetNextPhase:
    def test_next_from_start(self) -> None:
        assert get_next_phase(WorkOrderPhase.DOCUMENT_PREPARATION) == WorkOrderPhase.AI_REVIEW

    def test_next_from_middle(self) -> None:
        assert get_next_phase(WorkOrderPhase.AI_REVIEW) == WorkOrderPhase.HUMAN_REVIEW

    def test_next_from_last_returns_none(self) -> None:
        assert get_next_phase(WorkOrderPhase.REQUIREMENT_REGISTRATION) is None


class TestStatusSets:
    def test_incomplete_statuses_size(self) -> None:
        # 12 total - 2 terminal = 10 incomplete
        assert len(INCOMPLETE_STATUSES) == 10

    def test_terminal_statuses_not_in_incomplete(self) -> None:
        for ts in TERMINAL_STATUSES:
            assert ts not in INCOMPLETE_STATUSES

    def test_draft_is_incomplete(self) -> None:
        assert WorkOrderStatus.DRAFT in INCOMPLETE_STATUSES

    def test_cancelling_is_incomplete(self) -> None:
        assert WorkOrderStatus.CANCELLING in INCOMPLETE_STATUSES

    def test_completed_is_terminal(self) -> None:
        assert WorkOrderStatus.COMPLETED in TERMINAL_STATUSES

    def test_cancelled_is_terminal(self) -> None:
        assert WorkOrderStatus.CANCELLED in TERMINAL_STATUSES
