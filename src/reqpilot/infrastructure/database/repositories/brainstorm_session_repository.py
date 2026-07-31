"""BrainstormSessionRepository SQLAlchemy 实现。"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from reqpilot.domain.brainstorm.entity import BrainstormSession
from reqpilot.domain.enums import BrainstormSessionMode, BrainstormSessionStatus
from reqpilot.infrastructure.database.models.brainstorm_message import (
    BrainstormMessageRecord,
)
from reqpilot.infrastructure.database.models.brainstorm_session import (
    BrainstormSessionRecord,
)


class SqlAlchemyBrainstormSessionRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, session: BrainstormSession) -> BrainstormSession:
        record = BrainstormSessionRecord(
            id=session.id,
            project_id=session.project_id,
            mode=session.mode.value,
            status=session.status.value,
            title=session.title,
        )
        self._session.add(record)
        self._session.flush()
        return _session_to_entity(record)

    def get_by_id(
        self, session_id: UUID, *, project_id: UUID | None = None
    ) -> BrainstormSession | None:
        stmt = select(BrainstormSessionRecord).where(
            BrainstormSessionRecord.id == session_id,
        )
        if project_id is not None:
            stmt = stmt.where(BrainstormSessionRecord.project_id == project_id)
        else:
            stmt = stmt.where(BrainstormSessionRecord.project_id.is_(None))
        record = self._session.execute(stmt).scalar_one_or_none()
        return _session_to_entity(record) if record else None

    def get_by_id_any(self, session_id: UUID) -> BrainstormSession | None:
        """按 ID 查询会话，不做 project_id 过滤。仅供内部 service 使用。"""
        stmt = select(BrainstormSessionRecord).where(
            BrainstormSessionRecord.id == session_id,
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _session_to_entity(record) if record else None

    def list_all(
        self, *, project_id: UUID | None = None
    ) -> Sequence[BrainstormSession]:
        stmt = select(BrainstormSessionRecord).order_by(
            BrainstormSessionRecord.updated_at.desc()
        )
        if project_id is not None:
            stmt = stmt.where(BrainstormSessionRecord.project_id == project_id)
        else:
            stmt = stmt.where(BrainstormSessionRecord.project_id.is_(None))
        records = self._session.execute(stmt).scalars().all()
        return [_session_to_entity(r) for r in records]

    def update(self, session: BrainstormSession) -> BrainstormSession:
        stmt = select(BrainstormSessionRecord).where(
            BrainstormSessionRecord.id == session.id,
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        if record is None:
            from reqpilot.domain.errors import NotFoundError

            raise NotFoundError(f"BrainstormSession {session.id} 不存在")

        record.title = session.title
        record.mode = session.mode.value
        record.status = session.status.value
        record.project_id = session.project_id
        record.updated_at = datetime.now(UTC)
        self._session.flush()
        return _session_to_entity(record)

    def delete(self, session_id: UUID) -> None:
        stmt = select(BrainstormSessionRecord).where(
            BrainstormSessionRecord.id == session_id,
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        if record is None:
            return
        self._session.delete(record)
        self._session.flush()

    def get_next_sequence(self, session_id: UUID) -> int:
        stmt = select(
            func.coalesce(func.max(BrainstormMessageRecord.sequence), -1)
        ).where(BrainstormMessageRecord.session_id == session_id)
        max_val = self._session.execute(stmt).scalar_one()
        return int(max_val) + 1


def _session_to_entity(record: BrainstormSessionRecord) -> BrainstormSession:
    return BrainstormSession(
        id=record.id,
        project_id=record.project_id,
        mode=BrainstormSessionMode(record.mode),
        status=BrainstormSessionStatus(record.status),
        title=record.title,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )
