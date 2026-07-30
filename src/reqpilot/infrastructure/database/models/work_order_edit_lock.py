"""WorkOrderEditLock ORM Model。"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    String,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from reqpilot.infrastructure.database.models.base import Base


class WorkOrderEditLockRecord(Base):
    __tablename__ = "work_order_edit_locks"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    project_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    work_order_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    client_session_id: Mapped[str] = mapped_column(String(128), nullable=False)
    lock_token: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    acquired_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
    heartbeat_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )

    __table_args__ = (
        CheckConstraint(
            "char_length(client_session_id) BETWEEN 1 AND 128", name="woel_session_id_length_check"
        ),
        ForeignKeyConstraint(["project_id"], ["projects.id"], name="woel_project_id_fkey"),
        ForeignKeyConstraint(["work_order_id"], ["work_orders.id"], name="woel_work_order_fkey"),
        Index("woel_work_order_idx", "work_order_id"),
        Index("woel_lock_token_idx", "lock_token"),
        Index(
            "woel_one_active_lock_per_wo",
            "work_order_id",
            unique=True,
            postgresql_where=text("released_at IS NULL"),
        ),
    )
