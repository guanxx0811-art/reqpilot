"""ReviewRun 与 ReviewRunSource 领域实体。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

from reqpilot.domain.enums import ReviewRunStatus

_ERROR_CODE_PATTERN = re.compile(r"^[a-z][a-z0-9_-]{0,99}$")
_ERROR_CODE_MAX_LEN = 100
_ERROR_MESSAGE_MAX_LEN = 512


def validate_error_code(value: str | None) -> str | None:
    """Domain 层 error_code 校验，供 Entity 与 Repository 复用。

    返回 strip 后的合法值，或 None。非法值或 blank 抛 ValueError。
    """
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("error_code 必须为 str")
    code = value.strip()
    if not code:
        raise ValueError("error_code 不能为空白")
    if len(code) > _ERROR_CODE_MAX_LEN:
        raise ValueError(f"error_code 最大 {_ERROR_CODE_MAX_LEN} chars，实际: {len(code)}")
    if not _ERROR_CODE_PATTERN.fullmatch(code):
        raise ValueError(
            f"error_code 只允许 ASCII 小写字母开头 + 小写字母/数字/下划线/连字符，"
            f"最大 {_ERROR_CODE_MAX_LEN} chars，实际: {code!r}"
        )
    return code


def validate_error_message(value: str | None) -> str | None:
    """Domain 层 error_message 校验，供 Entity 与 Repository 复用。

    返回 strip 后的合法值，或 None。非法值或 blank 抛 ValueError。
    """
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("error_message 必须为 str")
    msg = value.strip()
    if not msg:
        raise ValueError("error_message 不能为空白")
    if len(msg) > _ERROR_MESSAGE_MAX_LEN:
        raise ValueError(f"error_message 最大 {_ERROR_MESSAGE_MAX_LEN} chars，实际: {len(msg)}")
    return msg


def _assert_timezone_aware(value: datetime | None, field_name: str) -> None:
    """如存在则必须 timezone-aware。"""
    if value is not None and value.tzinfo is None:
        raise ValueError(f"{field_name} 必须为 timezone-aware datetime")


@dataclass(slots=True)
class ReviewRun:
    """一次需求评审执行记录。

    规则：
    - 仅 PENDING 可创建。
    - 仅 RUNNING 持有 processing_token + processing_started_at。
    - COMPLETED 必须有 completed_at，无错误字段。
    - FAILED 必须同时有 error_code 和 error_message。
    - 非 FAILED 不得有 error code/message。
    """

    project_id: UUID
    id: UUID = field(default_factory=uuid4)
    work_order_id: UUID | None = None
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

        # ── work_order_id ──
        if self.work_order_id is not None:
            if not isinstance(self.work_order_id, UUID):
                raise ValueError("work_order_id 必须为 UUID 或 None")

        if self.review_goal is not None:
            goal = self.review_goal.strip()
            if not goal:
                raise ValueError("review_goal 如提供则不能为空白")
            if len(goal) > 2000:
                raise ValueError(f"review_goal 最大 2000 chars，实际: {len(goal)}")
            object.__setattr__(self, "review_goal", goal)

        if not isinstance(self.status, ReviewRunStatus):
            raise ValueError(f"status 必须为 ReviewRunStatus，实际: {type(self.status).__name__}")

        is_running = self.status is ReviewRunStatus.RUNNING
        is_completed = self.status is ReviewRunStatus.COMPLETED
        is_failed = self.status is ReviewRunStatus.FAILED

        has_token = self.processing_token is not None
        has_started = self.processing_started_at is not None

        # Lease 只属于 RUNNING
        if is_running:
            if not has_token or not has_started:
                raise ValueError("RUNNING 状态必须同时有 processing_token 和 processing_started_at")
            if not isinstance(self.processing_token, UUID):
                raise ValueError("processing_token 必须为 UUID")
        else:
            if has_token or has_started:
                raise ValueError(
                    f"{self.status.value} 状态不得持有 processing_token 或 processing_started_at"
                )

        if has_started:
            _assert_timezone_aware(self.processing_started_at, "processing_started_at")

        # completed_at
        if is_completed:
            if self.completed_at is None:
                raise ValueError("COMPLETED 状态必须有 completed_at")
            _assert_timezone_aware(self.completed_at, "completed_at")
        else:
            if self.completed_at is not None:
                raise ValueError(
                    f"只有 COMPLETED 状态可以有 completed_at，当前: {self.status.value}"
                )

        # started_at
        _assert_timezone_aware(self.started_at, "started_at")

        # error fields
        if is_failed:
            if self.error_code is None:
                raise ValueError("FAILED 状态必须有 error_code")
            if self.error_message is None:
                raise ValueError("FAILED 状态必须有 error_message")
            object.__setattr__(self, "error_code", validate_error_code(self.error_code))
            object.__setattr__(self, "error_message", validate_error_message(self.error_message))
        else:
            if self.error_code is not None:
                raise ValueError(f"只有 FAILED 状态可以有 error_code，当前: {self.status.value}")
            if self.error_message is not None:
                raise ValueError(f"只有 FAILED 状态可以有 error_message，当前: {self.status.value}")

        # timezone checks
        _assert_timezone_aware(self.created_at, "created_at")
        _assert_timezone_aware(self.updated_at, "updated_at")

    @classmethod
    def for_create(
        cls,
        *,
        project_id: UUID,
        review_goal: str | None = None,
        work_order_id: UUID | None = None,
    ) -> ReviewRun:
        """创建 PENDING ReviewRun 的工厂方法——仅允许 PENDING 且无 lease/错误。"""
        return cls(
            project_id=project_id,
            status=ReviewRunStatus.PENDING,
            review_goal=review_goal,
            work_order_id=work_order_id,
            processing_token=None,
            processing_started_at=None,
            started_at=None,
            completed_at=None,
            error_code=None,
            error_message=None,
        )


@dataclass(frozen=True, slots=True)
class ReviewRunSource:
    """一次 ReviewRun 选择的不可变文档版本集合。"""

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
        _assert_timezone_aware(self.created_at, "created_at")
