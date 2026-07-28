"""ReviewWorkflowRecoveryService 单元测试——fake repos + InMemorySaver graph。"""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from reqpilot.ai.graph.checkpoint_sync_claim import (
    CheckpointRecoveryAction,
    CheckpointSyncClaim,
)
from reqpilot.ai.graph.review_workflow import build_review_workflow
from reqpilot.application.review.review_workflow_recovery_service import (
    ReviewWorkflowRecoveryService,
)
from reqpilot.domain.enums import ReviewRunStatus
from reqpilot.domain.errors import ValidationError
from reqpilot.domain.reviews.workflow_execution import (
    WorkflowExecutionStatus,
)


class _FakeExecuteSvc:
    def execute_claimed(self, lease):
        from dataclasses import dataclass

        @dataclass
        class R:
            review_run_id: UUID = lease.review_run_id
            resulting_status: ReviewRunStatus = ReviewRunStatus.AWAITING_REVIEW

        return R()


# ------------------------------------------------------------------ #
# Helpers
# ------------------------------------------------------------------ #


def _make_claim(
    pid: UUID,
    rid: UUID,
    wid: UUID,
    gen: int,
    status: WorkflowExecutionStatus,
    action: CheckpointRecoveryAction,
    decision_id: UUID | None = None,
) -> CheckpointSyncClaim:
    return CheckpointSyncClaim(
        workflow_execution_id=wid,
        project_id=pid,
        review_run_id=rid,
        checkpoint_generation=gen,
        sync_token=uuid4(),
        sync_worker_id="w1",
        expected_execution_status=status,
        action=action,
        decision_id=decision_id,
        review_run_status=ReviewRunStatus.AWAITING_REVIEW,
        workflow_status=status.value,
    )


def _build_graph():
    return build_review_workflow(
        execute_review_run_service=_FakeExecuteSvc(),
        checkpointer=InMemorySaver(),
    )


# ------------------------------------------------------------------ #
# Tests: REBUILD_AND_INTERRUPT
# ------------------------------------------------------------------ #


class TestRebuildAndInterrupt:
    def test_rebuild_interrupt_state_valid(self) -> None:
        pid, rid, wid = uuid4(), uuid4(), uuid4()
        graph = _build_graph()
        svc = ReviewWorkflowRecoveryService(
            uow_factory=lambda: None,
            graph=graph,
            worker_id="w1",
        )
        claim = _make_claim(
            pid,
            rid,
            wid,
            0,
            WorkflowExecutionStatus.AWAITING_HUMAN,
            CheckpointRecoveryAction.REBUILD_AND_INTERRUPT,
        )
        svc._phase2_rebuild_and_interrupt(claim)
        config = graph.get_state(
            {"configurable": {"thread_id": claim.checkpoint_thread_id, "checkpoint_ns": ""}}
        )
        assert config is not None
        assert config.next == ("human_review",)

    def test_idempotent_when_already_at_interrupt(self) -> None:
        pid, rid, wid = uuid4(), uuid4(), uuid4()
        graph = _build_graph()
        svc = ReviewWorkflowRecoveryService(
            uow_factory=lambda: None,
            graph=graph,
            worker_id="w1",
        )
        claim = _make_claim(
            pid,
            rid,
            wid,
            0,
            WorkflowExecutionStatus.AWAITING_HUMAN,
            CheckpointRecoveryAction.REBUILD_AND_INTERRUPT,
        )
        svc._phase2_rebuild_and_interrupt(claim)  # first
        svc._phase2_rebuild_and_interrupt(claim)  # idempotent — no crash


# ------------------------------------------------------------------ #
# Tests: ENSURE_TERMINAL
# ------------------------------------------------------------------ #


class TestEnsureTerminal:
    def test_ensure_terminal_rebuilds_and_resumes(self) -> None:
        pid, rid, wid = uuid4(), uuid4(), uuid4()
        did = uuid4()
        graph = _build_graph()
        svc = ReviewWorkflowRecoveryService(
            uow_factory=lambda: None,
            graph=graph,
            worker_id="w1",
        )
        claim = _make_claim(
            pid,
            rid,
            wid,
            0,
            WorkflowExecutionStatus.COMPLETED,
            CheckpointRecoveryAction.ENSURE_TERMINAL,
            decision_id=did,
        )
        svc._phase2_ensure_terminal(claim)
        cfg = graph.get_state(
            {"configurable": {"thread_id": claim.checkpoint_thread_id, "checkpoint_ns": ""}}
        )
        assert cfg is not None
        assert cfg.next == ()

    def test_no_decision_id_raises(self) -> None:
        graph = _build_graph()
        svc = ReviewWorkflowRecoveryService(
            uow_factory=lambda: None,
            graph=graph,
            worker_id="w1",
        )
        claim = _make_claim(
            uuid4(),
            uuid4(),
            uuid4(),
            0,
            WorkflowExecutionStatus.COMPLETED,
            CheckpointRecoveryAction.ENSURE_TERMINAL,
            decision_id=None,
        )
        with pytest.raises(ValidationError):
            svc._phase2_ensure_terminal(claim)


# ------------------------------------------------------------------ #
# Tests: REBUILD_TERMINAL
# ------------------------------------------------------------------ #


class TestRebuildTerminal:
    def test_rebuild_terminal_no_decision_id(self) -> None:
        pid, rid, wid = uuid4(), uuid4(), uuid4()
        graph = _build_graph()
        svc = ReviewWorkflowRecoveryService(
            uow_factory=lambda: None,
            graph=graph,
            worker_id="w1",
        )
        claim = _make_claim(
            pid,
            rid,
            wid,
            0,
            WorkflowExecutionStatus.COMPLETED,
            CheckpointRecoveryAction.REBUILD_TERMINAL,
            decision_id=None,
        )
        svc._phase2_rebuild_terminal(claim)
        config = {
            "configurable": {
                "thread_id": claim.checkpoint_thread_id,
                "checkpoint_ns": "",
            }
        }
        snap = graph.get_state(config)
        assert snap is not None
        assert snap.next == ()
        values = snap.values
        assert isinstance(values, dict)
        assert values.get("decision_id") is None
        assert values.get("review_run_status") == ReviewRunStatus.COMPLETED.value

    def test_no_dummy_processing_token_used(self) -> None:
        """REBUILD_TERMINAL 不使用 dummy processing token。"""
        pid, rid, wid = uuid4(), uuid4(), uuid4()
        graph = _build_graph()
        svc = ReviewWorkflowRecoveryService(
            uow_factory=lambda: None,
            graph=graph,
            worker_id="w1",
        )
        claim = _make_claim(
            pid,
            rid,
            wid,
            0,
            WorkflowExecutionStatus.COMPLETED,
            CheckpointRecoveryAction.REBUILD_TERMINAL,
        )
        svc._phase2_rebuild_terminal(claim)
        config = {
            "configurable": {
                "thread_id": claim.checkpoint_thread_id,
                "checkpoint_ns": "",
            }
        }
        snap = graph.get_state(config)
        values = snap.values
        assert isinstance(values, dict)
        assert "processing_token" not in values


# ------------------------------------------------------------------ #
# Tests: Phase 3 exception handling
# ------------------------------------------------------------------ #


class TestPhase3ExceptionHandling:
    def test_stale_generation_conflict_returns_false(self) -> None:
        """StaleGenerationConflictError → False。"""
        from unittest.mock import MagicMock

        claim = _make_claim(
            uuid4(),
            uuid4(),
            uuid4(),
            0,
            WorkflowExecutionStatus.AWAITING_HUMAN,
            CheckpointRecoveryAction.REBUILD_AND_INTERRUPT,
        )
        graph = _build_graph()
        svc = ReviewWorkflowRecoveryService(
            uow_factory=lambda: MagicMock(),
            graph=graph,
            worker_id="w1",
        )
        # monkeypatch the repo to raise StaleGenerationConflictError
        from reqpilot.domain.errors import StaleGenerationConflictError

        fake_uow = MagicMock()
        fake_uow.__enter__ = MagicMock(return_value=fake_uow)
        fake_uow.__exit__ = MagicMock(return_value=None)
        fake_uow.workflow_executions.mark_checkpoint_synchronized.side_effect = (
            StaleGenerationConflictError("gen mismatch")
        )
        svc._uow_factory = lambda: fake_uow
        result = svc._phase3_mark_synchronized(claim)
        assert result is False

    def test_runtime_error_propagates(self) -> None:
        """RuntimeError → 原样抛出。"""
        from unittest.mock import MagicMock

        claim = _make_claim(
            uuid4(),
            uuid4(),
            uuid4(),
            0,
            WorkflowExecutionStatus.AWAITING_HUMAN,
            CheckpointRecoveryAction.REBUILD_AND_INTERRUPT,
        )
        svc = ReviewWorkflowRecoveryService(
            uow_factory=lambda: MagicMock(),
            graph=_build_graph(),
            worker_id="w1",
        )
        fake_uow = MagicMock()
        fake_uow.__enter__ = MagicMock(return_value=fake_uow)
        fake_uow.__exit__ = MagicMock(return_value=None)
        fake_uow.workflow_executions.mark_checkpoint_synchronized.side_effect = RuntimeError(
            "db connection lost"
        )
        svc._uow_factory = lambda: fake_uow
        with pytest.raises(RuntimeError, match="db connection lost"):
            svc._phase3_mark_synchronized(claim)
