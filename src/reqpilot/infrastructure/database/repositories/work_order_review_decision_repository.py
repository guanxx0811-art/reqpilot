"""WorkOrderReviewDecisionRepository SQLAlchemy 实现。"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from reqpilot.domain.errors import ConflictError
from reqpilot.domain.requirements.entity import RequirementVersion
from reqpilot.domain.work_orders.review_decision import (
    RegistryAction,
    WorkOrderReviewDecision,
    WorkOrderReviewDecisionType,
)
from reqpilot.infrastructure.database.models.work_order_review_decision import (
    WorkOrderReviewDecisionRecord,
)


class SqlAlchemyWorkOrderReviewDecisionRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, decision: WorkOrderReviewDecision) -> WorkOrderReviewDecision:
        record = _to_record(decision)
        self._session.add(record)
        try:
            self._session.flush()
        except Exception as e:
            _handle_submission_conflict(self._session, decision, e)
            raise
        return _to_entity(record)

    def create_batch(
        self, decisions: Sequence[WorkOrderReviewDecision]
    ) -> list[WorkOrderReviewDecision]:
        records = [_to_record(d) for d in decisions]
        self._session.add_all(records)
        try:
            self._session.flush()
        except Exception as e:
            _handle_batch_submission_conflict(self._session, decisions, e)
            raise
        return [_to_entity(r) for r in records]

    def list_by_work_order(
        self, project_id: UUID, work_order_id: UUID
    ) -> list[WorkOrderReviewDecision]:
        stmt = (
            select(WorkOrderReviewDecisionRecord)
            .where(
                WorkOrderReviewDecisionRecord.project_id == project_id,
                WorkOrderReviewDecisionRecord.work_order_id == work_order_id,
            )
            .order_by(WorkOrderReviewDecisionRecord.created_at)
        )
        records = self._session.execute(stmt).scalars().all()
        return [_to_entity(r) for r in records]

    def list_by_review_run(
        self, project_id: UUID, review_run_id: UUID
    ) -> list[WorkOrderReviewDecision]:
        stmt = (
            select(WorkOrderReviewDecisionRecord)
            .where(
                WorkOrderReviewDecisionRecord.project_id == project_id,
                WorkOrderReviewDecisionRecord.review_run_id == review_run_id,
            )
            .order_by(WorkOrderReviewDecisionRecord.created_at)
        )
        records = self._session.execute(stmt).scalars().all()
        return [_to_entity(r) for r in records]

    def get_by_submission_id(
        self, project_id: UUID, work_order_id: UUID, submission_id: UUID
    ) -> list[WorkOrderReviewDecision]:
        stmt = select(WorkOrderReviewDecisionRecord).where(
            WorkOrderReviewDecisionRecord.project_id == project_id,
            WorkOrderReviewDecisionRecord.work_order_id == work_order_id,
            WorkOrderReviewDecisionRecord.submission_id == submission_id,
        )
        records = self._session.execute(stmt).scalars().all()
        return [_to_entity(r) for r in records]

    def get_by_requirement(
        self,
        project_id: UUID,
        work_order_id: UUID,
        review_run_id: UUID,
        requirement_id: UUID,
    ) -> WorkOrderReviewDecision | None:
        stmt = select(WorkOrderReviewDecisionRecord).where(
            WorkOrderReviewDecisionRecord.project_id == project_id,
            WorkOrderReviewDecisionRecord.work_order_id == work_order_id,
            WorkOrderReviewDecisionRecord.review_run_id == review_run_id,
            WorkOrderReviewDecisionRecord.requirement_id == requirement_id,
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _to_entity(record) if record else None


# ── Mapping ──


def _to_record(decision: WorkOrderReviewDecision) -> WorkOrderReviewDecisionRecord:
    return WorkOrderReviewDecisionRecord(
        id=decision.id,
        project_id=decision.project_id,
        work_order_id=decision.work_order_id,
        review_run_id=decision.review_run_id,
        requirement_id=decision.requirement_id,
        decision=decision.decision.value,
        edited_content=_version_to_dict(decision.edited_content),
        clarification_note=decision.clarification_note,
        rejection_reason=decision.rejection_reason,
        registry_action=decision.registry_action.value if decision.registry_action else None,
        target_requirement_id=decision.target_requirement_id,
        comment=decision.comment,
        submission_id=decision.submission_id,
        payload_fingerprint=decision.payload_fingerprint,
        actor_id=decision.actor_id,
        decided_at=decision.decided_at,
    )


def _to_entity(record: WorkOrderReviewDecisionRecord) -> WorkOrderReviewDecision:
    return WorkOrderReviewDecision(
        id=record.id,
        project_id=record.project_id,
        work_order_id=record.work_order_id,
        review_run_id=record.review_run_id,
        requirement_id=record.requirement_id,
        decision=WorkOrderReviewDecisionType(record.decision),
        edited_content=_dict_to_version(record.edited_content),
        clarification_note=record.clarification_note,
        rejection_reason=record.rejection_reason,
        registry_action=RegistryAction(record.registry_action) if record.registry_action else None,
        target_requirement_id=record.target_requirement_id,
        comment=record.comment,
        submission_id=record.submission_id,
        payload_fingerprint=record.payload_fingerprint,
        actor_id=record.actor_id,
        decided_at=record.decided_at,
        created_at=record.created_at,
    )


# ── Submission conflict handling ──


def _handle_submission_conflict(
    session: Session, decision: WorkOrderReviewDecision, exc: Exception
) -> None:
    """单条写入冲突：转换为 ConflictError。

    注意：session 可能处于失败状态，不能再做查询。
    指纹比较在 service 层完成。
    """
    if not _is_unique_violation(exc):
        return
    raise ConflictError(
        f"唯一约束冲突：candidate={decision.requirement_id} submission_id={decision.submission_id}"
    ) from exc


def _handle_batch_submission_conflict(
    session: Session, decisions: Sequence[WorkOrderReviewDecision], exc: Exception
) -> None:
    """批量写入冲突：转换为 ConflictError。"""
    if not _is_unique_violation(exc):
        return
    ids = ", ".join(str(d.requirement_id)[:8] for d in decisions[:3])
    raise ConflictError(f"批量写入唯一约束冲突：candidates=[{ids}...]") from exc


# ── JSONB serialization ──


def _version_to_dict(v: RequirementVersion | None) -> dict[str, Any] | None:
    if v is None:
        return None
    from reqpilot.domain.work_orders.edited_content_snapshot import EditedContentSnapshot

    snapshot = EditedContentSnapshot.from_requirement_version(v)
    result = snapshot.model_dump(mode="json")
    # Remove None values after dump for cleaner JSONB
    return {k: v for k, v in result.items() if v is not None}


def _dict_to_version(d: dict[str, Any] | None) -> RequirementVersion | None:
    if d is None:
        return None
    from uuid import UUID, uuid4

    from reqpilot.domain.work_orders.edited_content_snapshot import EditedContentSnapshot

    snapshot = EditedContentSnapshot.model_validate(d)
    pid = UUID(snapshot.project_id) if snapshot.project_id else uuid4()
    rid = UUID(snapshot.requirement_id) if snapshot.requirement_id else uuid4()
    return snapshot.to_requirement_version(project_id=pid, requirement_id=rid)


def _is_unique_violation(exc: Exception) -> bool:
    msg = str(exc).lower()
    return "unique" in msg and ("violat" in msg or "duplicate" in msg)
