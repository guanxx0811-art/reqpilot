"""RequirementVersion ORM Model。"""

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


class RequirementVersionRecord(Base):
    __tablename__ = "requirement_versions"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    project_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    requirement_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    review_run_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    requirement_type: Mapped[str] = mapped_column(String(32), nullable=False)
    user_role: Mapped[str | None] = mapped_column(String(200), nullable=True)
    scenario: Mapped[str | None] = mapped_column(Text, nullable=True)
    expected_behavior: Mapped[str | None] = mapped_column(Text, nullable=True)
    business_rules: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    acceptance_criteria: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    risk_level: Mapped[str] = mapped_column(
        String(16), nullable=False, default="medium", server_default="medium"
    )
    confidence: Mapped[float | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )

    __table_args__ = (
        CheckConstraint("version_number >= 1", name="requirement_versions_version_number_check"),
        CheckConstraint(
            "requirement_type in ("
            "'functional','business_rule','permission',"
            "'non_functional','data','integration'"
            ")",
            name="requirement_versions_type_check",
        ),
        CheckConstraint(
            "risk_level in ('low','medium','high','critical')",
            name="requirement_versions_risk_level_check",
        ),
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0.0 AND confidence <= 1.0)",
            name="requirement_versions_confidence_check",
        ),
        UniqueConstraint(
            "requirement_id",
            "version_number",
            name="requirement_versions_requirement_version_unique",
        ),
        UniqueConstraint("project_id", "id", name="requirement_versions_project_id_id_unique"),
        UniqueConstraint(
            "project_id",
            "requirement_id",
            "id",
            name="requirement_versions_project_requirement_id_unique",
        ),
        ForeignKeyConstraint(
            ["project_id", "requirement_id"],
            ["requirements.project_id", "requirements.id"],
            name="requirement_versions_project_requirement_fkey",
        ),
        ForeignKeyConstraint(
            ["project_id", "review_run_id"],
            ["review_runs.project_id", "review_runs.id"],
            name="requirement_versions_project_review_run_fkey",
        ),
    )
