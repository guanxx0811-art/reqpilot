"""Brainstorm 领域实体——Session、Message、SkillRun。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

from reqpilot.domain.brainstorm.state import ARCHIVABLE_STATUSES
from reqpilot.domain.enums import (
    BrainstormMessageRole,
    BrainstormSessionMode,
    BrainstormSessionStatus,
    SkillRunResultStatus,
    SkillRunStatus,
)
from reqpilot.domain.errors import SessionAlreadyBoundError


def _warn_bool_int(field_name: str) -> str:
    return f"{field_name} 不允许 bool"


# ── BrainstormSession ──


@dataclass(slots=True)
class BrainstormSession:
    """AI 需求助手会话。

    规则：
    - 临时会话 project_id=None, mode=EXPLORATORY。
    - 项目会话 project_id 非空, mode=PROJECT_BOUND。
    - 临时会话可通过 bind_project() 一次性绑定为项目模式，不可逆。
    - 归档/恢复通过 archive()/restore() 管理。
    """

    id: UUID = field(default_factory=uuid4)
    project_id: UUID | None = None
    mode: BrainstormSessionMode = BrainstormSessionMode.EXPLORATORY
    status: BrainstormSessionStatus = BrainstormSessionStatus.ACTIVE
    title: str = ""
    created_at: datetime | None = None
    updated_at: datetime | None = None

    def __post_init__(self) -> None:
        # id
        if not isinstance(self.id, UUID):
            raise ValueError("id 必须为 UUID")

        # project_id
        if self.project_id is not None and not isinstance(self.project_id, UUID):
            raise ValueError("project_id 必须为 UUID 或 None")

        # mode
        if not isinstance(self.mode, BrainstormSessionMode):
            raise ValueError(
                f"mode 必须为 BrainstormSessionMode，实际: {type(self.mode).__name__}"
            )

        # mode ↔ project_id 一致性
        if self.mode == BrainstormSessionMode.PROJECT_BOUND and self.project_id is None:
            raise ValueError("PROJECT_BOUND 模式必须有 project_id")
        if (
            self.mode == BrainstormSessionMode.EXPLORATORY
            and self.project_id is not None
        ):
            raise ValueError("EXPLORATORY 模式的 project_id 必须为 None")

        # status
        if not isinstance(self.status, BrainstormSessionStatus):
            raise ValueError(
                f"status 必须为 BrainstormSessionStatus，实际: {type(self.status).__name__}"
            )

        # title
        if not isinstance(self.title, str):
            raise ValueError("title 必须为 str")
        title = self.title.strip()
        if len(title) > 300:
            raise ValueError(f"title 最大 300 chars，实际: {len(title)}")
        object.__setattr__(self, "title", title)

        # created_at / updated_at
        if self.created_at is not None and not isinstance(self.created_at, datetime):
            raise ValueError("created_at 必须为 datetime 或 None")
        if self.updated_at is not None and not isinstance(self.updated_at, datetime):
            raise ValueError("updated_at 必须为 datetime 或 None")

    def bind_project(self, project_id: UUID) -> None:
        """一次性绑定项目——仅临时会话可调用，绑定后不可逆。"""
        if self.project_id is not None:
            raise SessionAlreadyBoundError(
                f"会话 {self.id} 已绑定项目 {self.project_id}，不可再次绑定"
            )
        if self.mode != BrainstormSessionMode.EXPLORATORY:
            raise SessionAlreadyBoundError("非临时会话不可绑定项目")
        if not isinstance(project_id, UUID):
            raise ValueError("project_id 必须为 UUID")
        object.__setattr__(self, "project_id", project_id)
        object.__setattr__(self, "mode", BrainstormSessionMode.PROJECT_BOUND)

    def archive(self) -> None:
        """归档会话。"""
        if self.status not in ARCHIVABLE_STATUSES:
            raise ValueError(f"当前状态 {self.status.value} 不可归档")
        object.__setattr__(self, "status", BrainstormSessionStatus.ARCHIVED)

    def restore(self) -> None:
        """恢复已归档会话。"""
        if self.status != BrainstormSessionStatus.ARCHIVED:
            raise ValueError(f"当前状态 {self.status.value} 不可恢复")
        object.__setattr__(self, "status", BrainstormSessionStatus.ACTIVE)


# ── BrainstormMessage ──


@dataclass(slots=True)
class BrainstormMessage:
    """AI 需求助手消息。

    规则：
    - session_id 必填。
    - role 为 user/assistant/system 之一。
    - content 非空。
    - sequence >= 0。
    - request_id 必填，用于幂等。
    - payload_fingerprint 用于校验重复提交。
    """

    session_id: UUID
    role: BrainstormMessageRole
    content: str
    sequence: int
    request_id: UUID

    id: UUID = field(default_factory=uuid4)
    payload_fingerprint: str = ""
    created_at: datetime | None = None

    def __post_init__(self) -> None:
        # id
        if not isinstance(self.id, UUID):
            raise ValueError("id 必须为 UUID")

        # session_id
        if not isinstance(self.session_id, UUID):
            raise ValueError("session_id 必须为 UUID")

        # role
        if not isinstance(self.role, BrainstormMessageRole):
            raise ValueError(
                f"role 必须为 BrainstormMessageRole，实际: {type(self.role).__name__}"
            )

        # content
        if not isinstance(self.content, str):
            raise ValueError("content 必须为 str")
        content = self.content.strip()
        if not content:
            raise ValueError("content 不能为空白")
        object.__setattr__(self, "content", content)

        # sequence
        if isinstance(self.sequence, bool):
            raise ValueError(_warn_bool_int("sequence"))
        if not isinstance(self.sequence, int):
            raise ValueError("sequence 必须为 int")
        if self.sequence < 0:
            raise ValueError(f"sequence 不能为负数，实际: {self.sequence}")

        # request_id
        if not isinstance(self.request_id, UUID):
            raise ValueError("request_id 必须为 UUID")

        # payload_fingerprint
        if not isinstance(self.payload_fingerprint, str):
            raise ValueError("payload_fingerprint 必须为 str")
        if len(self.payload_fingerprint) > 64:
            raise ValueError(
                f"payload_fingerprint 最大 64 chars，实际: {len(self.payload_fingerprint)}"
            )

        # created_at
        if self.created_at is not None and not isinstance(self.created_at, datetime):
            raise ValueError("created_at 必须为 datetime 或 None")


# ── SkillRun ──


@dataclass(slots=True)
class SkillRun:
    """Skill 执行记录。

    规则：
    - session_id 必填。
    - skill_name/version、prompt_version 必填。
    - request_id 用于幂等去重。
    - generation_intent_id 用于迟到结果拒绝。
    - 状态转换由 state.py 规则控制。
    """

    session_id: UUID
    skill_name: str
    skill_version: str
    prompt_version: str
    request_id: UUID
    generation_intent_id: UUID

    id: UUID = field(default_factory=uuid4)
    payload_fingerprint: str = ""
    status: SkillRunStatus = SkillRunStatus.QUEUED
    result_status: SkillRunResultStatus = SkillRunResultStatus.VALID
    model_provider: str | None = None
    model_name: str | None = None
    model_params_snapshot: dict[str, object] | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    latency_ms: int | None = None
    error_type: str | None = None
    retry_count: int = 0
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    def __post_init__(self) -> None:
        # id
        if not isinstance(self.id, UUID):
            raise ValueError("id 必须为 UUID")

        # session_id
        if not isinstance(self.session_id, UUID):
            raise ValueError("session_id 必须为 UUID")

        # skill_name
        if not isinstance(self.skill_name, str) or not self.skill_name.strip():
            raise ValueError("skill_name 不能为空白")

        # skill_version
        if not isinstance(self.skill_version, str) or not self.skill_version.strip():
            raise ValueError("skill_version 不能为空白")

        # prompt_version
        if not isinstance(self.prompt_version, str) or not self.prompt_version.strip():
            raise ValueError("prompt_version 不能为空白")

        # request_id
        if not isinstance(self.request_id, UUID):
            raise ValueError("request_id 必须为 UUID")

        # generation_intent_id
        if not isinstance(self.generation_intent_id, UUID):
            raise ValueError("generation_intent_id 必须为 UUID")

        # status
        if not isinstance(self.status, SkillRunStatus):
            raise ValueError(
                f"status 必须为 SkillRunStatus，实际: {type(self.status).__name__}"
            )

        # result_status
        if not isinstance(self.result_status, SkillRunResultStatus):
            raise ValueError(
                f"result_status 必须为 SkillRunResultStatus，"
                f"实际: {type(self.result_status).__name__}"
            )

        # retry_count
        if isinstance(self.retry_count, bool):
            raise ValueError(_warn_bool_int("retry_count"))
        if not isinstance(self.retry_count, int) or self.retry_count < 0:
            raise ValueError(f"retry_count 不能为负数，实际: {self.retry_count}")

        # optional typed fields
        for field_name in (
            "model_provider",
            "model_name",
            "error_type",
        ):
            val = getattr(self, field_name)
            if val is not None and not isinstance(val, str):
                raise ValueError(f"{field_name} 必须为 str 或 None")

        for field_name in ("input_tokens", "output_tokens", "latency_ms"):
            val = getattr(self, field_name)
            if val is not None:
                if isinstance(val, bool):
                    raise ValueError(_warn_bool_int(field_name))
                if not isinstance(val, int) or val < 0:
                    raise ValueError(f"{field_name} 不能为负数，实际: {val}")
