"""ReviewRun 与 ReviewRunSource 领域实体。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

from reqpilot.domain.enums import ReviewRunStatus

_ERROR_CODE_PATTERN = re.compile(r"^[a-z][a-z0-9_-]{0,99}$")


@dataclass(slots=True)
class ReviewRun:
    """一次需求评审执行记录。

    processing_token + processing_started_at 是 processing lease，
    不表示持久业务状态。stale 由调用方按 timeout 判断。
    """

    project_id: UUID
    id: UUID = field(default_factory=uuid4)
    review_goal: str | None = None
    status: ReviewRunStatus = ReviewRunStatus.PENDING
    processing_token: UUID | None = None
    processing_started_at: datetime | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    error_code: str | None = None
    error_message: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.project_id, UUID):
            raise ValueError("project_id 必须为 UUID")
        if not isinstance(self.id, UUID):
            raise ValueError("id 必须为 UUID")

        if self.review_goal is not None:
            goal = self.review_goal.strip()
            if not goal:
                raise ValueError("review_goal 如提供则不能为空白")
            if len(goal) > 2000:
                raise ValueError(f"review_goal 最大 2000 chars，实际: {len(goal)}")
            object.__setattr__(self, "review_goal", goal)

        if not isinstance(self.status, ReviewRunStatus):
            raise ValueError(f"status 必须为 ReviewRunStatus，实际: {type(self.status).__name__}")

        # processing lease coherence
        has_token = self.processing_token is not None
        has_started = self.processing_started_at is not None
        if has_token != has_started:
            raise ValueError("processing_token 与 processing_started_at 必须同时为空或同时存在")
        if has_token and not isinstance(self.processing_token, UUID):
            raise ValueError("processing_token 必须为 UUID")
        if has_started and (
            not isinstance(self.processing_started_at, datetime)
            or self.processing_started_at.tzinfo is None
        ):
            raise ValueError("processing_started_at 必须为 timezone-aware datetime")

        # terminal timestamp constraints
        if self.status is ReviewRunStatus.COMPLETED:
            if self.completed_at is None:
                raise ValueError("COMPLETED 状态必须有 completed_at")
        if self.completed_at is not None:
            if not isinstance(self.completed_at, datetime) or self.completed_at.tzinfo is None:
                raise ValueError("completed_at 必须为 timezone-aware datetime")

        if self.started_at is not None and (
            not isinstance(self.started_at, datetime) or self.started_at.tzinfo is None
        ):
            raise ValueError("started_at 必须为 timezone-aware datetime")

        # error_code validation
        if self.error_code is not None:
            code = self.error_code.strip()
            if not code:
                raise ValueError("error_code 如提供则不能为空白")
            if not _ERROR_CODE_PATTERN.fullmatch(code):
                raise ValueError(
                    f"error_code 只允许 ASCII 小写字母、数字、下划线和连字符，"
                    f"首字符为小写字母，最大 100 chars，实际: {code!r}"
                )
            if len(code) > 100:
                raise ValueError(f"error_code 最大 100 chars，实际: {len(code)}")
            object.__setattr__(self, "error_code", code)

        # error_message validation
        if self.error_message is not None:
            msg = self.error_message.strip()
            if not msg:
                raise ValueError("error_message 如提供则不能为空白")
            if len(msg) > 512:
                raise ValueError(f"error_message 最大 512 chars，实际: {len(msg)}")
            object.__setattr__(self, "error_message", msg)


@dataclass(frozen=True, slots=True)
class ReviewRunSource:
    """一次 ReviewRun 选择的不可变文档版本集合。

    关联创建后不可修改。同一 run 内 document_version_id 和 ordinal 分别不可重复。
    """

    project_id: UUID
    review_run_id: UUID
    document_id: UUID
    document_version_id: UUID
    ordinal: int
    id: UUID = field(default_factory=uuid4)
    created_at: datetime | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.project_id, UUID):
            raise ValueError("project_id 必须为 UUID")
        if not isinstance(self.review_run_id, UUID):
            raise ValueError("review_run_id 必须为 UUID")
        if not isinstance(self.document_id, UUID):
            raise ValueError("document_id 必须为 UUID")
        if not isinstance(self.document_version_id, UUID):
            raise ValueError("document_version_id 必须为 UUID")
        if isinstance(self.ordinal, bool):
            raise ValueError("ordinal 不允许 bool")
        if not isinstance(self.ordinal, int):
            raise ValueError("ordinal 必须为 int")
        if self.ordinal < 0:
            raise ValueError("ordinal 必须 >= 0")
        if not isinstance(self.id, UUID):
            raise ValueError("id 必须为 UUID")
