"""WorkOrderReviewSubmission——批次提交幂等 header。

一条 submission 对应一次 save_decisions 或 complete_review 调用。
同 submission_id 的重复调用通过 DB UNIQUE 约束 + fingerprint 比较实现幂等。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4


class SubmissionType(StrEnum):
    SAVE_DECISIONS = "save_decisions"
    COMPLETE_REVIEW = "complete_review"


@dataclass(frozen=True, slots=True)
class WorkOrderReviewSubmission:
    project_id: UUID
    work_order_id: UUID
    review_run_id: UUID
    submission_id: UUID
    submission_type: SubmissionType
    payload_fingerprint: str
    id: UUID = field(default_factory=uuid4)
    decisions_count: int = 0
    actor_id: str | None = None
    created_at: datetime | None = None
    completed_at: datetime | None = None

    def __post_init__(self) -> None:
        _validate_uuid(self.project_id, "project_id")
        _validate_uuid(self.work_order_id, "work_order_id")
        _validate_uuid(self.review_run_id, "review_run_id")
        _validate_uuid(self.submission_id, "submission_id")
        _validate_uuid(self.id, "id")

        if not isinstance(self.submission_type, SubmissionType):
            raise ValueError(
                "submission_type 必须为 SubmissionType，"
                f"实际: {type(self.submission_type).__name__}"
            )

        if not self.payload_fingerprint or not self.payload_fingerprint.strip():
            raise ValueError("payload_fingerprint 不能为空")
        object.__setattr__(self, "payload_fingerprint", self.payload_fingerprint.strip())

        if isinstance(self.decisions_count, bool):
            raise ValueError("decisions_count 不允许 bool")
        if not isinstance(self.decisions_count, int):
            raise ValueError("decisions_count 必须为 int")
        if self.decisions_count < 0:
            raise ValueError("decisions_count 必须 >= 0")

        if self.actor_id is not None:
            ai = self.actor_id.strip()
            if not ai:
                object.__setattr__(self, "actor_id", None)
            elif len(ai) > 128:
                raise ValueError(f"actor_id 最大 128 chars，实际: {len(ai)}")
            else:
                object.__setattr__(self, "actor_id", ai)

        if self.created_at is not None and self.created_at.tzinfo is None:
            raise ValueError("created_at 必须为 timezone-aware datetime")
        if self.completed_at is not None and self.completed_at.tzinfo is None:
            raise ValueError("completed_at 必须为 timezone-aware datetime")


def _validate_uuid(value: UUID | None, field_name: str) -> None:
    if value is None:
        raise ValueError(f"{field_name} 不能为 None")
    if not isinstance(value, UUID):
        raise ValueError(f"{field_name} 必须为 UUID，实际: {type(value).__name__}")
