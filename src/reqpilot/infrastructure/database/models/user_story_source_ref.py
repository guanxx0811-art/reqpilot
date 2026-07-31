"""UserStorySourceRef ORM Model。"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from reqpilot.infrastructure.database.models.base import Base

_FIELD_NAME_VALUES = (
    "'title','user_role','goal','business_value','description',"
    "'acceptance_criteria','business_rules','assumptions','dependencies','risks'"
)
_SOURCE_TYPE_VALUES = "'user_message','project_document','requirement_version','ai_inference'"


class UserStorySourceRefRecord(Base):
    __tablename__ = "user_story_source_refs"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    story_version_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    field_name: Mapped[str] = mapped_column(String(32), nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    source_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    source_version_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    message_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    conclusion_item_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    conclusion_revision_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    display_label: Mapped[str] = mapped_column(
        String(300), nullable=False, default="", server_default=""
    )
    locator: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_inference: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    unavailable_snapshot: Mapped[object] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )

    __table_args__ = (
        CheckConstraint(f"field_name IN ({_FIELD_NAME_VALUES})", name="ussr_field_name_check"),
        CheckConstraint(f"source_type IN ({_SOURCE_TYPE_VALUES})", name="ussr_source_type_check"),
        ForeignKeyConstraint(
            ["story_version_id"],
            ["user_story_versions.id"],
            name="ussr_version_id_fkey",
        ),
        Index("ussr_version_id_idx", "story_version_id"),
        Index("ussr_field_name_idx", "story_version_id", "field_name"),
    )
