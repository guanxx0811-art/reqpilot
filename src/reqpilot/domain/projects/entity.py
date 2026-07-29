"""Project 领域实体。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

from reqpilot.domain.enums import ProjectStatus
from reqpilot.domain.sentinel import UNSET, Unset


@dataclass(slots=True)
class Project:
    """项目工作区与数据隔离根。"""

    name: str
    id: UUID = field(default_factory=uuid4)
    description: str | None = None
    goal: str | None = None
    tags: list[str] = field(default_factory=list)
    status: ProjectStatus = ProjectStatus.ACTIVE
    created_at: datetime | None = None
    updated_at: datetime | None = None
    deleted_at: datetime | None = None

    def __post_init__(self) -> None:
        if not self.name or not self.name.strip():
            raise ValueError("name 不能为空")
        self.name = self.name.strip()
        if self.description is not None:
            self.description = self.description.strip() or None
        if self.goal is not None:
            self.goal = self.goal.strip() or None
        # tags：trim、去空、稳定去重
        self.tags = list(dict.fromkeys(t.strip() for t in self.tags if t.strip()))

    @property
    def is_deleted(self) -> bool:
        return self.deleted_at is not None

    def update(
        self,
        *,
        name: str | Unset = UNSET,
        description: str | None | Unset = UNSET,
        goal: str | None | Unset = UNSET,
        tags: list[str] | Unset = UNSET,
        status: ProjectStatus | Unset = UNSET,
    ) -> None:
        """受控更新：name/description/goal 的 trim+空白转 None，tags 的去重去空，status 更新。

        ``UNSET`` 表示该字段未提供，保持原值；显式 ``None`` 的 description/goal 清空为 None。
        name 不可为空或空白。
        """
        if not isinstance(name, Unset):
            name = name.strip()
            if not name:
                raise ValueError("name 不能为空")
            self.name = name
        if not isinstance(description, Unset):
            if description is not None:
                description = description.strip() or None
            self.description = description
        if not isinstance(goal, Unset):
            if goal is not None:
                goal = goal.strip() or None
            self.goal = goal
        if not isinstance(tags, Unset):
            self.tags = list(dict.fromkeys(t.strip() for t in tags if t.strip()))
        if not isinstance(status, Unset):
            self.status = status
