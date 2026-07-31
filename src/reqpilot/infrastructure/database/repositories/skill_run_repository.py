"""SkillRunRepository SQLAlchemy 实现。"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from reqpilot.domain.brainstorm.entity import SkillRun
from reqpilot.domain.brainstorm.state import ACTIVE_RUN_STATUSES
from reqpilot.domain.enums import SkillRunResultStatus, SkillRunStatus
from reqpilot.domain.errors import (
    RequestIdPayloadConflictError,
    SkillRunAlreadyActiveError,
)
from reqpilot.infrastructure.database.models.skill_run import SkillRunRecord

_ACTIVE_LIST = [s.value for s in ACTIVE_RUN_STATUSES]


class SqlAlchemySkillRunRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, run: SkillRun) -> SkillRun:
        # 先检查 request_id 幂等
        existing = self.find_by_request_id(run.session_id, run.request_id)
        if existing is not None:
            if existing.payload_fingerprint == run.payload_fingerprint:
                return existing
            raise RequestIdPayloadConflictError(
                f"request_id {run.request_id} 已存在但 payload fingerprint 不同"
            )

        record = SkillRunRecord(
            id=run.id,
            session_id=run.session_id,
            skill_name=run.skill_name,
            skill_version=run.skill_version,
            prompt_version=run.prompt_version,
            request_id=run.request_id,
            generation_intent_id=run.generation_intent_id,
            payload_fingerprint=run.payload_fingerprint,
            status=run.status.value,
            result_status=run.result_status.value,
            model_provider=run.model_provider,
            model_name=run.model_name,
            model_params_snapshot=run.model_params_snapshot,
            input_tokens=run.input_tokens,
            output_tokens=run.output_tokens,
            latency_ms=run.latency_ms,
            error_type=run.error_type,
            retry_count=run.retry_count,
            started_at=run.started_at,
            completed_at=run.completed_at,
        )
        try:
            self._session.add(record)
            self._session.flush()
        except IntegrityError as e:
            self._session.rollback()
            err_msg = str(e.orig) if hasattr(e, "orig") and e.orig else str(e)

            # 同 session 第二个 active run
            if "sr_one_active_per_session" in err_msg:
                raise SkillRunAlreadyActiveError(
                    f"Session {run.session_id} 已有活跃 SkillRun"
                ) from None

            # request_id 幂等冲突
            existing = self.find_by_request_id(run.session_id, run.request_id)
            if existing is not None:
                if existing.payload_fingerprint == run.payload_fingerprint:
                    return existing
                raise RequestIdPayloadConflictError(
                    f"request_id {run.request_id} 已存在但 payload fingerprint 不同"
                ) from None
            raise

        return _run_to_entity(record)

    def get_by_id(self, run_id: UUID) -> SkillRun | None:
        stmt = select(SkillRunRecord).where(SkillRunRecord.id == run_id)
        record = self._session.execute(stmt).scalar_one_or_none()
        return _run_to_entity(record) if record else None

    def find_by_request_id(
        self, session_id: UUID, request_id: UUID
    ) -> SkillRun | None:
        stmt = select(SkillRunRecord).where(
            SkillRunRecord.session_id == session_id,
            SkillRunRecord.request_id == request_id,
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _run_to_entity(record) if record else None

    def find_active_by_session(self, session_id: UUID) -> SkillRun | None:
        stmt = select(SkillRunRecord).where(
            SkillRunRecord.session_id == session_id,
            SkillRunRecord.status.in_(_ACTIVE_LIST),
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _run_to_entity(record) if record else None

    def update(self, run: SkillRun) -> SkillRun:
        stmt = select(SkillRunRecord).where(SkillRunRecord.id == run.id)
        record = self._session.execute(stmt).scalar_one_or_none()
        if record is None:
            from reqpilot.domain.errors import NotFoundError

            raise NotFoundError(f"SkillRun {run.id} 不存在")

        record.status = run.status.value
        record.result_status = run.result_status.value
        record.model_provider = run.model_provider
        record.model_name = run.model_name
        record.model_params_snapshot = run.model_params_snapshot
        record.input_tokens = run.input_tokens
        record.output_tokens = run.output_tokens
        record.latency_ms = run.latency_ms
        record.error_type = run.error_type
        record.retry_count = run.retry_count
        record.started_at = run.started_at
        record.completed_at = run.completed_at
        record.updated_at = datetime.now(UTC)
        self._session.flush()
        return _run_to_entity(record)

    def find_newer_intent(
        self, session_id: UUID, generation_intent_id: UUID
    ) -> SkillRun | None:
        stmt = (
            select(SkillRunRecord)
            .where(
                SkillRunRecord.session_id == session_id,
                SkillRunRecord.generation_intent_id != generation_intent_id,
                SkillRunRecord.created_at
                > select(SkillRunRecord.created_at)
                .where(SkillRunRecord.generation_intent_id == generation_intent_id)
                .scalar_subquery(),
            )
            .order_by(SkillRunRecord.created_at.desc())
            .limit(1)
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _run_to_entity(record) if record else None


def _run_to_entity(record: SkillRunRecord) -> SkillRun:
    return SkillRun(
        id=record.id,
        session_id=record.session_id,
        skill_name=record.skill_name,
        skill_version=record.skill_version,
        prompt_version=record.prompt_version,
        request_id=record.request_id,
        generation_intent_id=record.generation_intent_id,
        payload_fingerprint=record.payload_fingerprint,
        status=SkillRunStatus(record.status),
        result_status=SkillRunResultStatus(record.result_status),
        model_provider=record.model_provider,
        model_name=record.model_name,
        model_params_snapshot=record.model_params_snapshot,
        input_tokens=record.input_tokens,
        output_tokens=record.output_tokens,
        latency_ms=record.latency_ms,
        error_type=record.error_type,
        retry_count=record.retry_count,
        started_at=record.started_at,
        completed_at=record.completed_at,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )
