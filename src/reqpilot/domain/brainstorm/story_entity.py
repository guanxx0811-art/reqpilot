"""User Story 领域实体——GenerationBatch、UserStory、UserStoryVersion、UserStorySourceRef。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

from reqpilot.domain.enums import (
    GenerationBatchStatus,
    GenerationKind,
    StoryChangeSource,
    StoryStatus,
)


@dataclass(slots=True)
class GenerationBatch:
    """一次 User Story 生成批次——不可修改的审计记录。"""

    session_id: UUID
    skill_run_id: UUID
    request_id: UUID
    generation_intent_id: UUID
    batch_number: int
    generation_kind: GenerationKind
    story_count: int

    id: UUID = field(default_factory=uuid4)
    project_id: UUID | None = None
    source_conclusion_snapshot: list[dict[str, object]] = field(default_factory=list)
    unresolved_summary: dict[str, object] = field(default_factory=dict)
    assumptions_acknowledged: bool = False
    status: GenerationBatchStatus = GenerationBatchStatus.COMPLETED
    payload_fingerprint: str = ""
    created_at: datetime | None = None
    created_by: UUID | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.id, UUID):
            raise ValueError("id 必须为 UUID")
        if not isinstance(self.session_id, UUID):
            raise ValueError("session_id 必须为 UUID")
        if not isinstance(self.skill_run_id, UUID):
            raise ValueError("skill_run_id 必须为 UUID")
        if not isinstance(self.generation_kind, GenerationKind):
            raise ValueError(
                f"generation_kind 必须为 GenerationKind，"
                f"实际: {type(self.generation_kind).__name__}"
            )
        if not isinstance(self.batch_number, int) or self.batch_number < 1:
            raise ValueError(f"batch_number 必须 >= 1，实际: {self.batch_number}")
        if not isinstance(self.story_count, int) or self.story_count < 1:
            raise ValueError(f"story_count 必须 >= 1，实际: {self.story_count}")


@dataclass(slots=True)
class UserStory:
    """User Story 聚合根——身份和生命周期状态。"""

    session_id: UUID
    origin_batch_id: UUID | None
    story_number: int

    id: UUID = field(default_factory=uuid4)
    project_id: UUID | None = None
    status: StoryStatus = StoryStatus.DRAFT
    adopted_version_id: UUID | None = None
    row_version: int = 0
    contains_assumptions: bool = False
    created_at: datetime | None = None
    updated_at: datetime | None = None
    discarded_at: datetime | None = None
    created_by: UUID | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.id, UUID):
            raise ValueError("id 必须为 UUID")
        if not isinstance(self.session_id, UUID):
            raise ValueError("session_id 必须为 UUID")
        if self.origin_batch_id is not None and not isinstance(self.origin_batch_id, UUID):
            raise ValueError("origin_batch_id 必须为 UUID 或 None")
        if not isinstance(self.status, StoryStatus):
            raise ValueError(f"status 必须为 StoryStatus，实际: {type(self.status).__name__}")
        if isinstance(self.row_version, bool):
            raise ValueError("row_version 不允许 bool")
        if not isinstance(self.row_version, int) or self.row_version < 0:
            raise ValueError(f"row_version 必须 >= 0，实际: {self.row_version}")
        if not isinstance(self.story_number, int) or self.story_number < 1:
            raise ValueError(f"story_number 必须 >= 1，实际: {self.story_number}")

    def adopt_version(self, version_id: UUID) -> None:
        """显式采用版本——调用前由 service 校验 version 属于此 Story。"""
        if not isinstance(version_id, UUID):
            raise ValueError("version_id 必须为 UUID")
        if self.discarded_at is not None:
            raise ValueError("已废弃 Story 不可 adopt 版本")
        object.__setattr__(self, "adopted_version_id", version_id)
        object.__setattr__(self, "row_version", self.row_version + 1)

    def confirm(self) -> None:
        """确认 Story——要求已存在 adopted version。"""
        if self.adopted_version_id is None:
            raise ValueError("confirm 需要 adopted_version_id")
        if self.discarded_at is not None:
            raise ValueError("已废弃 Story 不可 confirm")
        if self.status == StoryStatus.CONFIRMED:
            raise ValueError("Story 已确认")
        object.__setattr__(self, "status", StoryStatus.CONFIRMED)

    def discard(self) -> None:
        """软废弃 Story。"""
        if self.discarded_at is not None:
            raise ValueError("Story 已废弃")
        object.__setattr__(self, "discarded_at", datetime.now())


@dataclass(slots=True)
class UserStoryVersion:
    """UserStory 的不可变版本——每次生成、编辑、调整创建新版本。"""

    story_id: UUID
    version_number: int
    title: str
    user_role: str
    goal: str
    business_value: str
    change_source: StoryChangeSource

    id: UUID = field(default_factory=uuid4)
    description: str = ""
    acceptance_criteria: list[str] = field(default_factory=list)
    business_rules: list[str] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)
    dependencies: list[str] = field(default_factory=list)
    risks: list[str] = field(default_factory=list)
    priority: str | None = None
    change_reason: str = ""
    source_batch_id: UUID | None = None
    source_skill_run_id: UUID | None = None
    source_story_ids: list[UUID] | None = None
    created_at: datetime | None = None
    created_by: UUID | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.story_id, UUID):
            raise ValueError("story_id 必须为 UUID")
        if not isinstance(self.version_number, int) or self.version_number < 1:
            raise ValueError(f"version_number 必须 >= 1，实际: {self.version_number}")
        if not self.title.strip():
            raise ValueError("title 不能为空白")
        if not self.user_role.strip():
            raise ValueError("user_role 不能为空白")
        if not self.goal.strip():
            raise ValueError("goal 不能为空白")
        if not self.business_value.strip():
            raise ValueError("business_value 不能为空白")
        if not isinstance(self.change_source, StoryChangeSource):
            raise ValueError(
                f"change_source 必须为 StoryChangeSource，实际: {type(self.change_source).__name__}"
            )
        if len(self.acceptance_criteria) == 0:
            raise ValueError("acceptance_criteria 至少一条")
        for item in self.acceptance_criteria:
            if not isinstance(item, str) or not item.strip():
                raise ValueError("acceptance_criteria 每项必须为非空字符串")
        for array_field in ("business_rules", "assumptions", "dependencies", "risks"):
            arr = getattr(self, array_field)
            for item in arr:
                if not isinstance(item, str) or not item.strip():
                    raise ValueError(f"{array_field} 每项必须为非空字符串")


@dataclass(slots=True)
class UserStorySourceRef:
    """字段级来源引用——不可变，属于具体 StoryVersion。"""

    story_version_id: UUID
    field_name: str
    source_type: str
    source_id: UUID

    id: UUID = field(default_factory=uuid4)
    source_version_id: UUID | None = None
    message_id: UUID | None = None
    conclusion_item_id: UUID | None = None
    conclusion_revision_id: UUID | None = None
    display_label: str = ""
    locator: str | None = None
    is_inference: bool = False
    unavailable_snapshot: dict[str, object] | None = None
    created_at: datetime | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.story_version_id, UUID):
            raise ValueError("story_version_id 必须为 UUID")
        if not self.field_name.strip():
            raise ValueError("field_name 不能为空白")
        if not self.source_type.strip():
            raise ValueError("source_type 不能为空白")
        if not isinstance(self.source_id, UUID):
            raise ValueError("source_id 必须为 UUID")
