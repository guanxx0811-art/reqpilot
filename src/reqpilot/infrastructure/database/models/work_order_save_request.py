"""WorkOrderSaveRequest ORM Model — request_id idempotency."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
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


class WorkOrderSaveRequestRecord(Base):
    __tablename__ = "work_order_save_requests"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    project_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    work_order_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    request_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    payload_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    saved_row_version: Mapped[int] = mapped_column(Integer, nullable=False)
    saved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )

    __table_args__ = (
        UniqueConstraint(
            "project_id", "work_order_id", "request_id", name="wosr_request_unique"
        ),
        ForeignKeyConstraint(["project_id"], ["projects.id"], name="wosr_project_id_fkey"),
        ForeignKeyConstraint(
            ["work_order_id"], ["work_orders.id"], name="wosr_work_order_fkey"
        ),
        Index("wosr_request_idx", "project_id", "work_order_id", "request_id"),
    )
