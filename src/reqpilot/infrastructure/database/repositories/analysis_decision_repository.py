"""AnalysisDecisionRepository SQLAlchemy 实现。"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from reqpilot.domain.analysis_decisions.entity import (
    AnalysisDecision,
    AnalysisDecisionIssueLink,
)
from reqpilot.domain.enums import RiskLevel
from reqpilot.infrastructure.database.models.analysis_decision import AnalysisDecisionRecord
from reqpilot.infrastructure.database.models.analysis_decision_issue import (
    AnalysisDecisionIssueRecord,
)


class SqlAlchemyAnalysisDecisionRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, decision: AnalysisDecision) -> AnalysisDecision:
        now = datetime.now(UTC)
        stmt = (
            insert(AnalysisDecisionRecord)
            .values(
                {
                    "id": decision.id,
                    "project_id": decision.project_id,
                    "review_run_id": decision.review_run_id,
                    "origin_key": decision.origin_key,
                    "summary": decision.summary,
                    "rationale": decision.rationale,
                    "recommendation": decision.recommendation,
                    "risk_level": decision.risk_level.value,
                    "created_at": decision.created_at or now,
                }
            )
            .on_conflict_do_nothing(index_elements=["project_id", "review_run_id", "origin_key"])
        )
        self._session.execute(stmt)
        return decision

    def get_by_origin_key(
        self, project_id: UUID, review_run_id: UUID, origin_key: str
    ) -> AnalysisDecision | None:
        stmt = select(AnalysisDecisionRecord).where(
            AnalysisDecisionRecord.project_id == project_id,
            AnalysisDecisionRecord.review_run_id == review_run_id,
            AnalysisDecisionRecord.origin_key == origin_key,
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _record_to_entity(record) if record else None

    def list_by_review_run(self, project_id: UUID, review_run_id: UUID) -> list[AnalysisDecision]:
        stmt = select(AnalysisDecisionRecord).where(
            AnalysisDecisionRecord.project_id == project_id,
            AnalysisDecisionRecord.review_run_id == review_run_id,
        )
        records = self._session.execute(stmt).scalars().all()
        return [_record_to_entity(r) for r in records]

    def link_issues(self, links: Sequence[AnalysisDecisionIssueLink]) -> None:
        if not links:
            return
        stmt = (
            insert(AnalysisDecisionIssueRecord)
            .values(
                [
                    {
                        "project_id": link.project_id,
                        "analysis_decision_id": link.analysis_decision_id,
                        "issue_id": link.issue_id,
                    }
                    for link in links
                ]
            )
            .on_conflict_do_nothing()
        )
        self._session.execute(stmt)

    def list_issue_ids(self, project_id: UUID, analysis_decision_id: UUID) -> frozenset[UUID]:
        rows = self._session.execute(
            select(AnalysisDecisionIssueRecord.issue_id).where(
                AnalysisDecisionIssueRecord.project_id == project_id,
                AnalysisDecisionIssueRecord.analysis_decision_id == analysis_decision_id,
            )
        ).all()
        return frozenset(r.issue_id for r in rows)

    def list_by_issue_ids(
        self, project_id: UUID, issue_ids: frozenset[UUID]
    ) -> list[AnalysisDecision]:
        if not issue_ids:
            return []
        stmt = (
            select(AnalysisDecisionRecord)
            .join(
                AnalysisDecisionIssueRecord,
                AnalysisDecisionIssueRecord.analysis_decision_id == AnalysisDecisionRecord.id,
            )
            .where(
                AnalysisDecisionRecord.project_id == project_id,
                AnalysisDecisionIssueRecord.project_id == project_id,
                AnalysisDecisionIssueRecord.issue_id.in_(issue_ids),
            )
            .order_by(AnalysisDecisionRecord.created_at.desc())
            .distinct()
        )
        records = self._session.execute(stmt).scalars().all()
        return [_record_to_entity(r) for r in records]


def _record_to_entity(record: AnalysisDecisionRecord) -> AnalysisDecision:
    return AnalysisDecision(
        id=record.id,
        project_id=record.project_id,
        review_run_id=record.review_run_id,
        origin_key=record.origin_key,
        summary=record.summary,
        rationale=record.rationale,
        recommendation=record.recommendation,
        risk_level=RiskLevel(record.risk_level),
        created_at=record.created_at,
    )
