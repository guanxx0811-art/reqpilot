"""ModelCallRepository SQLAlchemy 实现。"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from reqpilot.domain.enums import ModelCallStatus
from reqpilot.domain.model_calls.entity import ModelCall
from reqpilot.domain.modeling import ModelRole
from reqpilot.infrastructure.database.models.model_call import ModelCallRecord


class SqlAlchemyModelCallRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, model_call: ModelCall) -> ModelCall:
        record = ModelCallRecord(
            id=model_call.id,
            project_id=model_call.project_id,
            review_run_id=model_call.review_run_id,
            workflow_execution_id=model_call.workflow_execution_id,
            provider=model_call.provider,
            model=model_call.model,
            model_role=model_call.model_role.value,
            prompt_version=model_call.prompt_version,
            operation=model_call.operation,
            prompt_tokens=model_call.prompt_tokens,
            completion_tokens=model_call.completion_tokens,
            total_tokens=model_call.total_tokens,
            latency_ms=model_call.latency_ms,
            status=model_call.status.value,
            schema_valid=model_call.schema_valid,
            error_type=model_call.error_type,
            created_at=model_call.created_at,
        )
        self._session.add(record)
        self._session.flush()
        return _record_to_entity(record)

    def list_by_review_run(self, project_id: UUID, review_run_id: UUID) -> list[ModelCall]:
        stmt = select(ModelCallRecord).where(
            ModelCallRecord.project_id == project_id,
            ModelCallRecord.review_run_id == review_run_id,
        )
        records = self._session.execute(stmt).scalars().all()
        return [_record_to_entity(r) for r in records]


def _record_to_entity(record: ModelCallRecord) -> ModelCall:
    return ModelCall(
        id=record.id,
        project_id=record.project_id,
        review_run_id=record.review_run_id,
        workflow_execution_id=record.workflow_execution_id,
        provider=record.provider,
        model=record.model,
        model_role=ModelRole(record.model_role),
        prompt_version=record.prompt_version,
        operation=record.operation,
        prompt_tokens=record.prompt_tokens,
        completion_tokens=record.completion_tokens,
        total_tokens=record.total_tokens,
        latency_ms=record.latency_ms,
        status=ModelCallStatus(record.status),
        schema_valid=record.schema_valid,
        error_type=record.error_type,
        created_at=record.created_at,
    )
