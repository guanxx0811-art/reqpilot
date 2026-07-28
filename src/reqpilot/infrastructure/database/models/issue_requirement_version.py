"""IssueRequirementVersion 关联表 ORM Model。"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import ForeignKeyConstraint, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from reqpilot.infrastructure.database.models.base import Base


class IssueRequirementVersionRecord(Base):
    __tablename__ = "issue_requirement_versions"

    project_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    issue_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    requirement_version_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)

    __table_args__ = (
        UniqueConstraint(
            "project_id",
            "issue_id",
            "requirement_version_id",
            name="irv_project_issue_version_unique",
        ),
        ForeignKeyConstraint(
            ["project_id", "issue_id"],
            ["issues.project_id", "issues.id"],
            name="irv_project_issue_fkey",
        ),
        ForeignKeyConstraint(
            ["project_id", "requirement_version_id"],
            ["requirement_versions.project_id", "requirement_versions.id"],
            name="irv_project_version_fkey",
        ),
    )
