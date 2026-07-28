"""AnalysisDecision ORM Model。"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from reqpilot.infrastructure.database.models.base import Base

_RISK_VALUES = "'low','medium','high','critical'"


class AnalysisDecisionRecord(Base):
    __tablename__ = "analysis_decisions"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    project_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    review_run_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    origin_key: Mapped[str] = mapped_column(String(128), nullable=False)
    summary: Mapped[str] = mapped_column(String(500), nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    recommendation: Mapped[str | None] = mapped_column(Text, nullable=True)
    risk_level: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )

    __table_args__ = (
        CheckConstraint(
            f"risk_level IN ({_RISK_VALUES})",
            name="analysis_decisions_risk_check",
        ),
        CheckConstraint(
            "char_length(summary) BETWEEN 1 AND 500",
            name="analysis_decisions_summary_length_check",
        ),
        CheckConstraint(
            "char_length(rationale) BETWEEN 1 AND 4000",
            name="analysis_decisions_rationale_length_check",
        ),
        CheckConstraint(
            "recommendation IS NULL OR char_length(recommendation) BETWEEN 1 AND 2000",
            name="analysis_decisions_recommendation_length_check",
        ),
        CheckConstraint(
            "char_length(origin_key) BETWEEN 1 AND 128",
            name="analysis_decisions_origin_key_length_check",
        ),
        UniqueConstraint("project_id", "id", name="ad_project_id_id_unique"),
        UniqueConstraint(
            "project_id",
            "review_run_id",
            "origin_key",
            name="ad_project_run_origin_key_unique",
        ),
        ForeignKeyConstraint(["project_id"], ["projects.id"], name="ad_project_id_fkey"),
        ForeignKeyConstraint(
            ["project_id", "review_run_id"],
            ["review_runs.project_id", "review_runs.id"],
            name="ad_project_review_run_fkey",
        ),
        Index("ad_project_run_idx", "project_id", "review_run_id"),
    )
