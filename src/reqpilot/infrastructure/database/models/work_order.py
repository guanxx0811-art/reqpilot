"""WorkOrder ORM Model。"""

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
from sqlalchemy.orm import Mapped, mapped_column

from reqpilot.infrastructure.database.models.base import Base

_PHASE_VALUES = "'document_preparation','ai_review','human_review','requirement_registration'"
_STATUS_VALUES = (
    "'draft','ai_review_queued','ai_review_running',"
    "'ai_review_pending_confirmation',"
    "'awaiting_human_review','human_review_in_progress',"
    "'registration_in_progress','registration_failed',"
    "'completed','cancelling','cancelled','cancel_failed'"
)
_INCOMPLETE_STATUSES = (
    "'draft','ai_review_queued','ai_review_running',"
    "'ai_review_pending_confirmation',"
    "'awaiting_human_review','human_review_in_progress',"
    "'registration_in_progress','registration_failed',"
    "'cancelling','cancel_failed'"
)


class WorkOrderRecord(Base):
    __tablename__ = "work_orders"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    project_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    family_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)

    workflow_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    user_business_version: Mapped[str | None] = mapped_column(String(100), nullable=True)

    phase: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="document_preparation",
        server_default="document_preparation",
    )
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="draft", server_default="draft"
    )

    original_requirement: Mapped[str] = mapped_column(Text, nullable=False)
    background: Mapped[str | None] = mapped_column(Text, nullable=True)
    ai_review_goal: Mapped[str | None] = mapped_column(Text, nullable=True)

    source_work_order_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    current_review_run_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )

    __table_args__ = (
        # phase CHECK
        CheckConstraint(
            f"phase in ({_PHASE_VALUES})",
            name="wo_phase_check",
        ),
        # status CHECK
        CheckConstraint(
            f"status in ({_STATUS_VALUES})",
            name="wo_status_check",
        ),
        # workflow_version >= 1
        CheckConstraint(
            "workflow_version >= 1",
            name="wo_workflow_version_check",
        ),
        # UNIQUE：族内版本号唯一
        UniqueConstraint("family_id", "workflow_version", name="wo_family_version_unique"),
        # FK
        ForeignKeyConstraint(["project_id"], ["projects.id"], name="wo_project_id_fkey"),
        # indexes
        Index("wo_project_id_idx", "project_id"),
        Index("wo_family_id_idx", "family_id"),
        Index("wo_status_idx", "status"),
        Index("wo_project_phase_idx", "project_id", "phase"),
        # partial unique：同一版本族最多一个未完成版本
        Index(
            "wo_one_incomplete_per_family",
            "family_id",
            unique=True,
            postgresql_where=(f"status IN ({_INCOMPLETE_STATUSES})"),
        ),
    )
