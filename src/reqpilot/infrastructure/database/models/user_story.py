"""UserStory ORM Model。"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from reqpilot.infrastructure.database.models.base import Base

_STATUS_VALUES = "'draft','confirmed','discarded'"


class UserStoryRecord(Base):
    __tablename__ = "user_stories"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    session_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    project_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    origin_batch_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    story_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="draft", server_default="draft"
    )
    adopted_version_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    contains_assumptions: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
    discarded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)

    __table_args__ = (
        CheckConstraint(f"status IN ({_STATUS_VALUES})", name="us_status_check"),
        CheckConstraint("story_number >= 1", name="us_story_number_check"),
        ForeignKeyConstraint(["session_id"], ["brainstorm_sessions.id"], name="us_session_id_fkey"),
        ForeignKeyConstraint(
            ["origin_batch_id"], ["generation_batches.id"], name="us_origin_batch_id_fkey"
        ),
        ForeignKeyConstraint(["project_id"], ["projects.id"], name="us_project_id_fkey"),
        UniqueConstraint("session_id", "story_number", name="us_session_story_unique"),
        Index("us_session_id_idx", "session_id"),
        Index("us_project_id_idx", "project_id"),
        Index("us_status_idx", "status"),
        Index("us_row_version_idx", "id", "row_version"),
        ForeignKeyConstraint(
            ["adopted_version_id"],
            ["user_story_versions.id"],
            name="us_adopted_version_id_fkey",
            use_alter=True,
        ),
    )
