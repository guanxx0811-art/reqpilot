"""ReviewDecision domain entity tests."""

from __future__ import annotations

import dataclasses
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from reqpilot.domain.reviews.review_decision import (
    HumanReviewDecision,
    ReviewDecision,
)


class TestHumanReviewDecision:
    def test_approve_value(self) -> None:
        assert HumanReviewDecision.APPROVE.value == "approve"

    def test_reject_value(self) -> None:
        assert HumanReviewDecision.REJECT.value == "reject"

    def test_from_string(self) -> None:
        assert HumanReviewDecision("approve") is HumanReviewDecision.APPROVE
        assert HumanReviewDecision("reject") is HumanReviewDecision.REJECT

    def test_reject_unknown_value(self) -> None:
        with pytest.raises(ValueError):
            HumanReviewDecision("request_changes")

    def test_reject_empty_string(self) -> None:
        with pytest.raises(ValueError):
            HumanReviewDecision("")


class TestReviewDecisionConstruction:
    def test_minimal_approve(self) -> None:
        d = ReviewDecision(
            project_id=uuid4(),
            review_run_id=uuid4(),
            workflow_execution_id=uuid4(),
            submission_id=uuid4(),
            decision=HumanReviewDecision.APPROVE,
        )
        assert d.decision is HumanReviewDecision.APPROVE
        assert d.comment is None
        assert d.actor_id is None

    def test_minimal_reject(self) -> None:
        d = ReviewDecision(
            project_id=uuid4(),
            review_run_id=uuid4(),
            workflow_execution_id=uuid4(),
            submission_id=uuid4(),
            decision=HumanReviewDecision.REJECT,
        )
        assert d.decision is HumanReviewDecision.REJECT

    def test_reject_non_enum_decision(self) -> None:
        with pytest.raises(ValueError):
            ReviewDecision(
                project_id=uuid4(),
                review_run_id=uuid4(),
                workflow_execution_id=uuid4(),
                submission_id=uuid4(),
                decision="approve",  # type: ignore[arg-type]
            )

    def test_reject_non_uuid_project_id(self) -> None:
        with pytest.raises(ValueError):
            ReviewDecision(
                project_id="not-a-uuid",  # type: ignore[arg-type]
                review_run_id=uuid4(),
                workflow_execution_id=uuid4(),
                submission_id=uuid4(),
                decision=HumanReviewDecision.APPROVE,
            )


class TestCommentValidation:
    def test_strip_and_store(self) -> None:
        d = ReviewDecision(
            project_id=uuid4(),
            review_run_id=uuid4(),
            workflow_execution_id=uuid4(),
            submission_id=uuid4(),
            decision=HumanReviewDecision.APPROVE,
            comment="  同意  ",
        )
        assert d.comment == "同意"

    def test_blank_becomes_none(self) -> None:
        d = ReviewDecision(
            project_id=uuid4(),
            review_run_id=uuid4(),
            workflow_execution_id=uuid4(),
            submission_id=uuid4(),
            decision=HumanReviewDecision.APPROVE,
            comment="   ",
        )
        assert d.comment is None

    def test_2000_chars_allowed(self) -> None:
        c = "a" * 2000
        d = ReviewDecision(
            project_id=uuid4(),
            review_run_id=uuid4(),
            workflow_execution_id=uuid4(),
            submission_id=uuid4(),
            decision=HumanReviewDecision.APPROVE,
            comment=c,
        )
        assert len(d.comment) == 2000  # type: ignore[arg-type]

    def test_2001_chars_rejected(self) -> None:
        c = "a" * 2001
        with pytest.raises(ValueError, match="comment 最大 2000"):
            ReviewDecision(
                project_id=uuid4(),
                review_run_id=uuid4(),
                workflow_execution_id=uuid4(),
                submission_id=uuid4(),
                decision=HumanReviewDecision.APPROVE,
                comment=c,
            )

    def test_none_comment_ok(self) -> None:
        d = ReviewDecision(
            project_id=uuid4(),
            review_run_id=uuid4(),
            workflow_execution_id=uuid4(),
            submission_id=uuid4(),
            decision=HumanReviewDecision.APPROVE,
            comment=None,
        )
        assert d.comment is None

    def test_non_string_comment(self) -> None:
        with pytest.raises(ValueError, match="comment 必须为 str"):
            ReviewDecision(
                project_id=uuid4(),
                review_run_id=uuid4(),
                workflow_execution_id=uuid4(),
                submission_id=uuid4(),
                decision=HumanReviewDecision.APPROVE,
                comment=123,  # type: ignore[arg-type]
            )


class TestActorIdValidation:
    def test_strip_and_store(self) -> None:
        d = ReviewDecision(
            project_id=uuid4(),
            review_run_id=uuid4(),
            workflow_execution_id=uuid4(),
            submission_id=uuid4(),
            decision=HumanReviewDecision.APPROVE,
            actor_id="  phoenix  ",
        )
        assert d.actor_id == "phoenix"

    def test_blank_becomes_none(self) -> None:
        d = ReviewDecision(
            project_id=uuid4(),
            review_run_id=uuid4(),
            workflow_execution_id=uuid4(),
            submission_id=uuid4(),
            decision=HumanReviewDecision.APPROVE,
            actor_id="   ",
        )
        assert d.actor_id is None

    def test_128_chars_allowed(self) -> None:
        a = "a" * 128
        d = ReviewDecision(
            project_id=uuid4(),
            review_run_id=uuid4(),
            workflow_execution_id=uuid4(),
            submission_id=uuid4(),
            decision=HumanReviewDecision.APPROVE,
            actor_id=a,
        )
        assert len(d.actor_id) == 128  # type: ignore[arg-type]

    def test_129_chars_rejected(self) -> None:
        a = "a" * 129
        with pytest.raises(ValueError, match="actor_id 最大 128"):
            ReviewDecision(
                project_id=uuid4(),
                review_run_id=uuid4(),
                workflow_execution_id=uuid4(),
                submission_id=uuid4(),
                decision=HumanReviewDecision.APPROVE,
                actor_id=a,
            )

    def test_system_rejected(self) -> None:
        with pytest.raises(ValueError, match="actor_id 不得为 'system'"):
            ReviewDecision(
                project_id=uuid4(),
                review_run_id=uuid4(),
                workflow_execution_id=uuid4(),
                submission_id=uuid4(),
                decision=HumanReviewDecision.APPROVE,
                actor_id="system",
            )


class TestTimezone:
    def test_naive_decided_at_rejected(self) -> None:
        naive = datetime(2026, 7, 28, 12, 0, 0)
        with pytest.raises(ValueError, match="decided_at 必须为 timezone-aware"):
            ReviewDecision(
                project_id=uuid4(),
                review_run_id=uuid4(),
                workflow_execution_id=uuid4(),
                submission_id=uuid4(),
                decision=HumanReviewDecision.APPROVE,
                decided_at=naive,
            )

    def test_aware_decided_at_accepted(self) -> None:
        aware = datetime.now(UTC)
        d = ReviewDecision(
            project_id=uuid4(),
            review_run_id=uuid4(),
            workflow_execution_id=uuid4(),
            submission_id=uuid4(),
            decision=HumanReviewDecision.APPROVE,
            decided_at=aware,
        )
        assert d.decided_at == aware

    def test_naive_created_at_rejected(self) -> None:
        naive = datetime(2026, 7, 28, 12, 0, 0)
        with pytest.raises(ValueError, match="created_at 必须为 timezone-aware"):
            ReviewDecision(
                project_id=uuid4(),
                review_run_id=uuid4(),
                workflow_execution_id=uuid4(),
                submission_id=uuid4(),
                decision=HumanReviewDecision.APPROVE,
                created_at=naive,
            )


class TestImmutability:
    def test_cannot_set_decision(self) -> None:
        d = ReviewDecision(
            project_id=uuid4(),
            review_run_id=uuid4(),
            workflow_execution_id=uuid4(),
            submission_id=uuid4(),
            decision=HumanReviewDecision.APPROVE,
        )
        with pytest.raises(dataclasses.FrozenInstanceError):
            d.decision = HumanReviewDecision.REJECT  # type: ignore[misc]

    def test_cannot_set_comment(self) -> None:
        d = ReviewDecision(
            project_id=uuid4(),
            review_run_id=uuid4(),
            workflow_execution_id=uuid4(),
            submission_id=uuid4(),
            decision=HumanReviewDecision.APPROVE,
        )
        with pytest.raises(dataclasses.FrozenInstanceError):
            d.comment = "new"  # type: ignore[misc]


class TestNormalizedMethods:
    def test_normalized_comment_blank_to_none(self) -> None:
        d = ReviewDecision(
            project_id=uuid4(),
            review_run_id=uuid4(),
            workflow_execution_id=uuid4(),
            submission_id=uuid4(),
            decision=HumanReviewDecision.APPROVE,
            comment=None,
        )
        assert d.normalized_comment() is None

    def test_normalized_comment_strips(self) -> None:
        d = ReviewDecision(
            project_id=uuid4(),
            review_run_id=uuid4(),
            workflow_execution_id=uuid4(),
            submission_id=uuid4(),
            decision=HumanReviewDecision.APPROVE,
            comment="  ok  ",
        )
        assert d.normalized_comment() == "ok"

    def test_normalized_actor_id_blank_to_none(self) -> None:
        d = ReviewDecision(
            project_id=uuid4(),
            review_run_id=uuid4(),
            workflow_execution_id=uuid4(),
            submission_id=uuid4(),
            decision=HumanReviewDecision.APPROVE,
            actor_id=None,
        )
        assert d.normalized_actor_id() is None
