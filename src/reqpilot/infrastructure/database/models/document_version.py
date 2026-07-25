"""DocumentVersion ORM Model。"""

from __future__ import annotations

from datetime import date, datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Date,
    ForeignKeyConstraint,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from reqpilot.infrastructure.database.models.base import Base


class DocumentVersionRecord(Base):
    __tablename__ = "document_versions"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    project_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    document_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    filename: Mapped[str | None] = mapped_column(Text, nullable=True)
    document_type: Mapped[str] = mapped_column(String(16), nullable=False)
    source_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    document_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    content_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
    storage_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    parse_status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="pending", server_default="pending"
    )
    created_at: Mapped[datetime] = mapped_column(
        nullable=False, server_default=func.current_timestamp()
    )

    __table_args__ = (
        CheckConstraint("version_number >= 1", name="document_versions_version_number_check"),
        CheckConstraint(
            "document_type in ('pdf','docx','pptx','xlsx','txt','pasted')",
            name="document_versions_document_type_check",
        ),
        CheckConstraint(
            "source_kind in ('file','pasted_text')",
            name="document_versions_source_kind_check",
        ),
        CheckConstraint(
            "parse_status in ('pending','parsing','ready','failed','needs_ocr')",
            name="document_versions_parse_status_check",
        ),
        CheckConstraint(
            "NOT (source_kind = 'pasted_text' AND document_type <> 'pasted')",
            name="document_versions_pasted_text_type_check",
        ),
        CheckConstraint(
            "NOT (source_kind = 'file' AND document_type = 'pasted')",
            name="document_versions_file_type_check",
        ),
        CheckConstraint(
            "NOT (source_kind = 'file' AND (filename IS NULL OR btrim(filename) = ''))",
            name="document_versions_file_filename_check",
        ),
        UniqueConstraint(
            "document_id",
            "version_number",
            name="document_versions_document_id_version_number_unique",
        ),
        ForeignKeyConstraint(
            ["project_id", "document_id"],
            ["documents.project_id", "documents.id"],
            name="document_versions_project_document_fkey",
        ),
    )
