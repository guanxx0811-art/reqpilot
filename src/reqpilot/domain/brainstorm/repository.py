"""Brainstorm Repository 协议。"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from reqpilot.domain.brainstorm.entity import BrainstormMessage, BrainstormSession, SkillRun


class BrainstormSessionRepository(Protocol):
    def create(self, session: BrainstormSession) -> BrainstormSession: ...

    def get_by_id(
        self, session_id: UUID, *, project_id: UUID | None = None
    ) -> BrainstormSession | None: ...

    def get_by_id_any(self, session_id: UUID) -> BrainstormSession | None: ...

    def list_all(
        self, *, project_id: UUID | None = None
    ) -> Sequence[BrainstormSession]: ...

    def update(self, session: BrainstormSession) -> BrainstormSession: ...

    def delete(self, session_id: UUID) -> None: ...

    def get_next_sequence(self, session_id: UUID) -> int: ...


class BrainstormMessageRepository(Protocol):
    def create(self, message: BrainstormMessage) -> BrainstormMessage: ...

    def list_by_session(self, session_id: UUID) -> Sequence[BrainstormMessage]: ...

    def find_by_request_id(
        self, session_id: UUID, request_id: UUID
    ) -> BrainstormMessage | None: ...


class SkillRunRepository(Protocol):
    def create(self, run: SkillRun) -> SkillRun: ...

    def get_by_id(self, run_id: UUID) -> SkillRun | None: ...

    def find_by_request_id(
        self, session_id: UUID, request_id: UUID
    ) -> SkillRun | None: ...

    def find_active_by_session(self, session_id: UUID) -> SkillRun | None: ...

    def update(self, run: SkillRun) -> SkillRun: ...

    def find_newer_intent(
        self, session_id: UUID, generation_intent_id: UUID
    ) -> SkillRun | None: ...
