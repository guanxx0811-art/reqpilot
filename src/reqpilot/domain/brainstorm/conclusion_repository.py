"""结构化结论 Repository 协议。"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from reqpilot.domain.brainstorm.conclusion_entity import (
    StructuredConclusionItem,
    StructuredConclusionRevision,
)


class ConclusionItemRepository(Protocol):
    def create(self, item: StructuredConclusionItem) -> StructuredConclusionItem: ...

    def get_by_id(self, item_id: UUID) -> StructuredConclusionItem | None: ...

    def list_by_session(
        self, session_id: UUID, *, include_discarded: bool = False
    ) -> Sequence[StructuredConclusionItem]: ...

    def update(
        self, item: StructuredConclusionItem, *, expected_row_version: int | None = None
    ) -> StructuredConclusionItem: ...


class ConclusionRevisionRepository(Protocol):
    def get_by_id(self, revision_id: UUID) -> StructuredConclusionRevision | None: ...

    def create(self, revision: StructuredConclusionRevision) -> StructuredConclusionRevision: ...

    def list_by_item(self, item_id: UUID) -> Sequence[StructuredConclusionRevision]: ...

    def get_by_item_and_number(
        self, item_id: UUID, revision_number: int
    ) -> StructuredConclusionRevision | None: ...

    def update_resolution(
        self, revision: StructuredConclusionRevision
    ) -> StructuredConclusionRevision: ...
