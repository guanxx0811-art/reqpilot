"""IssueEvidence 关联表 ORM Model。"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import ForeignKeyConstraint, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from reqpilot.infrastructure.database.models.base import Base


class IssueEvidenceRecord(Base):
    __tablename__ = "issue_evidence"

    project_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    issue_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    evidence_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)

    __table_args__ = (
        UniqueConstraint(
            "project_id",
            "issue_id",
            "evidence_id",
            name="ie_project_issue_evidence_unique",
        ),
        ForeignKeyConstraint(
            ["project_id", "issue_id"],
            ["issues.project_id", "issues.id"],
            name="ie_project_issue_fkey",
        ),
        ForeignKeyConstraint(
            ["project_id", "evidence_id"],
            ["evidence.project_id", "evidence.id"],
            name="ie_project_evidence_fkey",
        ),
    )
