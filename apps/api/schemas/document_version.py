"""DocumentVersion API Schema。"""

from __future__ import annotations

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, field_validator

_VALID_DOCUMENT_TYPES = ("pdf", "docx", "pptx", "xlsx", "txt", "pasted")
_VALID_SOURCE_KINDS = ("file", "pasted_text")


class DocumentVersionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_type: str
    source_kind: str
    filename: str | None = None
    document_date: date | None = None

    @field_validator("document_type")
    @classmethod
    def _validate_document_type(cls, v: str) -> str:
        if v not in _VALID_DOCUMENT_TYPES:
            raise ValueError("document_type 非法")
        return v

    @field_validator("source_kind")
    @classmethod
    def _validate_source_kind(cls, v: str) -> str:
        if v not in _VALID_SOURCE_KINDS:
            raise ValueError("source_kind 非法")
        return v

    @field_validator("filename")
    @classmethod
    def _trim_filename(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return v.strip() or None


class DocumentVersionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    document_id: UUID
    version_number: int
    filename: str | None
    document_type: str
    source_kind: str
    document_date: date | None
    content_hash: str | None
    storage_path: str | None
    parse_status: str
    created_at: datetime
