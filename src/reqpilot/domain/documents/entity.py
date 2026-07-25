"""Document 领域实体。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

from reqpilot.domain.enums import DocumentStatus
from reqpilot.domain.sentinel import UNSET, Unset


@dataclass(slots=True)
class Document:
    """项目内的逻辑文档身份，不等于具体文件版本。"""

    project_id: UUID
    title: str
    id: UUID = field(default_factory=uuid4)
    description: str | None = None
    status: DocumentStatus = DocumentStatus.ACTIVE
    created_at: datetime | None = None
    updated_at: datetime | None = None
    deleted_at: datetime | None = None

    def __post_init__(self) -> None:
        if not self.title or not self.title.strip():
            raise ValueError("title 不能为空")
        self.title = self.title.strip()
        if self.description is not None:
            self.description = self.description.strip() or None

    @property
    def is_deleted(self) -> bool:
        return self.deleted_at is not None

    def update(
        self,
        *,
        title: str | Unset = UNSET,
        description: str | None | Unset = UNSET,
        status: DocumentStatus | Unset = UNSET,
    ) -> None:
        """受控更新：负责 title/description 的 trim 与空白转 None，以及 status 更新。

        ``UNSET`` 表示该字段未提供，保持原值；显式 ``None`` 的 description 清空为 None。
        title 不可为空或空白。
        """
        if not isinstance(title, Unset):
            title = title.strip()
            if not title:
                raise ValueError("title 不能为空")
            self.title = title
        if not isinstance(description, Unset):
            if description is not None:
                description = description.strip() or None
            self.description = description
        if not isinstance(status, Unset):
            self.status = status
