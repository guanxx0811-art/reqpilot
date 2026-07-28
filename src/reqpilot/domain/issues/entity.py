"""Issue 领域实体与不可变 link 实体。

Issue 表示 AI 分析发现的问题。标识字段创建后不可变；status 只能
OPEN → RESOLVED 或 OPEN → DISMISSED；severity 只升不降。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID, uuid4

from reqpilot.domain.enums import IssueCategory, IssueSeverity, IssueStatus

_ORIGIN_KEY_PATTERN = re.compile(r"^[a-zA-Z0-9_:][a-zA-Z0-9_\-:]{0,127}$")
_ORIGIN_KEY_MAX_LEN = 128
_TITLE_MAX_LEN = 200
_DESCRIPTION_MAX_LEN = 4000


def _assert_timezone_aware(value: datetime | None, field_name: str) -> None:
    if value is not None and value.tzinfo is None:
        raise ValueError(f"{field_name} 必须为 timezone-aware datetime")


def _validate_origin_key(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("origin_key 不能为空")
    key = value.strip()
    if len(key) > _ORIGIN_KEY_MAX_LEN:
        raise ValueError(f"origin_key 最大 {_ORIGIN_KEY_MAX_LEN} chars，实际: {len(key)}")
    if not _ORIGIN_KEY_PATTERN.fullmatch(key):
        raise ValueError(f"origin_key 只允许 ASCII 字母、数字、下划线、连字符和冒号，实际: {key!r}")
    return key


_SEVERITY_RANK: dict[IssueSeverity, int] = {
    IssueSeverity.LOW: 1,
    IssueSeverity.MEDIUM: 2,
    IssueSeverity.HIGH: 3,
    IssueSeverity.CRITICAL: 4,
}


@dataclass(frozen=True, slots=True)
class Issue:
    """AI 分析发现的业务问题。

    - id / project_id / review_run_id / category / origin_key / created_at: 创建后不可变。
    - status: OPEN → RESOLVED | DISMISSED（终态）。
    - severity: 只能提升，不能降低。
    - 不提供任意属性写入接口。
    """

    project_id: UUID
    review_run_id: UUID
    category: IssueCategory
    severity: IssueSeverity
    title: str
    description: str
    origin_key: str
    id: UUID = field(default_factory=uuid4)
    status: IssueStatus = IssueStatus.OPEN
    created_at: datetime | None = None
    updated_at: datetime | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.project_id, UUID):
            raise ValueError("project_id 必须为 UUID")
        if not isinstance(self.review_run_id, UUID):
            raise ValueError("review_run_id 必须为 UUID")
        if not isinstance(self.id, UUID):
            raise ValueError("id 必须为 UUID")
        if not isinstance(self.category, IssueCategory):
            raise ValueError(f"category 必须为 IssueCategory，实际: {type(self.category).__name__}")
        if not isinstance(self.severity, IssueSeverity):
            raise ValueError(f"severity 必须为 IssueSeverity，实际: {type(self.severity).__name__}")
        if not isinstance(self.status, IssueStatus):
            raise ValueError(f"status 必须为 IssueStatus，实际: {type(self.status).__name__}")

        # title
        if not isinstance(self.title, str) or not self.title.strip():
            raise ValueError("title 不能为空白")
        title = self.title.strip()
        if len(title) > _TITLE_MAX_LEN:
            raise ValueError(f"title 最大 {_TITLE_MAX_LEN} chars，实际: {len(title)}")
        object.__setattr__(self, "title", title)

        # description
        if not isinstance(self.description, str) or not self.description.strip():
            raise ValueError("description 不能为空白")
        desc = self.description.strip()
        if len(desc) > _DESCRIPTION_MAX_LEN:
            raise ValueError(f"description 最大 {_DESCRIPTION_MAX_LEN} chars，实际: {len(desc)}")
        object.__setattr__(self, "description", desc)

        # origin_key
        object.__setattr__(self, "origin_key", _validate_origin_key(self.origin_key))

        # timezone
        _assert_timezone_aware(self.created_at, "created_at")
        _assert_timezone_aware(self.updated_at, "updated_at")

    # -- 状态转换 --

    def resolve(self) -> Issue:
        """OPEN → RESOLVED。"""
        if self.status is not IssueStatus.OPEN:
            raise ValueError(f"仅 OPEN 可 resolve，当前: {self.status.value}")
        object.__setattr__(self, "status", IssueStatus.RESOLVED)
        object.__setattr__(self, "updated_at", datetime.now(UTC))
        return self

    def dismiss(self) -> Issue:
        """OPEN → DISMISSED。"""
        if self.status is not IssueStatus.OPEN:
            raise ValueError(f"仅 OPEN 可 dismiss，当前: {self.status.value}")
        object.__setattr__(self, "status", IssueStatus.DISMISSED)
        object.__setattr__(self, "updated_at", datetime.now(UTC))
        return self

    # -- severity --

    def escalate_severity(self, new_severity: IssueSeverity) -> Issue:
        """提升 severity。只允许提升，不允许降低或同级设置。"""
        if not isinstance(new_severity, IssueSeverity):
            raise ValueError(
                f"new_severity 必须为 IssueSeverity，实际: {type(new_severity).__name__}"
            )
        current_rank = _SEVERITY_RANK[self.severity]
        new_rank = _SEVERITY_RANK[new_severity]
        if new_rank <= current_rank:
            raise ValueError(
                f"severity 只允许提升，当前: {self.severity.value} (rank={current_rank})，"
                f"目标: {new_severity.value} (rank={new_rank})"
            )
        object.__setattr__(self, "severity", new_severity)
        object.__setattr__(self, "updated_at", datetime.now(UTC))
        return self


# ------------------------------------------------------------------ #
# 不可变 link 实体
# ------------------------------------------------------------------ #


@dataclass(frozen=True, slots=True)
class IssueRequirementVersionLink:
    """Issue 与 RequirementVersion 的 N:1 关联。

    一个 Issue 可关联多个 RequirementVersion（例如同一 requirement 的多个 version），
    但每对 (issue_id, requirement_version_id) 唯一。
    """

    project_id: UUID
    issue_id: UUID
    requirement_version_id: UUID

    def __post_init__(self) -> None:
        if not isinstance(self.project_id, UUID):
            raise ValueError("project_id 必须为 UUID")
        if not isinstance(self.issue_id, UUID):
            raise ValueError("issue_id 必须为 UUID")
        if not isinstance(self.requirement_version_id, UUID):
            raise ValueError("requirement_version_id 必须为 UUID")


@dataclass(frozen=True, slots=True)
class IssueEvidenceLink:
    """Issue 与 Evidence 的 N:M 关联。

    每对 (issue_id, evidence_id) 唯一。
    """

    project_id: UUID
    issue_id: UUID
    evidence_id: UUID

    def __post_init__(self) -> None:
        if not isinstance(self.project_id, UUID):
            raise ValueError("project_id 必须为 UUID")
        if not isinstance(self.issue_id, UUID):
            raise ValueError("issue_id 必须为 UUID")
        if not isinstance(self.evidence_id, UUID):
            raise ValueError("evidence_id 必须为 UUID")
