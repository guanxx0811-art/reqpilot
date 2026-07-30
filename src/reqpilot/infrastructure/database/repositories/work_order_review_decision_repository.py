"""WorkOrderReviewDecisionRepository SQLAlchemy 实现。"""

from __future__ import annotations

from collections.abc import Sequence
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
            if _is_unique_violation(e):
                raise ConflictError(
                    f"该 AI 候选已有审核决定，或 submission_id {decision.submission_id} 已存在"
                ) from e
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
            if _is_unique_violation(e):
                raise ConflictError("审核决定写入冲突：可能存在重复候选或 submission_id") from e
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
        actor_id=record.actor_id,
        decided_at=record.decided_at,
        created_at=record.created_at,
    )


def _version_to_dict(v: RequirementVersion | None) -> dict | None:
    if v is None:
        return None
    from dataclasses import asdict

    d = asdict(v)
    # Convert UUID fields to strings for JSONB
    for field_name in ("id", "project_id", "requirement_id", "review_run_id"):
        if field_name in d and isinstance(d[field_name], UUID):
            d[field_name] = str(d[field_name])
    # Convert enums
    if "requirement_type" in d and hasattr(d["requirement_type"], "value"):
        d["requirement_type"] = d["requirement_type"].value
    if "risk_level" in d and hasattr(d["risk_level"], "value"):
        d["risk_level"] = d["risk_level"].value
    # Convert datetime
    if "created_at" in d and d["created_at"] is not None:
        d["created_at"] = d["created_at"].isoformat()
    return d


def _dict_to_version(d: dict | None) -> RequirementVersion | None:
    if d is None:
        return None
    from reqpilot.domain.enums import RequirementType, RiskLevel

    return RequirementVersion(
        project_id=UUID(d["project_id"]),
        requirement_id=UUID(d["requirement_id"]),
        version_number=int(d["version_number"]),
        title=str(d["title"]),
        requirement_type=RequirementType(d["requirement_type"]),
        id=UUID(d["id"]) if "id" in d else None,
        review_run_id=UUID(d["review_run_id"]) if d.get("review_run_id") else None,
        description=d.get("description"),
        user_role=d.get("user_role"),
        scenario=d.get("scenario"),
        expected_behavior=d.get("expected_behavior"),
        business_rules=tuple(d.get("business_rules", ())),
        acceptance_criteria=tuple(d.get("acceptance_criteria", ())),
        risk_level=RiskLevel(d.get("risk_level", "medium")),
        confidence=float(d["confidence"]) if d.get("confidence") is not None else None,
    )


def _is_unique_violation(exc: Exception) -> bool:
    """检测 PostgreSQL unique constraint violation。"""
    msg = str(exc).lower()
    return "unique" in msg and ("violat" in msg or "duplicate" in msg)
