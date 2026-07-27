"""ReviewDecision domain entity — immutable human decision record."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from reqpilot.domain.reviews.entity import _assert_timezone_aware

_COMMENT_MAX_LEN = 2000
_ACTOR_ID_MAX_LEN = 128


class HumanReviewDecision(StrEnum):
    APPROVE = "approve"
    REJECT = "reject"


def _validate_comment(value: str | None) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("comment 必须为 str")
    v = value.strip()
    if not v:
        return None
    if len(v) > _COMMENT_MAX_LEN:
        raise ValueError(f"comment 最大 {_COMMENT_MAX_LEN} chars，实际: {len(v)}")
    return v


def _validate_actor_id(value: str | None) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("actor_id 必须为 str")
    v = value.strip()
    if not v:
        return None
    if len(v) > _ACTOR_ID_MAX_LEN:
        raise ValueError(f"actor_id 最大 {_ACTOR_ID_MAX_LEN} chars，实际: {len(v)}")
    return v


def _validate_decision(value: HumanReviewDecision) -> HumanReviewDecision:
    if not isinstance(value, HumanReviewDecision):
        raise ValueError(f"decision 必须为 HumanReviewDecision，实际: {type(value).__name__}")
    return value


@dataclass(frozen=True, slots=True)
class ReviewDecision:
    project_id: UUID
    review_run_id: UUID
    workflow_execution_id: UUID
    submission_id: UUID
    decision: HumanReviewDecision

    id: UUID = field(default_factory=uuid4)
    comment: str | None = None
    actor_id: str | None = None
    decided_at: datetime | None = None
    created_at: datetime | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.project_id, UUID):
            raise ValueError("project_id 必须为 UUID")
        if not isinstance(self.review_run_id, UUID):
            raise ValueError("review_run_id 必须为 UUID")
        if not isinstance(self.workflow_execution_id, UUID):
            raise ValueError("workflow_execution_id 必须为 UUID")
        if not isinstance(self.submission_id, UUID):
            raise ValueError("submission_id 必须为 UUID")
        if not isinstance(self.id, UUID):
            raise ValueError("id 必须为 UUID")

        object.__setattr__(self, "decision", _validate_decision(self.decision))
        object.__setattr__(self, "comment", _validate_comment(self.comment))
        object.__setattr__(self, "actor_id", _validate_actor_id(self.actor_id))

        if self.actor_id == "system":
            raise ValueError("actor_id 不得为 'system'")

        _assert_timezone_aware(self.decided_at, "decided_at")
        _assert_timezone_aware(self.created_at, "created_at")

    def normalized_comment(self) -> str | None:
        return _validate_comment(self.comment)

    def normalized_actor_id(self) -> str | None:
        return _validate_actor_id(self.actor_id)
