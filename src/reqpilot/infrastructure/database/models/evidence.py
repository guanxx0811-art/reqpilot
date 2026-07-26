"""Evidence ORM Model。"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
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


class EvidenceRecord(Base):
    __tablename__ = "evidence"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    project_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    review_run_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    document_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    document_version_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    chunk_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    text_snapshot: Mapped[str] = mapped_column(Text, nullable=False)
    reference_snapshot: Mapped[str] = mapped_column(Text, nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    slide_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sheet_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    cell_range: Mapped[str | None] = mapped_column(Text, nullable=True)
    heading_path: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )

    __table_args__ = (
        CheckConstraint("chunk_index >= 0", name="evidence_chunk_index_check"),
        CheckConstraint(
            "page_number IS NULL OR page_number > 0",
            name="evidence_page_number_check",
        ),
        CheckConstraint(
            "slide_number IS NULL OR slide_number > 0",
            name="evidence_slide_number_check",
        ),
        UniqueConstraint(
            "review_run_id",
            "chunk_id",
            name="evidence_review_run_chunk_unique",
        ),
        UniqueConstraint("project_id", "id", name="evidence_project_id_id_unique"),
        ForeignKeyConstraint(
            ["project_id", "review_run_id"],
            ["review_runs.project_id", "review_runs.id"],
            name="evidence_project_review_fkey",
        ),
        ForeignKeyConstraint(
            ["project_id", "document_id", "document_version_id"],
            [
                "document_versions.project_id",
                "document_versions.document_id",
                "document_versions.id",
            ],
            name="evidence_project_document_version_fkey",
        ),
    )
