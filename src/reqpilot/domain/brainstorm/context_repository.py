"""会话上下文选择 Repository 协议。"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from reqpilot.domain.brainstorm.context_entity import SessionContextSelection


class SessionContextSelectionRepository(Protocol):
    def create(self, selection: SessionContextSelection) -> SessionContextSelection: ...

    def list_active(self, session_id: UUID) -> Sequence[SessionContextSelection]: ...

    def find_active(
        self, session_id: UUID, resource_type: str, resource_id: UUID
    ) -> SessionContextSelection | None: ...

    def remove(self, selection_id: UUID) -> SessionContextSelection: ...
