"""WorkOrderEditLock Repository 协议。"""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from reqpilot.domain.work_orders.edit_lock import WorkOrderEditLock


class WorkOrderEditLockRepository(Protocol):
    def acquire(self, lock: WorkOrderEditLock) -> WorkOrderEditLock: ...
    def get_active_by_work_order(self, work_order_id: UUID) -> WorkOrderEditLock | None: ...
    def heartbeat(self, work_order_id: UUID, lock_token: UUID) -> WorkOrderEditLock: ...
    def release(self, work_order_id: UUID, lock_token: UUID) -> None: ...
