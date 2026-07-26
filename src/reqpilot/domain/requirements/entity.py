"""Requirement 与 RequirementVersion 领域实体。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

from reqpilot.domain.enums import RequirementStatus, RequirementType, RiskLevel

_ORIGIN_KEY_PATTERN = re.compile(r"^[a-zA-Z0-9_:][a-zA-Z0-9_\-:]{0,127}$")


@dataclass(slots=True)
class Requirement:
    """稳定业务身份——不保存完整文本快照。

    业务内容来自 current RequirementVersion。
    origin_key 由系统确定性生成，模型不得生成数据库 ID。
    """

    project_id: UUID
    origin_key: str
    id: UUID = field(default_factory=uuid4)
    created_by_review_run_id: UUID | None = None
    status: RequirementStatus = RequirementStatus.DRAFT
    current_version: int = 1
    created_at: datetime | None = None
    updated_at: datetime | None = None
    deleted_at: datetime | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.project_id, UUID):
            raise ValueError("project_id 必须为 UUID")
        if not isinstance(self.id, UUID):
            raise ValueError("id 必须为 UUID")

        if not isinstance(self.origin_key, str) or not self.origin_key.strip():
            raise ValueError("origin_key 不能为空")
        key = self.origin_key.strip()
        if not _ORIGIN_KEY_PATTERN.fullmatch(key):
            raise ValueError(
                f"origin_key 只允许 ASCII 字母、数字、下划线、连字符和冒号，"
                f"最大 128 chars，实际: {key!r}"
            )
        if len(key) > 128:
            raise ValueError(f"origin_key 最大 128 chars，实际: {len(key)}")
        object.__setattr__(self, "origin_key", key)

        if self.created_by_review_run_id is not None and not isinstance(
            self.created_by_review_run_id, UUID
        ):
            raise ValueError("created_by_review_run_id 必须为 UUID 或 None")

        if not isinstance(self.status, RequirementStatus):
            raise ValueError(f"status 必须为 RequirementStatus，实际: {type(self.status).__name__}")

        if isinstance(self.current_version, bool):
            raise ValueError("current_version 不允许 bool")
        if not isinstance(self.current_version, int):
            raise ValueError("current_version 必须为 int")
        if self.current_version < 1:
            raise ValueError("current_version 必须 >= 1")


@dataclass(frozen=True, slots=True)
class RequirementVersion:
    """不可变完整业务快照——创建后不可修改。

    保存一次 ReviewRun 产生的完整需求内容，不保存 provider response 或 prompt 全文。
    """

    project_id: UUID
    requirement_id: UUID
    version_number: int
    title: str
    requirement_type: RequirementType
    id: UUID = field(default_factory=uuid4)
    review_run_id: UUID | None = None
    description: str | None = None
    user_role: str | None = None
    scenario: str | None = None
    expected_behavior: str | None = None
    business_rules: tuple[str, ...] = ()
    acceptance_criteria: tuple[str, ...] = ()
    risk_level: RiskLevel = RiskLevel.MEDIUM
    confidence: float | None = None
    created_at: datetime | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.project_id, UUID):
            raise ValueError("project_id 必须为 UUID")
        if not isinstance(self.requirement_id, UUID):
            raise ValueError("requirement_id 必须为 UUID")
        if not isinstance(self.id, UUID):
            raise ValueError("id 必须为 UUID")

        if isinstance(self.version_number, bool):
            raise ValueError("version_number 不允许 bool")
        if not isinstance(self.version_number, int):
            raise ValueError("version_number 必须为 int")
        if self.version_number < 1:
            raise ValueError("version_number 必须 >= 1")

        # title
        if not isinstance(self.title, str):
            raise ValueError("title 必须为 str")
        title = self.title.strip()
        if not title:
            raise ValueError("title 不能为空白")
        if len(title) > 200:
            raise ValueError(f"title 最大 200 chars，实际: {len(title)}")
        object.__setattr__(self, "title", title)

        if not isinstance(self.requirement_type, RequirementType):
            raise ValueError(
                f"requirement_type 必须为 RequirementType，"
                f"实际: {type(self.requirement_type).__name__}"
            )

        if self.review_run_id is not None and not isinstance(self.review_run_id, UUID):
            raise ValueError("review_run_id 必须为 UUID 或 None")

        # optional text fields
        if self.description is not None:
            desc = self.description.strip()
            if not desc:
                object.__setattr__(self, "description", None)
            else:
                if len(desc) > 4000:
                    raise ValueError(f"description 最大 4000 chars，实际: {len(desc)}")
                object.__setattr__(self, "description", desc)

        if self.user_role is not None:
            ur = self.user_role.strip()
            if not ur:
                object.__setattr__(self, "user_role", None)
            else:
                if len(ur) > 200:
                    raise ValueError(f"user_role 最大 200 chars，实际: {len(ur)}")
                object.__setattr__(self, "user_role", ur)

        if self.scenario is not None:
            sc = self.scenario.strip()
            if not sc:
                object.__setattr__(self, "scenario", None)
            else:
                if len(sc) > 2000:
                    raise ValueError(f"scenario 最大 2000 chars，实际: {len(sc)}")
                object.__setattr__(self, "scenario", sc)

        if self.expected_behavior is not None:
            eb = self.expected_behavior.strip()
            if not eb:
                object.__setattr__(self, "expected_behavior", None)
            else:
                if len(eb) > 4000:
                    raise ValueError(f"expected_behavior 最大 4000 chars，实际: {len(eb)}")
                object.__setattr__(self, "expected_behavior", eb)

        # business_rules: list → validated frozen tuple
        br = _validate_string_list(self.business_rules, "business_rules", 50, 1000)
        object.__setattr__(self, "business_rules", br)

        # acceptance_criteria: list → validated frozen tuple
        ac = _validate_string_list(self.acceptance_criteria, "acceptance_criteria", 50, 1000)
        object.__setattr__(self, "acceptance_criteria", ac)

        if not isinstance(self.risk_level, RiskLevel):
            raise ValueError(f"risk_level 必须为 RiskLevel，实际: {type(self.risk_level).__name__}")

        # confidence
        if self.confidence is not None:
            if isinstance(self.confidence, bool):
                raise ValueError("confidence 不允许 bool")
            if not isinstance(self.confidence, int | float):
                raise ValueError(f"confidence 必须为数值，实际: {type(self.confidence).__name__}")
            c = float(self.confidence)
            import math

            if not math.isfinite(c):
                raise ValueError("confidence 必须为有限数值")
            if not (0.0 <= c <= 1.0):
                raise ValueError(f"confidence 必须在 0.0-1.0，实际: {c}")
            object.__setattr__(self, "confidence", c)


def _validate_string_list(
    value: object,
    field_name: str,
    max_items: int,
    max_len: int,
) -> tuple[str, ...]:
    """校验字符串序列：非空、去重检测、长度边界。返回不可变 tuple。"""
    from collections.abc import Sequence

    if not isinstance(value, Sequence) or isinstance(value, str):
        raise ValueError(f"{field_name} 必须为序列")
    result: list[str] = []
    seen: set[str] = set()
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise ValueError(f"{field_name} 每项必须为非空白字符串")
        cleaned = item.strip()
        if len(cleaned) > max_len:
            raise ValueError(f"{field_name} 每项最大 {max_len} chars，实际: {len(cleaned)}")
        if cleaned in seen:
            raise ValueError(f"{field_name} 不允许重复项: {cleaned!r}")
        seen.add(cleaned)
        result.append(cleaned)
    if len(result) > max_items:
        raise ValueError(f"{field_name} 最多 {max_items} 项，实际: {len(result)}")
    return tuple(result)
