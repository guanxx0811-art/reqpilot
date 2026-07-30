"""WorkOrderDocumentVersion ORM Model——工作单与文档版本的关联。"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKeyConstraint, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from reqpilot.infrastructure.database.models.base import Base


class WorkOrderDocumentVersionRecord(Base):
    __tablename__ = "work_order_document_versions"

    work_order_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    document_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    document_version_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )

    __table_args__ = (
        ForeignKeyConstraint(["work_order_id"], ["work_orders.id"], name="wodv_work_order_id_fkey"),
    )
