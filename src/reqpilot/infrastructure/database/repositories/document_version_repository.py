"""DocumentVersionRepository SQLAlchemy 实现。"""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from reqpilot.domain.document_versions.entity import DocumentVersion
from reqpilot.domain.enums import DocumentType, ParseStatus, SourceKind
from reqpilot.domain.errors import ConflictError
from reqpilot.infrastructure.database.models.document_version import DocumentVersionRecord

_VERSION_NUMBER_UNIQUE_CONSTRAINT = "document_versions_document_id_version_number_unique"


class SqlAlchemyDocumentVersionRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, version: DocumentVersion) -> DocumentVersion:
        record = DocumentVersionRecord(
            id=version.id,
            project_id=version.project_id,
            document_id=version.document_id,
            version_number=version.version_number,
            filename=version.filename,
            document_type=version.document_type.value,
            source_kind=version.source_kind.value,
            document_date=version.document_date,
            content_hash=version.content_hash,
            storage_path=version.storage_path,
            parse_status=version.parse_status.value,
        )
        self._session.add(record)
        try:
            self._session.flush()
        except IntegrityError as exc:
            if _constraint_name(exc) == _VERSION_NUMBER_UNIQUE_CONSTRAINT:
                raise ConflictError("version_number 冲突") from exc
            raise
        return _to_entity(record)

    def get_by_id(
        self, project_id: UUID, document_id: UUID, version_id: UUID
    ) -> DocumentVersion | None:
        stmt = select(DocumentVersionRecord).where(
            DocumentVersionRecord.project_id == project_id,
            DocumentVersionRecord.document_id == document_id,
            DocumentVersionRecord.id == version_id,
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _to_entity(record) if record else None

    def list_by_document(self, project_id: UUID, document_id: UUID) -> Sequence[DocumentVersion]:
        stmt = (
            select(DocumentVersionRecord)
            .where(
                DocumentVersionRecord.project_id == project_id,
                DocumentVersionRecord.document_id == document_id,
            )
            .order_by(DocumentVersionRecord.version_number.asc())
        )
        records = self._session.execute(stmt).scalars().all()
        return [_to_entity(r) for r in records]

    def max_version_number(self, project_id: UUID, document_id: UUID) -> int:
        stmt = select(func.max(DocumentVersionRecord.version_number)).where(
            DocumentVersionRecord.project_id == project_id,
            DocumentVersionRecord.document_id == document_id,
        )
        result = self._session.execute(stmt).scalar_one()
        return int(result) if result is not None else 0


def _to_entity(record: DocumentVersionRecord) -> DocumentVersion:
    return DocumentVersion(
        id=record.id,
        project_id=record.project_id,
        document_id=record.document_id,
        version_number=record.version_number,
        filename=record.filename,
        document_type=DocumentType(record.document_type),
        source_kind=SourceKind(record.source_kind),
        document_date=record.document_date,
        content_hash=record.content_hash,
        storage_path=record.storage_path,
        parse_status=ParseStatus(record.parse_status),
        created_at=record.created_at,
    )


def _constraint_name(exc: IntegrityError) -> str | None:
    """从 IntegrityError 的 PostgreSQL diagnostic 读取约束名。

    优先按 psycopg 3 的 ``orig.diag.constraint_name`` 读取；不匹配错误消息文本，
    也不根据 "duplicate" 等关键字判断。diag 或 constraint_name 不存在时返回 None。
    """
    diag = getattr(exc.orig, "diag", None)
    if diag is None:
        return None
    name = getattr(diag, "constraint_name", None)
    if isinstance(name, str):
        return name
    return None
