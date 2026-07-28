"""IssueRepository Protocol。"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from reqpilot.domain.issues.entity import Issue, IssueEvidenceLink, IssueRequirementVersionLink


class IssueRepository(Protocol):
    def create_many(self, issues: Sequence[Issue]) -> list[Issue]: ...

    def get_by_origin_key(
        self, project_id: UUID, review_run_id: UUID, origin_key: str
    ) -> Issue | None: ...

    def list_by_review_run(self, project_id: UUID, review_run_id: UUID) -> list[Issue]: ...

    def list_requirement_version_ids(self, project_id: UUID, issue_id: UUID) -> frozenset[UUID]: ...

    def list_evidence_ids(self, project_id: UUID, issue_id: UUID) -> frozenset[UUID]: ...

    def list_by_requirement_id(self, project_id: UUID, requirement_id: UUID) -> list[Issue]:
        """列出与该 Requirement 任一版本关联的全部 Issue（按 created_at DESC）。"""
        ...

    def link_requirement_versions(self, links: Sequence[IssueRequirementVersionLink]) -> None: ...

    def link_evidence(self, links: Sequence[IssueEvidenceLink]) -> None: ...
