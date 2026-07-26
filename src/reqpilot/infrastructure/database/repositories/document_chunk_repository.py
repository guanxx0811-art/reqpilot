"""DocumentChunk Repository SQLAlchemy 实现。

Repository 不 commit/rollback，只 flush；replace 在调用方事务内原子完成。
"""

from __future__ import annotations

from typing import cast
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from reqpilot.application.ingestion.models import Chunk, to_json_compatible
from reqpilot.infrastructure.database.models.document_chunk import DocumentChunkRecord


class SqlAlchemyChunkRepository:
    """PostgreSQL Chunk 事实源仓储。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def replace_for_version(self, document_version_id: UUID, chunks: list[Chunk]) -> None:
        project_id: UUID | None = None
        document_id: UUID | None = None
        for chunk in chunks:
            if chunk.document_version_id != document_version_id:
                raise ValueError("chunk document_version_id 与参数不一致")
            if project_id is None:
                project_id = chunk.project_id
                document_id = chunk.document_id
            elif chunk.project_id != project_id or chunk.document_id != document_id:
                raise ValueError("chunk project_id/document_id 不一致")
        self._session.execute(
            delete(DocumentChunkRecord).where(
                DocumentChunkRecord.document_version_id == document_version_id
            )
        )
        for chunk in chunks:
            self._session.add(self._to_record(chunk))
        self._session.flush()

    def list_by_version(self, document_version_id: UUID) -> list[Chunk]:
        stmt = (
            select(DocumentChunkRecord)
            .where(DocumentChunkRecord.document_version_id == document_version_id)
            .order_by(DocumentChunkRecord.chunk_index.asc())
        )
        records = self._session.execute(stmt).scalars().all()
        return [self._to_chunk(r) for r in records]

    def delete_by_version(self, document_version_id: UUID) -> None:
        self._session.execute(
            delete(DocumentChunkRecord).where(
                DocumentChunkRecord.document_version_id == document_version_id
            )
        )
        self._session.flush()

    def _to_record(self, chunk: Chunk) -> DocumentChunkRecord:
        return DocumentChunkRecord(
            id=chunk.id,
            project_id=chunk.project_id,
            document_id=chunk.document_id,
            document_version_id=chunk.document_version_id,
            chunk_index=chunk.chunk_index,
            text=chunk.text,
            char_count=chunk.char_count,
            source_type=chunk.source_type,
            page_number=chunk.page_number,
            slide_number=chunk.slide_number,
            sheet_name=chunk.sheet_name,
            cell_range=chunk.cell_range,
            heading_path=list(chunk.heading_path) if chunk.heading_path else None,
            source_metadata=cast("dict[str, object]", to_json_compatible(chunk.source_metadata)),
        )

    def _to_chunk(self, record: DocumentChunkRecord) -> Chunk:
        return Chunk(
            id=record.id,
            project_id=record.project_id,
            document_id=record.document_id,
            document_version_id=record.document_version_id,
            chunk_index=record.chunk_index,
            text=record.text,
            char_count=record.char_count,
            source_type=record.source_type,
            page_number=record.page_number,
            slide_number=record.slide_number,
            sheet_name=record.sheet_name,
            cell_range=record.cell_range,
            heading_path=tuple(record.heading_path) if record.heading_path else (),
            source_metadata=dict(record.source_metadata) if record.source_metadata else {},
        )
