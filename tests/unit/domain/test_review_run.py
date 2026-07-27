"""ReviewRun 领域实体测试。"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from reqpilot.domain.enums import ReviewRunStatus
from reqpilot.domain.reviews.entity import ReviewRun


class TestReviewRunConstruction:
    def test_minimal_valid(self) -> None:
        run = ReviewRun(project_id=uuid4())
        assert isinstance(run.id, UUID)
        assert run.status is ReviewRunStatus.PENDING
        assert run.processing_token is None
        assert run.processing_started_at is None

    def test_running_must_have_lease(self) -> None:
        run = ReviewRun(
            project_id=uuid4(),
            status=ReviewRunStatus.RUNNING,
            processing_token=uuid4(),
            processing_started_at=datetime.now(UTC),
        )
        assert run.processing_token is not None
        assert run.processing_started_at is not None

    def test_running_missing_token_raises(self) -> None:
        with pytest.raises(ValueError, match="同时有"):
            ReviewRun(
                project_id=uuid4(),
                status=ReviewRunStatus.RUNNING,
                processing_started_at=datetime.now(UTC),
                processing_token=None,
            )

    def test_pending_must_not_have_lease(self) -> None:
        with pytest.raises(ValueError, match="不得持有"):
            ReviewRun(
                project_id=uuid4(),
                status=ReviewRunStatus.PENDING,
                processing_token=uuid4(),
                processing_started_at=datetime.now(UTC),
            )

    def test_completed_must_not_have_lease(self) -> None:
        now = datetime.now(UTC)
        with pytest.raises(ValueError, match="不得持有"):
            ReviewRun(
                project_id=uuid4(),
                status=ReviewRunStatus.COMPLETED,
                completed_at=now,
                processing_token=uuid4(),
                processing_started_at=now,
            )

    def test_failed_must_not_have_lease(self) -> None:
        with pytest.raises(ValueError, match="不得持有"):
            ReviewRun(
                project_id=uuid4(),
                status=ReviewRunStatus.FAILED,
                error_code="test_err",
                error_message="fail",
                processing_token=uuid4(),
                processing_started_at=datetime.now(UTC),
            )

    def test_awaiting_review_must_not_have_lease(self) -> None:
        with pytest.raises(ValueError, match="不得持有"):
            ReviewRun(
                project_id=uuid4(),
                status=ReviewRunStatus.AWAITING_REVIEW,
                processing_token=uuid4(),
                processing_started_at=datetime.now(UTC),
            )

    def test_completed_requires_completed_at(self) -> None:
        with pytest.raises(ValueError, match="COMPLETED 状态必须有 completed_at"):
            ReviewRun(project_id=uuid4(), status=ReviewRunStatus.COMPLETED)

    def test_non_completed_no_completed_at(self) -> None:
        with pytest.raises(ValueError, match="只有 COMPLETED"):
            ReviewRun(
                project_id=uuid4(),
                status=ReviewRunStatus.PENDING,
                completed_at=datetime.now(UTC),
            )

    def test_only_failed_has_error_code(self) -> None:
        with pytest.raises(ValueError, match="只有 FAILED"):
            ReviewRun(project_id=uuid4(), status=ReviewRunStatus.PENDING, error_code="e")

    def test_only_failed_has_error_message(self) -> None:
        with pytest.raises(ValueError, match="只有 FAILED"):
            ReviewRun(project_id=uuid4(), status=ReviewRunStatus.PENDING, error_message="msg")

    def test_failed_with_error_valid(self) -> None:
        run = ReviewRun(
            project_id=uuid4(),
            status=ReviewRunStatus.FAILED,
            error_code="model_timeout",
            error_message="模型超时",
        )
        assert run.error_code == "model_timeout"

    def test_completed_clears_errors(self) -> None:
        run = ReviewRun(
            project_id=uuid4(),
            status=ReviewRunStatus.COMPLETED,
            completed_at=datetime.now(UTC),
        )
        assert run.error_code is None
        assert run.error_message is None

    def test_error_code_must_be_valid_format(self) -> None:
        with pytest.raises(ValueError, match="ASCII 小写字母开头"):
            ReviewRun(
                project_id=uuid4(),
                status=ReviewRunStatus.FAILED,
                error_code="1bad",
                error_message="msg",
            )

    def test_error_code_max_100_chars(self) -> None:
        with pytest.raises(ValueError, match="最大 100 chars"):
            ReviewRun(
                project_id=uuid4(),
                status=ReviewRunStatus.FAILED,
                error_code="e" * 101,
                error_message="m",
            )

    def test_error_message_max_512_chars(self) -> None:
        with pytest.raises(ValueError, match="最大 512 chars"):
            ReviewRun(
                project_id=uuid4(),
                status=ReviewRunStatus.FAILED,
                error_code="e",
                error_message="x" * 513,
            )

    def test_review_goal_strip(self) -> None:
        run = ReviewRun(project_id=uuid4(), review_goal="  分析认证需求  ")
        assert run.review_goal == "分析认证需求"
