"""SessionContextSelectionRepository SQLAlchemy 实现。"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from reqpilot.domain.brainstorm.context_entity import SessionContextSelection
from reqpilot.domain.enums import ContextResourceType, ContextSelectionStatus
from reqpilot.domain.errors import NotFoundError
from reqpilot.infrastructure.database.models.session_context_selection import (
    SessionContextSelectionRecord,
)


class SqlAlchemySessionContextSelectionRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, selection: SessionContextSelection) -> SessionContextSelection:
        # 幂等：已有 active 同资源 → 返回已有
        existing = self.find_active(
            selection.session_id,
            selection.resource_type.value,
            selection.resource_id,
        )
        if existing is not None:
            return existing

        # 已有 removed 同资源 → reactivate
        removed = self._find_any(
            selection.session_id,
            selection.resource_type.value,
            selection.resource_id,
        )
        if removed is not None:
            removed.status = ContextSelectionStatus.ACTIVE.value
            removed.display_label = selection.display_label
            removed.removed_at = None
            removed.resource_version_id = selection.resource_version_id
            self._session.flush()
            return _context_to_entity(removed)

        record = SessionContextSelectionRecord(
            id=selection.id,
            session_id=selection.session_id,
            project_id=selection.project_id,
            resource_type=selection.resource_type.value,
            resource_id=selection.resource_id,
            resource_version_id=selection.resource_version_id,
            display_label=selection.display_label,
            status=selection.status.value,
            created_by=selection.created_by,
        )
        self._session.add(record)
        self._session.flush()
        return _context_to_entity(record)

    def list_active(self, session_id: UUID) -> Sequence[SessionContextSelection]:
        stmt = select(SessionContextSelectionRecord).where(
            SessionContextSelectionRecord.session_id == session_id,
            SessionContextSelectionRecord.status == ContextSelectionStatus.ACTIVE.value,
        )
        records = self._session.execute(stmt).scalars().all()
        return [_context_to_entity(r) for r in records]

    def find_active(
        self, session_id: UUID, resource_type: str, resource_id: UUID
    ) -> SessionContextSelection | None:
        stmt = select(SessionContextSelectionRecord).where(
            SessionContextSelectionRecord.session_id == session_id,
            SessionContextSelectionRecord.resource_type == resource_type,
            SessionContextSelectionRecord.resource_id == resource_id,
            SessionContextSelectionRecord.status == ContextSelectionStatus.ACTIVE.value,
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _context_to_entity(record) if record else None

    def _find_any(
        self, session_id: UUID, resource_type: str, resource_id: UUID
    ) -> SessionContextSelectionRecord | None:
        """查找任意状态（含 removed）的记录——用于 reactivate 场景。"""
        stmt = select(SessionContextSelectionRecord).where(
            SessionContextSelectionRecord.session_id == session_id,
            SessionContextSelectionRecord.resource_type == resource_type,
            SessionContextSelectionRecord.resource_id == resource_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def remove(self, selection_id: UUID) -> SessionContextSelection:
        stmt = select(SessionContextSelectionRecord).where(
            SessionContextSelectionRecord.id == selection_id,
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        if record is None:
            raise NotFoundError(f"SessionContextSelection {selection_id} 不存在")

        record.status = ContextSelectionStatus.REMOVED.value
        record.removed_at = datetime.now(UTC)
        self._session.flush()
        return _context_to_entity(record)


def _context_to_entity(record: SessionContextSelectionRecord) -> SessionContextSelection:
    return SessionContextSelection(
        id=record.id,
        session_id=record.session_id,
        project_id=record.project_id,
        resource_type=ContextResourceType(record.resource_type),
        resource_id=record.resource_id,
        resource_version_id=record.resource_version_id,
        display_label=record.display_label or "",
        status=ContextSelectionStatus(record.status),
        created_at=record.created_at,
        removed_at=record.removed_at,
        created_by=record.created_by,
    )
