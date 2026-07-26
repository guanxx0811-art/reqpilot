"""DocumentChunk ORM Model。"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from reqpilot.infrastructure.database.models.base import Base


class DocumentChunkRecord(Base):
    """文档切分块，PostgreSQL 事实源；Qdrant 索引可从此表完整重建。"""

    __tablename__ = "document_chunks"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    project_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    document_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    document_version_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    char_count: Mapped[int] = mapped_column(Integer, nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    slide_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sheet_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    cell_range: Mapped[str | None] = mapped_column(Text, nullable=True)
    heading_path: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    source_metadata: Mapped[dict[str, object] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )

    __table_args__ = (
        CheckConstraint("chunk_index >= 0", name="document_chunks_chunk_index_check"),
        CheckConstraint("char_count > 0", name="document_chunks_char_count_check"),
        CheckConstraint(
            "page_number IS NULL OR page_number > 0",
            name="document_chunks_page_number_check",
        ),
        CheckConstraint(
            "slide_number IS NULL OR slide_number > 0",
            name="document_chunks_slide_number_check",
        ),
        UniqueConstraint(
            "document_version_id",
            "chunk_index",
            name="document_chunks_document_version_chunk_unique",
        ),
        ForeignKeyConstraint(
            ["project_id", "document_id", "document_version_id"],
            [
                "document_versions.project_id",
                "document_versions.document_id",
                "document_versions.id",
            ],
            name="document_chunks_project_document_version_fkey",
        ),
        Index(
            "document_chunks_project_document_version_idx",
            "project_id",
            "document_id",
            "document_version_id",
        ),
    )
