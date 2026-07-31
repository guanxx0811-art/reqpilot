"""BrainstormMessageRepository SQLAlchemy 实现。"""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from reqpilot.domain.brainstorm.entity import BrainstormMessage
from reqpilot.domain.enums import BrainstormMessageRole
from reqpilot.domain.errors import RequestIdPayloadConflictError
from reqpilot.infrastructure.database.models.brainstorm_message import (
    BrainstormMessageRecord,
)


class SqlAlchemyBrainstormMessageRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, message: BrainstormMessage) -> BrainstormMessage:
        # 先检查 request_id 幂等，避免 sequence 约束误触发
        existing = self.find_by_request_id(message.session_id, message.request_id)
        if existing is not None:
            if existing.payload_fingerprint == message.payload_fingerprint:
                return existing
            raise RequestIdPayloadConflictError(
                f"request_id {message.request_id} 已存在但 payload fingerprint 不同"
            )

        record = BrainstormMessageRecord(
            id=message.id,
            session_id=message.session_id,
            role=message.role.value,
            content=message.content,
            sequence=message.sequence,
            request_id=message.request_id,
            payload_fingerprint=message.payload_fingerprint,
        )
        try:
            self._session.add(record)
            self._session.flush()
        except IntegrityError:
            self._session.rollback()
            existing2 = self.find_by_request_id(
                message.session_id, message.request_id
            )
            if existing2 is not None:
                if existing2.payload_fingerprint == message.payload_fingerprint:
                    return existing2
                raise RequestIdPayloadConflictError(
                    f"request_id {message.request_id} 已存在但 payload fingerprint 不同"
                ) from None
            raise
        return _message_to_entity(record)

    def list_by_session(self, session_id: UUID) -> Sequence[BrainstormMessage]:
        stmt = (
            select(BrainstormMessageRecord)
            .where(BrainstormMessageRecord.session_id == session_id)
            .order_by(BrainstormMessageRecord.sequence.asc())
        )
        records = self._session.execute(stmt).scalars().all()
        return [_message_to_entity(r) for r in records]

    def find_by_request_id(
        self, session_id: UUID, request_id: UUID
    ) -> BrainstormMessage | None:
        stmt = select(BrainstormMessageRecord).where(
            BrainstormMessageRecord.session_id == session_id,
            BrainstormMessageRecord.request_id == request_id,
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _message_to_entity(record) if record else None


def _message_to_entity(record: BrainstormMessageRecord) -> BrainstormMessage:
    return BrainstormMessage(
        id=record.id,
        session_id=record.session_id,
        role=BrainstormMessageRole(record.role),
        content=record.content,
        sequence=record.sequence,
        request_id=record.request_id,
        payload_fingerprint=record.payload_fingerprint,
        created_at=record.created_at,
    )
