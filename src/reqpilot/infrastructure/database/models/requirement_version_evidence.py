"""RequirementVersionEvidence ORM Model。"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from reqpilot.infrastructure.database.models.base import Base


class RequirementVersionEvidenceRecord(Base):
    __tablename__ = "requirement_version_evidence"

    project_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    requirement_version_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    evidence_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    relation: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )

    __table_args__ = (
        CheckConstraint(
            "relation in ('supports','refutes','context')",
            name="requirement_version_evidence_relation_check",
        ),
        UniqueConstraint(
            "requirement_version_id",
            "evidence_id",
            name="rve_requirement_version_evidence_unique",
        ),
        ForeignKeyConstraint(
            ["project_id", "requirement_version_id"],
            [
                "requirement_versions.project_id",
                "requirement_versions.id",
            ],
            name="rve_project_requirement_version_fkey",
        ),
        ForeignKeyConstraint(
            ["project_id", "evidence_id"],
            ["evidence.project_id", "evidence.id"],
            name="rve_project_evidence_fkey",
        ),
    )
