"""摄入 API Schema。"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class PasteCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str


class IngestionVersionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    document_id: UUID
    version_number: int
    filename: str | None
    document_type: str
    source_kind: str
    content_hash: str | None
    storage_path: str | None
    parse_status: str
    index_status: str
    created_at: datetime
