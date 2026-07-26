"""ReviewRunSource ORM Model。"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Integer,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from reqpilot.infrastructure.database.models.base import Base


class ReviewRunSourceRecord(Base):
    __tablename__ = "review_run_sources"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    project_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    review_run_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    document_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    document_version_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )

    __table_args__ = (
        CheckConstraint("ordinal >= 0", name="review_run_sources_ordinal_check"),
        UniqueConstraint(
            "review_run_id",
            "document_version_id",
            name="review_run_sources_review_document_version_unique",
        ),
        UniqueConstraint(
            "review_run_id",
            "ordinal",
            name="review_run_sources_review_ordinal_unique",
        ),
        ForeignKeyConstraint(
            ["project_id", "review_run_id"],
            ["review_runs.project_id", "review_runs.id"],
            name="review_run_sources_project_review_fkey",
        ),
        ForeignKeyConstraint(
            ["project_id", "document_id", "document_version_id"],
            [
                "document_versions.project_id",
                "document_versions.document_id",
                "document_versions.id",
            ],
            name="review_run_sources_project_document_version_fkey",
        ),
    )
