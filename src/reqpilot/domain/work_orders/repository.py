"""WorkOrder Repository 协议。"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from reqpilot.domain.work_orders.entity import WorkOrder


class WorkOrderRepository(Protocol):
    def create(self, work_order: WorkOrder) -> WorkOrder: ...

    def get_by_id(self, project_id: UUID, work_order_id: UUID) -> WorkOrder | None: ...

    def list_by_project(self, project_id: UUID) -> Sequence[WorkOrder]: ...

    def get_next_workflow_version(self, family_id: UUID) -> int:
        """返回同版本族下最大 workflow_version + 1。"""
        ...

    def update(self, work_order: WorkOrder) -> WorkOrder: ...
