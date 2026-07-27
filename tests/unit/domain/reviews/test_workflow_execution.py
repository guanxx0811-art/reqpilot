"""ReviewWorkflowExecution domain entity tests."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from reqpilot.domain.reviews.workflow_execution import (
    ReviewWorkflowExecution,
    WorkflowExecutionStatus,
)


class TestConstruction:
    def test_minimal_valid(self) -> None:
        e = ReviewWorkflowExecution(project_id=uuid4(), review_run_id=uuid4(), request_id=uuid4())
        assert isinstance(e.id, UUID)
        assert e.status is WorkflowExecutionStatus.QUEUED
        assert e.checkpoint_generation == 0
        assert e.checkpoint_synchronized is False
        assert e.attempt_number == 1
        assert e.processing_token is None
        assert e.processing_started_at is None

    def test_default_status_queued(self) -> None:
        e = ReviewWorkflowExecution(project_id=uuid4(), review_run_id=uuid4(), request_id=uuid4())
        assert e.status is WorkflowExecutionStatus.QUEUED

    def test_default_checkpoint_generation_zero(self) -> None:
        e = ReviewWorkflowExecution(project_id=uuid4(), review_run_id=uuid4(), request_id=uuid4())
        assert e.checkpoint_generation == 0

    def test_default_checkpoint_synchronized_false(self) -> None:
        e = ReviewWorkflowExecution(project_id=uuid4(), review_run_id=uuid4(), request_id=uuid4())
        assert e.checkpoint_synchronized is False

    def test_default_attempt_number_one(self) -> None:
        e = ReviewWorkflowExecution(project_id=uuid4(), review_run_id=uuid4(), request_id=uuid4())
        assert e.attempt_number == 1


class TestTokenRepr:
    def test_processing_token_not_in_repr(self) -> None:
        e = ReviewWorkflowExecution(
            project_id=uuid4(),
            review_run_id=uuid4(),
            request_id=uuid4(),
            status=WorkflowExecutionStatus.RUNNING,
            processing_token=uuid4(),
            processing_started_at=datetime.now(UTC),
            worker_id="w1",
        )
        r = repr(e)
        assert "processing_token" not in r

    def test_sync_token_not_in_repr(self) -> None:
        e = ReviewWorkflowExecution(
            project_id=uuid4(),
            review_run_id=uuid4(),
            request_id=uuid4(),
            status=WorkflowExecutionStatus.AWAITING_HUMAN,
            checkpoint_sync_token=uuid4(),
            checkpoint_sync_started_at=datetime.now(UTC),
            checkpoint_sync_worker_id="w1",
        )
        r = repr(e)
        assert "checkpoint_sync_token" not in r


class TestAttemptNumber:
    def test_below_1_raises(self) -> None:
        with pytest.raises(ValueError, match="attempt_number"):
            ReviewWorkflowExecution(
                project_id=uuid4(),
                review_run_id=uuid4(),
                request_id=uuid4(),
                attempt_number=0,
            )

    def test_bool_raises(self) -> None:
        with pytest.raises(ValueError, match="attempt_number"):
            ReviewWorkflowExecution(
                project_id=uuid4(),
                review_run_id=uuid4(),
                request_id=uuid4(),
                attempt_number=True,  # type: ignore[arg-type]
            )


class TestCheckpointGeneration:
    def test_negative_raises(self) -> None:
        with pytest.raises(ValueError, match="checkpoint_generation"):
            ReviewWorkflowExecution(
                project_id=uuid4(),
                review_run_id=uuid4(),
                request_id=uuid4(),
                checkpoint_generation=-1,
            )

    def test_bool_raises(self) -> None:
        with pytest.raises(ValueError, match="checkpoint_generation"):
            ReviewWorkflowExecution(
                project_id=uuid4(),
                review_run_id=uuid4(),
                request_id=uuid4(),
                checkpoint_generation=True,  # type: ignore[arg-type]
            )


class TestWorkerId:
    def test_too_long_raises(self) -> None:
        with pytest.raises(ValueError, match="worker_id"):
            ReviewWorkflowExecution(
                project_id=uuid4(),
                review_run_id=uuid4(),
                request_id=uuid4(),
                worker_id="w" * 65,
            )

    def test_blank_becomes_none(self) -> None:
        e = ReviewWorkflowExecution(
            project_id=uuid4(),
            review_run_id=uuid4(),
            request_id=uuid4(),
            worker_id="   ",
        )
        assert e.worker_id is None

    def test_sync_worker_id_too_long_raises(self) -> None:
        with pytest.raises(ValueError, match="worker_id"):
            ReviewWorkflowExecution(
                project_id=uuid4(),
                review_run_id=uuid4(),
                request_id=uuid4(),
                checkpoint_sync_worker_id="w" * 65,
            )


class TestProcessingLease:
    def test_running_valid_three_fields(self) -> None:
        e = ReviewWorkflowExecution(
            project_id=uuid4(),
            review_run_id=uuid4(),
            request_id=uuid4(),
            status=WorkflowExecutionStatus.RUNNING,
            processing_token=uuid4(),
            processing_started_at=datetime.now(UTC),
            worker_id="w1",
        )
        assert e.processing_token is not None
        assert e.worker_id == "w1"

    def test_running_missing_worker_id_raises(self) -> None:
        with pytest.raises(ValueError, match="worker_id"):
            ReviewWorkflowExecution(
                project_id=uuid4(),
                review_run_id=uuid4(),
                request_id=uuid4(),
                status=WorkflowExecutionStatus.RUNNING,
                processing_token=uuid4(),
                processing_started_at=datetime.now(UTC),
            )

    def test_running_missing_token_raises(self) -> None:
        with pytest.raises(ValueError, match="RUNNING requires"):
            ReviewWorkflowExecution(
                project_id=uuid4(),
                review_run_id=uuid4(),
                request_id=uuid4(),
                status=WorkflowExecutionStatus.RUNNING,
                processing_started_at=datetime.now(UTC),
                worker_id="w1",
            )

    def test_running_missing_started_at_raises(self) -> None:
        with pytest.raises(ValueError, match="RUNNING requires"):
            ReviewWorkflowExecution(
                project_id=uuid4(),
                review_run_id=uuid4(),
                request_id=uuid4(),
                status=WorkflowExecutionStatus.RUNNING,
                processing_token=uuid4(),
                worker_id="w1",
            )

    def test_queued_must_not_have_lease(self) -> None:
        with pytest.raises(ValueError, match="must not hold"):
            ReviewWorkflowExecution(
                project_id=uuid4(),
                review_run_id=uuid4(),
                request_id=uuid4(),
                status=WorkflowExecutionStatus.QUEUED,
                processing_token=uuid4(),
                processing_started_at=datetime.now(UTC),
                worker_id="w1",
            )

    def test_queued_must_not_have_worker_id(self) -> None:
        with pytest.raises(ValueError, match="must not hold"):
            ReviewWorkflowExecution(
                project_id=uuid4(),
                review_run_id=uuid4(),
                request_id=uuid4(),
                worker_id="w1",
            )


class TestSyncLease:
    def test_valid_on_awaiting_human(self) -> None:
        e = ReviewWorkflowExecution(
            project_id=uuid4(),
            review_run_id=uuid4(),
            request_id=uuid4(),
            status=WorkflowExecutionStatus.AWAITING_HUMAN,
            checkpoint_synchronized=False,
            checkpoint_sync_token=uuid4(),
            checkpoint_sync_started_at=datetime.now(UTC),
            checkpoint_sync_worker_id="w1",
        )
        assert e.checkpoint_sync_token is not None

    def test_mismatch_raises(self) -> None:
        with pytest.raises(ValueError, match="all None or all non-None"):
            ReviewWorkflowExecution(
                project_id=uuid4(),
                review_run_id=uuid4(),
                request_id=uuid4(),
                status=WorkflowExecutionStatus.AWAITING_HUMAN,
                checkpoint_sync_token=uuid4(),
                checkpoint_sync_started_at=None,
                checkpoint_sync_worker_id="w1",
            )

    def test_on_synchronized_true_raises(self) -> None:
        with pytest.raises(ValueError, match="cannot hold checkpoint sync lease"):
            ReviewWorkflowExecution(
                project_id=uuid4(),
                review_run_id=uuid4(),
                request_id=uuid4(),
                status=WorkflowExecutionStatus.AWAITING_HUMAN,
                checkpoint_synchronized=True,
                checkpoint_synced_at=datetime.now(UTC),
                checkpoint_sync_token=uuid4(),
                checkpoint_sync_started_at=datetime.now(UTC),
                checkpoint_sync_worker_id="w1",
            )

    def test_on_running_raises(self) -> None:
        with pytest.raises(ValueError, match="only allowed on"):
            ReviewWorkflowExecution(
                project_id=uuid4(),
                review_run_id=uuid4(),
                request_id=uuid4(),
                status=WorkflowExecutionStatus.RUNNING,
                processing_token=uuid4(),
                processing_started_at=datetime.now(UTC),
                worker_id="w1",
                checkpoint_sync_token=uuid4(),
                checkpoint_sync_started_at=datetime.now(UTC),
                checkpoint_sync_worker_id="w1",
            )


class TestErrorFields:
    def test_failed_must_have_error(self) -> None:
        e = ReviewWorkflowExecution(
            project_id=uuid4(),
            review_run_id=uuid4(),
            request_id=uuid4(),
            status=WorkflowExecutionStatus.FAILED,
            last_error_code="test_error",
            last_error_message="something went wrong",
        )
        assert e.last_error_code == "test_error"

    def test_failed_missing_error_code_raises(self) -> None:
        with pytest.raises(ValueError, match="last_error_code"):
            ReviewWorkflowExecution(
                project_id=uuid4(),
                review_run_id=uuid4(),
                request_id=uuid4(),
                status=WorkflowExecutionStatus.FAILED,
                last_error_message="something went wrong",
            )

    def test_failed_missing_error_message_raises(self) -> None:
        with pytest.raises(ValueError, match="last_error_message"):
            ReviewWorkflowExecution(
                project_id=uuid4(),
                review_run_id=uuid4(),
                request_id=uuid4(),
                status=WorkflowExecutionStatus.FAILED,
                last_error_code="test_error",
            )

    def test_queued_must_not_have_error(self) -> None:
        with pytest.raises(ValueError, match="last_error_code"):
            ReviewWorkflowExecution(
                project_id=uuid4(),
                review_run_id=uuid4(),
                request_id=uuid4(),
                last_error_code="test_error",
            )

    def test_error_code_max_length(self) -> None:
        with pytest.raises(ValueError, match="最大"):
            ReviewWorkflowExecution(
                project_id=uuid4(),
                review_run_id=uuid4(),
                request_id=uuid4(),
                status=WorkflowExecutionStatus.FAILED,
                last_error_code="e" * 101,
                last_error_message="msg",
            )

    def test_error_message_max_length(self) -> None:
        with pytest.raises(ValueError, match="最大"):
            ReviewWorkflowExecution(
                project_id=uuid4(),
                review_run_id=uuid4(),
                request_id=uuid4(),
                status=WorkflowExecutionStatus.FAILED,
                last_error_code="test_error",
                last_error_message="m" * 513,
            )


class TestCompletedAt:
    def test_completed_must_have_completed_at(self) -> None:
        e = ReviewWorkflowExecution(
            project_id=uuid4(),
            review_run_id=uuid4(),
            request_id=uuid4(),
            status=WorkflowExecutionStatus.COMPLETED,
            completed_at=datetime.now(UTC),
        )
        assert e.completed_at is not None

    def test_completed_missing_completed_at_raises(self) -> None:
        with pytest.raises(ValueError, match="completed_at"):
            ReviewWorkflowExecution(
                project_id=uuid4(),
                review_run_id=uuid4(),
                request_id=uuid4(),
                status=WorkflowExecutionStatus.COMPLETED,
            )

    def test_queued_must_not_have_completed_at(self) -> None:
        with pytest.raises(ValueError, match="completed_at"):
            ReviewWorkflowExecution(
                project_id=uuid4(),
                review_run_id=uuid4(),
                request_id=uuid4(),
                completed_at=datetime.now(UTC),
            )


class TestTimezone:
    def test_requested_at_naive_raises(self) -> None:
        with pytest.raises(ValueError, match="requested_at"):
            ReviewWorkflowExecution(
                project_id=uuid4(),
                review_run_id=uuid4(),
                request_id=uuid4(),
                requested_at=datetime(2026, 1, 1),
            )

    def test_available_at_naive_raises(self) -> None:
        with pytest.raises(ValueError, match="available_at"):
            ReviewWorkflowExecution(
                project_id=uuid4(),
                review_run_id=uuid4(),
                request_id=uuid4(),
                available_at=datetime(2026, 1, 1),
            )

    def test_requested_at_tz_aware_accepted(self) -> None:
        e = ReviewWorkflowExecution(
            project_id=uuid4(),
            review_run_id=uuid4(),
            request_id=uuid4(),
            requested_at=datetime.now(UTC),
        )
        assert e.requested_at is not None


class TestStatusHelpers:
    def test_terminal_states(self) -> None:
        assert WorkflowExecutionStatus.COMPLETED.is_terminal
        assert WorkflowExecutionStatus.FAILED.is_terminal
        assert not WorkflowExecutionStatus.QUEUED.is_terminal
        assert not WorkflowExecutionStatus.RUNNING.is_terminal
        assert not WorkflowExecutionStatus.AWAITING_HUMAN.is_terminal

    def test_active_states(self) -> None:
        assert WorkflowExecutionStatus.QUEUED.is_active
        assert WorkflowExecutionStatus.RUNNING.is_active
        assert WorkflowExecutionStatus.AWAITING_HUMAN.is_active
        assert not WorkflowExecutionStatus.COMPLETED.is_active
        assert not WorkflowExecutionStatus.FAILED.is_active
