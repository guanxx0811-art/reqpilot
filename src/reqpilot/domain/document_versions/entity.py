"""DocumentVersion 领域实体。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from uuid import UUID, uuid4

from reqpilot.domain.enums import DocumentType, IndexStatus, ParseStatus, SourceKind


@dataclass(slots=True)
class DocumentVersion:
    """一次具体上传、粘贴或版本快照，创建后不可变。

    不可变指业务身份字段（filename/document_type/source_kind/version_number 等）。
    摄入流程内部状态字段（parse_status/index_status/error/processing_*）由
    Repository 状态方法在短事务内更新。
    """

    project_id: UUID
    document_id: UUID
    document_type: DocumentType
    source_kind: SourceKind
    version_number: int
    id: UUID = field(default_factory=uuid4)
    filename: str | None = None
    document_date: date | None = None
    content_hash: str | None = None
    storage_path: str | None = None
    parse_status: ParseStatus = ParseStatus.PENDING
    parse_error: str | None = None
    index_status: IndexStatus = IndexStatus.NOT_INDEXED
    index_error: str | None = None
    processing_started_at: datetime | None = None
    processing_token: UUID | None = None
    created_at: datetime | None = None

    def __post_init__(self) -> None:
        if self.version_number < 1:
            raise ValueError("version_number 必须 >= 1")
        if self.source_kind is SourceKind.PASTED_TEXT:
            if self.document_type is not DocumentType.PASTED:
                raise ValueError("source_kind=pasted_text 时 document_type 必须为 pasted")
        elif self.source_kind is SourceKind.FILE:
            if self.document_type is DocumentType.PASTED:
                raise ValueError("source_kind=file 时 document_type 不能为 pasted")
            if not self.filename or not self.filename.strip():
                raise ValueError("source_kind=file 时 filename 不能为空")
            self.filename = self.filename.strip()
