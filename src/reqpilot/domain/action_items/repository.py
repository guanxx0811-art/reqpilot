"""ActionItemRepository Protocol。"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from reqpilot.domain.action_items.entity import ActionItem


class ActionItemRepository(Protocol):
    def create_many(self, items: Sequence[ActionItem]) -> list[ActionItem]: ...

    def get_by_origin_key(
        self, project_id: UUID, review_run_id: UUID, origin_key: str
    ) -> ActionItem | None: ...

    def list_by_review_run(self, project_id: UUID, review_run_id: UUID) -> list[ActionItem]: ...

    def list_by_source_issue_ids(
        self, project_id: UUID, issue_ids: frozenset[UUID]
    ) -> list[ActionItem]:
        """列出 source_issue_id 匹配任一 Issue 的 ActionItem。"""
        ...
