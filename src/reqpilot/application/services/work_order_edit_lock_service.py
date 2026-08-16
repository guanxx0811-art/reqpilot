"""WorkOrderEditLockService——编辑锁管理。"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.domain.enums import WorkOrderStatus
from reqpilot.domain.errors import ConflictError, NotFoundError
from reqpilot.domain.work_orders.edit_lock import WorkOrderEditLock
from reqpilot.domain.work_orders.entity import WorkOrder


@dataclass
class LockInfo:
    work_order_id: UUID
    client_session_id: str
    lock_token: UUID | None = None
    acquired_at: str | None = None
    heartbeat_at: str | None = None
    expires_at: str | None = None
    is_owner: bool = False
    is_expired: bool = False
    readonly_reason: str | None = None


class WorkOrderEditLockService:
    def __init__(self, uow_factory: Callable[[], UnitOfWork]) -> None:
        self._uow_factory = uow_factory

    def acquire(
        self,
        project_id: UUID,
        work_order_id: UUID,
        client_session_id: str,
    ) -> LockInfo:
        uow = self._uow_factory()
        with uow:
            wo = uow.work_orders.get_by_id(project_id, work_order_id)
            if wo is None:
                raise NotFoundError(f"WorkOrder {work_order_id} 不存在")
            if wo.status.is_terminal:
                raise ConflictError("已完成或已作废的 WorkOrder 不能获取编辑锁")

            # Check if source_work_order_id exists (historical version)
            if wo.source_work_order_id is not None and wo.status is WorkOrderStatus.COMPLETED:
                raise ConflictError("历史只读版本不能获取编辑锁")

            now = datetime.now(UTC)

            # Check existing lock
            existing = uow.work_order_edit_locks.get_active_by_work_order(work_order_id)
            if existing is not None:
                if existing.is_expired(now):
                    # Expired: release old, allow new
                    uow.work_order_edit_locks.release(work_order_id, existing.lock_token)
                elif existing.client_session_id == client_session_id:
                    return LockInfo(
                        work_order_id=work_order_id,
                        client_session_id=client_session_id,
                        lock_token=existing.lock_token,
                        acquired_at=existing.acquired_at.isoformat(),
                        heartbeat_at=existing.heartbeat_at.isoformat(),
                        expires_at=existing.expires_at.isoformat(),
                        is_owner=True,
                    )
                else:
                    raise ConflictError("该 WorkOrder 已有其他会话持有编辑锁")

            new_lock = WorkOrderEditLock(
                project_id=project_id,
                work_order_id=work_order_id,
                client_session_id=client_session_id,
            )
            created = uow.work_order_edit_locks.acquire(new_lock)
            uow.commit()
            return LockInfo(
                work_order_id=work_order_id,
                client_session_id=client_session_id,
                lock_token=created.lock_token,
                acquired_at=created.acquired_at.isoformat(),
                heartbeat_at=created.heartbeat_at.isoformat(),
                expires_at=created.expires_at.isoformat(),
                is_owner=True,
            )

    def get(self, project_id: UUID, work_order_id: UUID, client_session_id: str) -> LockInfo:
        uow = self._uow_factory()
        with uow:
            wo = uow.work_orders.get_by_id(project_id, work_order_id)
            if wo is None:
                raise NotFoundError(f"WorkOrder {work_order_id} 不存在")

            now = datetime.now(UTC)
            existing = uow.work_order_edit_locks.get_active_by_work_order(work_order_id)
            if existing is None:
                return LockInfo(
                    work_order_id=work_order_id,
                    client_session_id=client_session_id,
                    is_expired=False,
                    readonly_reason=_readonly_reason(wo),
                )
            is_expired = existing.is_expired(now)
            is_owner = existing.client_session_id == client_session_id
            info = LockInfo(
                work_order_id=work_order_id,
                client_session_id=existing.client_session_id,
                lock_token=existing.lock_token if is_owner else None,
                acquired_at=existing.acquired_at.isoformat(),
                heartbeat_at=existing.heartbeat_at.isoformat(),
                expires_at=existing.expires_at.isoformat(),
                is_owner=is_owner,
                is_expired=is_expired,
                readonly_reason=_readonly_reason(wo) if not is_owner else None,
            )
            uow.commit()
            return info

    def heartbeat(
        self,
        project_id: UUID,
        work_order_id: UUID,
        client_session_id: str,
        lock_token: UUID,
    ) -> LockInfo:
        uow = self._uow_factory()
        with uow:
            wo = uow.work_orders.get_by_id(project_id, work_order_id)
            if wo is None:
                raise NotFoundError(f"WorkOrder {work_order_id} 不存在")
            updated = uow.work_order_edit_locks.heartbeat(work_order_id, lock_token)
            uow.commit()
            return LockInfo(
                work_order_id=work_order_id,
                client_session_id=client_session_id,
                lock_token=updated.lock_token,
                acquired_at=updated.acquired_at.isoformat(),
                heartbeat_at=updated.heartbeat_at.isoformat(),
                expires_at=updated.expires_at.isoformat(),
                is_owner=True,
            )

    def release(
        self,
        project_id: UUID,
        work_order_id: UUID,
        client_session_id: str,
        lock_token: UUID,
    ) -> LockInfo:
        uow = self._uow_factory()
        with uow:
            wo = uow.work_orders.get_by_id(project_id, work_order_id)
            if wo is None:
                raise NotFoundError(f"WorkOrder {work_order_id} 不存在")
            uow.work_order_edit_locks.release(work_order_id, lock_token)
            uow.commit()
            return LockInfo(
                work_order_id=work_order_id,
                client_session_id=client_session_id,
            )

    def verify_lock(
        self,
        project_id: UUID,
        work_order_id: UUID,
        lock_token: UUID | None,
    ) -> None:
        """验证锁——写入操作前调用。lock_token=None 时仅验证无活跃锁（兼容过渡期）。"""
        if lock_token is None:
            return  # 过渡期：无锁时允许
        uow = self._uow_factory()
        with uow:
            existing = uow.work_order_edit_locks.get_active_by_work_order(work_order_id)
            if existing is None or existing.lock_token != lock_token:
                raise ConflictError("lock_token 不匹配或锁已过期")


def _readonly_reason(wo: WorkOrder) -> str | None:
    if wo.status.is_terminal:
        return f"WorkOrder 状态为 {wo.status.value}，只读"
    if wo.source_work_order_id is not None:
        return "历史版本只读"
    return None
