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

    def link_requirement_versions(self, links: Sequence[IssueRequirementVersionLink]) -> None: ...

    def link_evidence(self, links: Sequence[IssueEvidenceLink]) -> None: ...
