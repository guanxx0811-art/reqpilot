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

    def replace_document_versions(
        self,
        project_id: UUID,
        work_order_id: UUID,
        entries: list[tuple[UUID, UUID]],  # (document_id, document_version_id)
    ) -> None:
        """全量替换工作单关联的文档版本。"""
        ...

    def get_document_version_ids(
        self, project_id: UUID, work_order_id: UUID
    ) -> list[tuple[UUID, UUID]]:
        """获取工作单关联的 (document_id, document_version_id) 列表。"""
        ...
