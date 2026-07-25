"""DocumentVersion Repository 协议。"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from reqpilot.domain.document_versions.entity import DocumentVersion


class DocumentVersionRepository(Protocol):
    def create(self, version: DocumentVersion) -> DocumentVersion: ...
    def get_by_id(
        self, project_id: UUID, document_id: UUID, version_id: UUID
    ) -> DocumentVersion | None: ...
    def list_by_document(
        self, project_id: UUID, document_id: UUID
    ) -> Sequence[DocumentVersion]: ...
    def max_version_number(self, project_id: UUID, document_id: UUID) -> int: ...
