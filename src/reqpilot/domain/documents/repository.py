"""Document Repository 协议。"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from reqpilot.domain.documents.entity import Document


class DocumentRepository(Protocol):
    def create(self, document: Document) -> Document: ...
    def get_by_id(self, project_id: UUID, document_id: UUID) -> Document | None: ...
    def get_for_update(self, project_id: UUID, document_id: UUID) -> Document | None: ...
    def list_by_project(
        self, project_id: UUID, limit: int = 50, offset: int = 0
    ) -> Sequence[Document]: ...
    def update(self, project_id: UUID, document: Document) -> Document | None: ...
    def soft_delete(self, project_id: UUID, document_id: UUID) -> bool: ...
