"""ModelCallRepository Protocol。"""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from reqpilot.domain.model_calls.entity import ModelCall


class ModelCallRepository(Protocol):
    def create(self, model_call: ModelCall) -> ModelCall: ...

    def list_by_review_run(self, project_id: UUID, review_run_id: UUID) -> list[ModelCall]: ...
