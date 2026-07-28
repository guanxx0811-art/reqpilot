"""AnalysisDecisionIssue 关联表 ORM Model。"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import ForeignKeyConstraint, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from reqpilot.infrastructure.database.models.base import Base


class AnalysisDecisionIssueRecord(Base):
    __tablename__ = "analysis_decision_issues"

    project_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    analysis_decision_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    issue_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)

    __table_args__ = (
        UniqueConstraint(
            "project_id",
            "analysis_decision_id",
            "issue_id",
            name="adi_project_decision_issue_unique",
        ),
        ForeignKeyConstraint(
            ["project_id", "analysis_decision_id"],
            ["analysis_decisions.project_id", "analysis_decisions.id"],
            name="adi_project_decision_fkey",
        ),
        ForeignKeyConstraint(
            ["project_id", "issue_id"],
            ["issues.project_id", "issues.id"],
            name="adi_project_issue_fkey",
        ),
    )
