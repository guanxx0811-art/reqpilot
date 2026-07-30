"""WorkOrderEditLock —— 编辑锁领域实体。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from uuid import UUID, uuid4

_LOCK_TTL = timedelta(minutes=10)


def generate_lock_token() -> UUID:
    """生成安全的随机 lock token。"""
    return uuid4()


def default_expires_at() -> datetime:
    return datetime.now(datetime.UTC) + _LOCK_TTL


@dataclass(slots=True)
class WorkOrderEditLock:
    project_id: UUID
    work_order_id: UUID
    client_session_id: str
    lock_token: UUID = field(default_factory=generate_lock_token)
    id: UUID = field(default_factory=uuid4)
    acquired_at: datetime = field(default_factory=lambda: datetime.now(datetime.UTC))
    heartbeat_at: datetime = field(default_factory=lambda: datetime.now(datetime.UTC))
    expires_at: datetime = field(default_factory=default_expires_at)
    released_at: datetime | None = None
    created_at: datetime | None = None

    def __post_init__(self) -> None:
        _validate_uuid(self.project_id, "project_id")
        _validate_uuid(self.work_order_id, "work_order_id")
        _validate_uuid(self.lock_token, "lock_token")
        _validate_uuid(self.id, "id")

        cs = self.client_session_id.strip()
        if not cs or len(cs) > 128:
            raise ValueError("client_session_id 必须在 1-128 chars")
        object.__setattr__(self, "client_session_id", cs)

        if self.acquired_at.tzinfo is None:
            raise ValueError("acquired_at 必须为 timezone-aware")
        if self.heartbeat_at.tzinfo is None:
            raise ValueError("heartbeat_at 必须为 timezone-aware")
        if self.expires_at.tzinfo is None:
            raise ValueError("expires_at 必须为 timezone-aware")

    @property
    def is_expired(self, now: datetime | None = None) -> bool:
        now = now or datetime.now(datetime.UTC)
        return now > self.expires_at

    @property
    def is_released(self) -> bool:
        return self.released_at is not None

    @property
    def is_active(self, now: datetime | None = None) -> bool:
        return not self.is_released and not self.is_expired(now)

    def heartbeat(self) -> WorkOrderEditLock:
        now = datetime.now(datetime.UTC)
        return WorkOrderEditLock(
            project_id=self.project_id,
            work_order_id=self.work_order_id,
            client_session_id=self.client_session_id,
            lock_token=self.lock_token,
            id=self.id,
            acquired_at=self.acquired_at,
            heartbeat_at=now,
            expires_at=now + _LOCK_TTL,
            created_at=self.created_at,
        )


def _validate_uuid(value, name):
    if value is None:
        raise ValueError(f"{name} 不能为 None")
    if not isinstance(value, UUID):
        raise ValueError(f"{name} 必须为 UUID")
