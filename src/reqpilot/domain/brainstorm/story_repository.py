"""User Story Repository 协议。"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from reqpilot.domain.brainstorm.story_entity import (
    GenerationBatch,
    UserStory,
    UserStorySourceRef,
    UserStoryVersion,
)


class GenerationBatchRepository(Protocol):
    def create(self, batch: GenerationBatch) -> GenerationBatch: ...

    def get_by_id(self, batch_id: UUID) -> GenerationBatch | None: ...

    def list_by_session(
        self, session_id: UUID, *, project_id: UUID | None = None
    ) -> Sequence[GenerationBatch]: ...

    def find_by_request_id(self, session_id: UUID, request_id: UUID) -> GenerationBatch | None: ...

    def get_next_batch_number(self, session_id: UUID) -> int: ...


class UserStoryRepository(Protocol):
    def create(self, story: UserStory) -> UserStory: ...

    def get_by_id(self, story_id: UUID, *, project_id: UUID | None = None) -> UserStory | None: ...

    def list_by_session(
        self,
        session_id: UUID,
        *,
        include_discarded: bool = False,
        project_id: UUID | None = None,
    ) -> Sequence[UserStory]: ...

    def update(self, story: UserStory, *, expected_row_version: int | None = None) -> UserStory: ...

    def get_next_story_number(self, session_id: UUID) -> int: ...

    def count_by_session(self, session_id: UUID) -> int: ...

    def update_project_id(self, session_id: UUID, project_id: UUID) -> int: ...


class UserStoryVersionRepository(Protocol):
    def create(self, version: UserStoryVersion) -> UserStoryVersion: ...

    def get_by_id(self, version_id: UUID) -> UserStoryVersion | None: ...

    def list_by_story(self, story_id: UUID) -> Sequence[UserStoryVersion]: ...

    def get_by_story_and_number(
        self, story_id: UUID, version_number: int
    ) -> UserStoryVersion | None: ...

    def get_next_version_number(self, story_id: UUID) -> int: ...

    def get_version_for_story(
        self, story_id: UUID, version_id: UUID
    ) -> UserStoryVersion | None: ...


class UserStorySourceRefRepository(Protocol):
    def create_batch(self, refs: Sequence[UserStorySourceRef]) -> Sequence[UserStorySourceRef]: ...

    def list_by_version(self, story_version_id: UUID) -> Sequence[UserStorySourceRef]: ...
