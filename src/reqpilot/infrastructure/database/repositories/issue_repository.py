"""IssueRepository SQLAlchemy 实现。"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from reqpilot.domain.enums import IssueCategory, IssueSeverity, IssueStatus
from reqpilot.domain.issues.entity import Issue, IssueEvidenceLink, IssueRequirementVersionLink
from reqpilot.infrastructure.database.models.issue import IssueRecord
from reqpilot.infrastructure.database.models.issue_evidence import IssueEvidenceRecord
from reqpilot.infrastructure.database.models.issue_requirement_version import (
    IssueRequirementVersionRecord,
)


class SqlAlchemyIssueRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create_many(self, issues: Sequence[Issue]) -> list[Issue]:
        if not issues:
            return []
        now = datetime.now(UTC)
        stmt = (
            insert(IssueRecord)
            .values(
                [
                    {
                        "id": issue.id,
                        "project_id": issue.project_id,
                        "review_run_id": issue.review_run_id,
                        "category": issue.category.value,
                        "severity": issue.severity.value,
                        "status": issue.status.value,
                        "title": issue.title,
                        "description": issue.description,
                        "origin_key": issue.origin_key,
                        "created_at": issue.created_at or now,
                        "updated_at": issue.updated_at or now,
                    }
                    for issue in issues
                ]
            )
            .on_conflict_do_nothing(index_elements=["project_id", "review_run_id", "origin_key"])
        )
        self._session.execute(stmt)
        return list(issues)

    def get_by_origin_key(
        self, project_id: UUID, review_run_id: UUID, origin_key: str
    ) -> Issue | None:
        stmt = select(IssueRecord).where(
            IssueRecord.project_id == project_id,
            IssueRecord.review_run_id == review_run_id,
            IssueRecord.origin_key == origin_key,
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _record_to_entity(record) if record else None

    def list_by_review_run(self, project_id: UUID, review_run_id: UUID) -> list[Issue]:
        stmt = select(IssueRecord).where(
            IssueRecord.project_id == project_id,
            IssueRecord.review_run_id == review_run_id,
        )
        records = self._session.execute(stmt).scalars().all()
        return [_record_to_entity(r) for r in records]

    def link_requirement_versions(self, links: Sequence[IssueRequirementVersionLink]) -> None:
        if not links:
            return
        records: list[IssueRequirementVersionRecord] = []
        for link in links:
            records.append(
                IssueRequirementVersionRecord(
                    project_id=link.project_id,
                    issue_id=link.issue_id,
                    requirement_version_id=link.requirement_version_id,
                )
            )
        stmt = (
            insert(IssueRequirementVersionRecord)
            .values(
                [
                    {
                        "project_id": r.project_id,
                        "issue_id": r.issue_id,
                        "requirement_version_id": r.requirement_version_id,
                    }
                    for r in records
                ]
            )
            .on_conflict_do_nothing()
        )
        self._session.execute(stmt)

    def link_evidence(self, links: Sequence[IssueEvidenceLink]) -> None:
        if not links:
            return
        records: list[IssueEvidenceRecord] = []
        for link in links:
            records.append(
                IssueEvidenceRecord(
                    project_id=link.project_id,
                    issue_id=link.issue_id,
                    evidence_id=link.evidence_id,
                )
            )
        stmt = (
            insert(IssueEvidenceRecord)
            .values(
                [
                    {
                        "project_id": r.project_id,
                        "issue_id": r.issue_id,
                        "evidence_id": r.evidence_id,
                    }
                    for r in records
                ]
            )
            .on_conflict_do_nothing()
        )
        self._session.execute(stmt)

    def list_requirement_version_ids(self, project_id: UUID, issue_id: UUID) -> frozenset[UUID]:
        rows = self._session.execute(
            select(IssueRequirementVersionRecord.requirement_version_id).where(
                IssueRequirementVersionRecord.project_id == project_id,
                IssueRequirementVersionRecord.issue_id == issue_id,
            )
        ).all()
        return frozenset(r.requirement_version_id for r in rows)

    def list_evidence_ids(self, project_id: UUID, issue_id: UUID) -> frozenset[UUID]:
        rows = self._session.execute(
            select(IssueEvidenceRecord.evidence_id).where(
                IssueEvidenceRecord.project_id == project_id,
                IssueEvidenceRecord.issue_id == issue_id,
            )
        ).all()
        return frozenset(r.evidence_id for r in rows)

    def list_by_requirement_id(self, project_id: UUID, requirement_id: UUID) -> list[Issue]:
        from reqpilot.infrastructure.database.models.requirement_version import (
            RequirementVersionRecord,
        )

        stmt = (
            select(IssueRecord)
            .join(
                IssueRequirementVersionRecord,
                IssueRequirementVersionRecord.issue_id == IssueRecord.id,
            )
            .join(
                RequirementVersionRecord,
                RequirementVersionRecord.id == IssueRequirementVersionRecord.requirement_version_id,
            )
            .where(
                IssueRecord.project_id == project_id,
                IssueRequirementVersionRecord.project_id == project_id,
                RequirementVersionRecord.requirement_id == requirement_id,
            )
            .order_by(IssueRecord.created_at.desc())
            .distinct()
        )
        records = self._session.execute(stmt).scalars().all()
        return [_record_to_entity(r) for r in records]


def _record_to_entity(record: IssueRecord) -> Issue:
    return Issue(
        id=record.id,
        project_id=record.project_id,
        review_run_id=record.review_run_id,
        category=IssueCategory(record.category),
        severity=IssueSeverity(record.severity),
        status=IssueStatus(record.status),
        title=record.title,
        description=record.description,
        origin_key=record.origin_key,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )
