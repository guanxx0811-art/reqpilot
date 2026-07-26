"""ReviewRun 领域实体测试。"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from reqpilot.domain.enums import ReviewRunStatus
from reqpilot.domain.reviews.entity import ReviewRun, ReviewRunSource


class TestReviewRunConstruction:
    def test_minimal_valid(self) -> None:
        run = ReviewRun(project_id=uuid4())
        assert isinstance(run.id, UUID)
        assert run.status is ReviewRunStatus.PENDING
        assert run.review_goal is None
        assert run.processing_token is None
        assert run.processing_started_at is None
        assert run.started_at is None
        assert run.completed_at is None
        assert run.error_code is None
        assert run.error_message is None

    def test_with_review_goal(self) -> None:
        run = ReviewRun(project_id=uuid4(), review_goal="  分析认证需求  ")
        assert run.review_goal == "分析认证需求"

    def test_review_goal_max_2000_chars(self) -> None:
        goal = "a" * 2000
        run = ReviewRun(project_id=uuid4(), review_goal=goal)
        assert len(run.review_goal) == 2000  # type: ignore[arg-type]

    def test_review_goal_exceeds_2000_raises(self) -> None:
        with pytest.raises(ValueError, match="最大 2000 chars"):
            ReviewRun(project_id=uuid4(), review_goal="a" * 2001)

    def test_review_goal_blank_raises(self) -> None:
        with pytest.raises(ValueError, match="不能为空白"):
            ReviewRun(project_id=uuid4(), review_goal="   ")

    def test_status_must_be_enum(self) -> None:
        with pytest.raises(ValueError, match="ReviewRunStatus"):
            ReviewRun(project_id=uuid4(), status="pending")  # type: ignore[arg-type]

    def test_processing_lease_coherence(self) -> None:
        """token 与 started_at 必须同时为空或同时存在。"""
        with pytest.raises(ValueError, match="同时为空或同时存在"):
            ReviewRun(project_id=uuid4(), processing_token=uuid4(), processing_started_at=None)
        with pytest.raises(ValueError, match="同时为空或同时存在"):
            ReviewRun(
                project_id=uuid4(), processing_token=None, processing_started_at=datetime.now(UTC)
            )

    def test_processing_started_at_not_timezone_aware_raises(self) -> None:
        with pytest.raises(ValueError, match="timezone-aware"):
            ReviewRun(
                project_id=uuid4(),
                processing_token=uuid4(),
                processing_started_at=datetime(2026, 1, 1),
                status=ReviewRunStatus.PENDING,
            )

    def test_completed_requires_completed_at(self) -> None:
        with pytest.raises(ValueError, match="COMPLETED 状态必须有 completed_at"):
            ReviewRun(project_id=uuid4(), status=ReviewRunStatus.COMPLETED)

    def test_completed_at_not_timezone_aware_raises(self) -> None:
        with pytest.raises(ValueError, match="timezone-aware"):
            ReviewRun(
                project_id=uuid4(),
                status=ReviewRunStatus.COMPLETED,
                completed_at=datetime(2026, 1, 1),
            )

    def test_completed_status_with_valid_completed_at(self) -> None:
        now = datetime.now(UTC)
        run = ReviewRun(project_id=uuid4(), status=ReviewRunStatus.COMPLETED, completed_at=now)
        assert run.completed_at == now

    def test_started_at_timezone_aware(self) -> None:
        run = ReviewRun(project_id=uuid4(), started_at=datetime.now(UTC))
        assert run.started_at is not None
        assert run.started_at.tzinfo is not None

    def test_started_at_not_timezone_aware_raises(self) -> None:
        with pytest.raises(ValueError, match="timezone-aware"):
            ReviewRun(project_id=uuid4(), started_at=datetime(2026, 1, 1))

    def test_error_code_valid(self) -> None:
        run = ReviewRun(project_id=uuid4(), error_code="  model_timeout  ")
        assert run.error_code == "model_timeout"

    def test_error_code_strip_empty_raises(self) -> None:
        with pytest.raises(ValueError, match="不能为空白"):
            ReviewRun(project_id=uuid4(), error_code="   ")

    def test_error_code_uppercase_raises(self) -> None:
        with pytest.raises(ValueError, match="ASCII 小写"):
            ReviewRun(project_id=uuid4(), error_code="ModelTimeout")

    def test_error_code_leading_digit_raises(self) -> None:
        with pytest.raises(ValueError, match="ASCII 小写"):
            ReviewRun(project_id=uuid4(), error_code="1timeout")

    def test_error_code_exceeds_100_raises(self) -> None:
        with pytest.raises(ValueError, match="最大 100 chars"):
            ReviewRun(project_id=uuid4(), error_code="e" * 101)

    def test_error_message_max_512(self) -> None:
        msg = "x" * 512
        run = ReviewRun(project_id=uuid4(), error_message=msg)
        assert len(run.error_message) == 512  # type: ignore[arg-type]

    def test_error_message_exceeds_512_raises(self) -> None:
        with pytest.raises(ValueError, match="最大 512 chars"):
            ReviewRun(project_id=uuid4(), error_message="x" * 513)


class TestReviewRunSourceConstruction:
    def test_valid(self) -> None:
        src = ReviewRunSource(
            project_id=uuid4(),
            review_run_id=uuid4(),
            document_id=uuid4(),
            document_version_id=uuid4(),
            ordinal=0,
        )
        assert isinstance(src.id, UUID)
        assert src.ordinal == 0

    def test_ordinal_bool_raises(self) -> None:
        with pytest.raises(ValueError, match="不允许 bool"):
            ReviewRunSource(
                project_id=uuid4(),
                review_run_id=uuid4(),
                document_id=uuid4(),
                document_version_id=uuid4(),
                ordinal=True,  # type: ignore[arg-type]
            )

    def test_ordinal_negative_raises(self) -> None:
        with pytest.raises(ValueError, match=">= 0"):
            ReviewRunSource(
                project_id=uuid4(),
                review_run_id=uuid4(),
                document_id=uuid4(),
                document_version_id=uuid4(),
                ordinal=-1,
            )

    def test_frozen(self) -> None:
        src = ReviewRunSource(
            project_id=uuid4(),
            review_run_id=uuid4(),
            document_id=uuid4(),
            document_version_id=uuid4(),
            ordinal=0,
        )
        with pytest.raises(Exception):  # noqa: B017
            src.ordinal = 1  # type: ignore[misc]
