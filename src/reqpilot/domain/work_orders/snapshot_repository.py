"""WorkOrderStorySnapshot Repository 协议。"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from reqpilot.domain.work_orders.snapshot_entity import WorkOrderStorySnapshot


class WorkOrderStorySnapshotRepository(Protocol):
    """不可变 snapshot repository——只提供 create 和 read，无 update/delete。"""

    def create(self, snapshot: WorkOrderStorySnapshot) -> WorkOrderStorySnapshot: ...

    def list_by_work_order(self, work_order_id: UUID) -> Sequence[WorkOrderStorySnapshot]: ...

    def find_by_story_ids(self, story_ids: frozenset[UUID]) -> Sequence[WorkOrderStorySnapshot]: ...

    def find_by_request_id(self, request_id: UUID) -> Sequence[WorkOrderStorySnapshot]: ...
