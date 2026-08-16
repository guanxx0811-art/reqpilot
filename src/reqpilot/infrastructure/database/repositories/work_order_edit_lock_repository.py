"""WorkOrderEditLock Repository。"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from reqpilot.domain.errors import ConflictError
from reqpilot.domain.work_orders.edit_lock import WorkOrderEditLock
from reqpilot.infrastructure.database.models.work_order_edit_lock import (
    WorkOrderEditLockRecord,
)


class SqlAlchemyWorkOrderEditLockRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def acquire(self, lock: WorkOrderEditLock) -> WorkOrderEditLock:
        record = _to_record(lock)
        self._session.add(record)
        try:
            self._session.flush()
        except Exception as e:
            if _is_unique_violation(e):
                raise ConflictError("该 WorkOrder 已有活跃编辑锁") from e
            raise
        return _to_entity(record)

    def get_active_by_work_order(self, work_order_id: UUID) -> WorkOrderEditLock | None:
        stmt = select(WorkOrderEditLockRecord).where(
            WorkOrderEditLockRecord.work_order_id == work_order_id,
            WorkOrderEditLockRecord.released_at.is_(None),
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        if record is None:
            return None
        return _to_entity(record)

    def heartbeat(self, work_order_id: UUID, lock_token: UUID) -> WorkOrderEditLock:
        now = datetime.now(UTC)
        new_expiry = now + timedelta(minutes=10)
        stmt = (
            update(WorkOrderEditLockRecord)
            .where(
                WorkOrderEditLockRecord.work_order_id == work_order_id,
                WorkOrderEditLockRecord.lock_token == lock_token,
                WorkOrderEditLockRecord.released_at.is_(None),
            )
            .values(heartbeat_at=now, expires_at=new_expiry)
        )
        result = self._session.execute(stmt)
        if result.rowcount == 0:  # type: ignore[attr-defined]
            raise ConflictError("lock_token 不匹配或锁已释放/过期")
        self._session.flush()
        record = self._session.execute(
            select(WorkOrderEditLockRecord).where(
                WorkOrderEditLockRecord.work_order_id == work_order_id,
                WorkOrderEditLockRecord.lock_token == lock_token,
            )
        ).scalar_one_or_none()
        assert record is not None
        return _to_entity(record)

    def release(self, work_order_id: UUID, lock_token: UUID) -> None:
        now = datetime.now(UTC)
        # Check if already released with same token (idempotent)
        existing = self._session.execute(
            select(WorkOrderEditLockRecord).where(
                WorkOrderEditLockRecord.work_order_id == work_order_id,
                WorkOrderEditLockRecord.lock_token == lock_token,
                WorkOrderEditLockRecord.released_at.isnot(None),
            )
        ).scalar_one_or_none()
        if existing is not None:
            return  # idempotent: already released with same token

        stmt = (
            update(WorkOrderEditLockRecord)
            .where(
                WorkOrderEditLockRecord.work_order_id == work_order_id,
                WorkOrderEditLockRecord.lock_token == lock_token,
                WorkOrderEditLockRecord.released_at.is_(None),
            )
            .values(released_at=now)
        )
        result = self._session.execute(stmt)
        if result.rowcount == 0:  # type: ignore[attr-defined]
            # No matching active lock — wrong token or already released by other
            raise ConflictError("lock_token 不匹配或锁已释放/过期")


def _to_record(lock: WorkOrderEditLock) -> WorkOrderEditLockRecord:
    return WorkOrderEditLockRecord(
        id=lock.id,
        project_id=lock.project_id,
        work_order_id=lock.work_order_id,
        client_session_id=lock.client_session_id,
        lock_token=lock.lock_token,
        acquired_at=lock.acquired_at,
        heartbeat_at=lock.heartbeat_at,
        expires_at=lock.expires_at,
        released_at=lock.released_at,
    )


def _to_entity(r: WorkOrderEditLockRecord) -> WorkOrderEditLock:
    return WorkOrderEditLock(
        id=r.id,
        project_id=r.project_id,
        work_order_id=r.work_order_id,
        client_session_id=r.client_session_id,
        lock_token=r.lock_token,
        acquired_at=r.acquired_at,
        heartbeat_at=r.heartbeat_at,
        expires_at=r.expires_at,
        released_at=r.released_at,
        created_at=r.created_at,
    )


def _is_unique_violation(exc: Exception) -> bool:
    msg = str(exc).lower()
    return "unique" in msg and ("violat" in msg or "duplicate" in msg)
