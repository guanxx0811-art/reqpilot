"""UserStoryVersion ORM Model。"""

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

_CHANGE_SOURCE_VALUES = (
    "'ai_generation','ai_regeneration','ai_refinement','user_edit','user_created','split','merge'"
)


class UserStoryVersionRecord(Base):
    __tablename__ = "user_story_versions"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    story_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    user_role: Mapped[str] = mapped_column(Text, nullable=False)
    goal: Mapped[str] = mapped_column(Text, nullable=False)
    business_value: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    acceptance_criteria: Mapped[object] = mapped_column(JSONB, nullable=False, default=lambda: [])
    business_rules: Mapped[object] = mapped_column(JSONB, nullable=False, default=lambda: [])
    assumptions: Mapped[object] = mapped_column(JSONB, nullable=False, default=lambda: [])
    dependencies: Mapped[object] = mapped_column(JSONB, nullable=False, default=lambda: [])
    risks: Mapped[object] = mapped_column(JSONB, nullable=False, default=lambda: [])
    priority: Mapped[str | None] = mapped_column(String(16), nullable=True)
    change_source: Mapped[str] = mapped_column(String(32), nullable=False)
    change_reason: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    source_batch_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    source_skill_run_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    source_story_ids: Mapped[object] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
    created_by: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)

    __table_args__ = (
        CheckConstraint(
            f"change_source IN ({_CHANGE_SOURCE_VALUES})",
            name="usv_change_source_check",
        ),
        CheckConstraint("version_number >= 1", name="usv_version_number_check"),
        ForeignKeyConstraint(["story_id"], ["user_stories.id"], name="usv_story_id_fkey"),
        ForeignKeyConstraint(
            ["source_batch_id"],
            ["generation_batches.id"],
            name="usv_source_batch_id_fkey",
        ),
        ForeignKeyConstraint(
            ["source_skill_run_id"],
            ["skill_runs.id"],
            name="usv_source_skill_run_id_fkey",
        ),
        UniqueConstraint("story_id", "version_number", name="usv_story_version_unique"),
        Index("usv_story_id_idx", "story_id"),
        Index("usv_story_version_idx", "story_id", "version_number"),
    )
