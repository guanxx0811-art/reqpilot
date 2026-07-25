"""DocumentRepository SQLAlchemy 实现。"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from reqpilot.domain.documents.entity import Document
from reqpilot.domain.enums import DocumentStatus
from reqpilot.infrastructure.database.models.document import DocumentRecord


class SqlAlchemyDocumentRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, document: Document) -> Document:
        record = DocumentRecord(
            id=document.id,
            project_id=document.project_id,
            title=document.title,
            description=document.description,
            status=document.status.value,
        )
        self._session.add(record)
        self._session.flush()
        return _to_entity(record)

    def get_by_id(self, project_id: UUID, document_id: UUID) -> Document | None:
        stmt = select(DocumentRecord).where(
            DocumentRecord.project_id == project_id,
            DocumentRecord.id == document_id,
            DocumentRecord.deleted_at.is_(None),
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _to_entity(record) if record else None

    def get_for_update(self, project_id: UUID, document_id: UUID) -> Document | None:
        stmt = (
            select(DocumentRecord)
            .where(
                DocumentRecord.project_id == project_id,
                DocumentRecord.id == document_id,
                DocumentRecord.deleted_at.is_(None),
            )
            .with_for_update()
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _to_entity(record) if record else None

    def list_by_project(
        self, project_id: UUID, limit: int = 50, offset: int = 0
    ) -> Sequence[Document]:
        stmt = (
            select(DocumentRecord)
            .where(
                DocumentRecord.project_id == project_id,
                DocumentRecord.deleted_at.is_(None),
            )
            .order_by(DocumentRecord.created_at.desc(), DocumentRecord.id)
            .limit(limit)
            .offset(offset)
        )
        records = self._session.execute(stmt).scalars().all()
        return [_to_entity(r) for r in records]

    def update(self, project_id: UUID, document: Document) -> Document | None:
        stmt = select(DocumentRecord).where(
            DocumentRecord.project_id == project_id,
            DocumentRecord.id == document.id,
            DocumentRecord.deleted_at.is_(None),
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        if record is None:
            return None
        record.title = document.title
        record.description = document.description
        record.status = document.status.value
        record.updated_at = datetime.now(UTC)
        self._session.flush()
        return _to_entity(record)

    def soft_delete(self, project_id: UUID, document_id: UUID) -> bool:
        stmt = select(DocumentRecord).where(
            DocumentRecord.project_id == project_id,
            DocumentRecord.id == document_id,
            DocumentRecord.deleted_at.is_(None),
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        if record is None:
            return False
        now = datetime.now(UTC)
        record.deleted_at = now
        record.updated_at = now
        self._session.flush()
        return True


def _to_entity(record: DocumentRecord) -> Document:
    return Document(
        id=record.id,
        project_id=record.project_id,
        title=record.title,
        description=record.description,
        status=DocumentStatus(record.status),
        created_at=record.created_at,
        updated_at=record.updated_at,
        deleted_at=record.deleted_at,
    )
