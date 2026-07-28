"""Requirement 只读查询服务。

不修改 Domain Entity、不写入数据库、不调用模型。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from reqpilot.domain.errors import NotFoundError


@dataclass(frozen=True, slots=True)
class RequirementSummary:
    id: UUID
    project_id: UUID
    origin_key: str
    status: str
    requirement_type: str | None
    title: str | None
    risk_level: str | None
    current_version: int
    created_at: datetime | None


@dataclass(frozen=True, slots=True)
class EvidenceSummary:
    evidence_id: UUID
    relation: str
    text_snippet: str
    reference: str
    chunk_index: int


@dataclass(frozen=True, slots=True)
class IssueSummary:
    issue_id: UUID
    category: str
    severity: str
    status: str
    title: str
    origin_key: str


@dataclass(frozen=True, slots=True)
class DecisionSummary:
    decision_id: UUID
    summary: str
    risk_level: str
    recommendation: str | None


@dataclass(frozen=True, slots=True)
class ActionItemSummary:
    action_item_id: UUID
    description: str
    status: str
    source_issue_id: UUID | None


@dataclass(frozen=True, slots=True)
class RequirementDetail:
    id: UUID
    project_id: UUID
    origin_key: str
    status: str
    current_version: int
    created_at: datetime | None
    title: str | None
    description: str | None
    requirement_type: str | None
    user_role: str | None
    scenario: str | None
    expected_behavior: str | None
    business_rules: tuple[str, ...] = ()
    acceptance_criteria: tuple[str, ...] = ()
    risk_level: str | None = None
    confidence: float | None = None
    evidence: tuple[EvidenceSummary, ...] = ()
    issues: tuple[IssueSummary, ...] = ()
    analysis_decisions: tuple[DecisionSummary, ...] = ()
    action_items: tuple[ActionItemSummary, ...] = ()


class RequirementReadService:
    """Requirement 只读查询服务——不修改任何数据。"""

    def __init__(
        self,
        project_repo: Any,
        requirement_repo: Any,
        evidence_repo: Any,
        issue_repo: Any,
        decision_repo: Any,
        action_item_repo: Any,
    ) -> None:
        self._project_repo = project_repo
        self._requirement_repo = requirement_repo
        self._evidence_repo = evidence_repo
        self._issue_repo = issue_repo
        self._decision_repo = decision_repo
        self._action_item_repo = action_item_repo

    def list_requirements(
        self,
        project_id: UUID,
        requirement_type: str | None = None,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[RequirementSummary]:
        # Project 存在性校验
        project = self._project_repo.get_by_id(project_id)
        if project is None:
            raise NotFoundError(f"Project {project_id} 不存在")

        requirements = self._requirement_repo.list_by_project(
            project_id,
            limit=limit,
            offset=offset,
            requirement_type=requirement_type,
            status=status,
        )
        summaries: list[RequirementSummary] = []
        for req in requirements:
            version = self._requirement_repo.get_current_version(project_id, req.id)
            summaries.append(
                RequirementSummary(
                    id=req.id,
                    project_id=req.project_id,
                    origin_key=req.origin_key,
                    status=req.status.value,
                    requirement_type=version.requirement_type.value if version else None,
                    title=version.title if version else None,
                    risk_level=version.risk_level.value if version else None,
                    current_version=req.current_version,
                    created_at=req.created_at,
                )
            )
        return summaries

    def get_requirement_detail(self, project_id: UUID, requirement_id: UUID) -> RequirementDetail:
        # Project 存在性校验
        project = self._project_repo.get_by_id(project_id)
        if project is None:
            raise NotFoundError(f"Project {project_id} 不存在")

        req = self._requirement_repo.get_by_id(project_id, requirement_id)
        if req is None:
            raise NotFoundError(f"Requirement {requirement_id} 不存在")
        version = self._requirement_repo.get_current_version(project_id, requirement_id)

        # Evidence
        evidence_summaries: list[EvidenceSummary] = []
        if version is not None:
            ev_list = self._evidence_repo.list_for_requirement_version(project_id, version.id)
            for ev, rel in ev_list:
                text = ev.text_snapshot
                evidence_summaries.append(
                    EvidenceSummary(
                        evidence_id=ev.id,
                        relation=rel.value,
                        text_snippet=text[:200] if len(text) > 200 else text,
                        reference=ev.reference_snapshot,
                        chunk_index=ev.chunk_index,
                    )
                )

        # Issues
        issues = self._issue_repo.list_by_requirement_id(project_id, requirement_id)
        issue_ids = frozenset(i.id for i in issues)
        issue_summaries: list[IssueSummary] = [
            IssueSummary(
                issue_id=i.id,
                category=i.category.value,
                severity=i.severity.value,
                status=i.status.value,
                title=i.title,
                origin_key=i.origin_key,
            )
            for i in issues
        ]

        # AnalysisDecisions (through issues)
        decisions = self._decision_repo.list_by_issue_ids(project_id, issue_ids)
        decision_summaries: list[DecisionSummary] = [
            DecisionSummary(
                decision_id=d.id,
                summary=d.summary,
                risk_level=d.risk_level.value,
                recommendation=d.recommendation,
            )
            for d in decisions
        ]

        # ActionItems (through issues)
        action_items = self._action_item_repo.list_by_source_issue_ids(project_id, issue_ids)
        action_item_summaries: list[ActionItemSummary] = [
            ActionItemSummary(
                action_item_id=a.id,
                description=a.description,
                status=a.status.value,
                source_issue_id=a.source_issue_id,
            )
            for a in action_items
        ]

        return RequirementDetail(
            id=req.id,
            project_id=req.project_id,
            origin_key=req.origin_key,
            status=req.status.value,
            current_version=req.current_version,
            created_at=req.created_at,
            title=version.title if version else None,
            description=version.description if version else None,
            requirement_type=version.requirement_type.value if version else None,
            user_role=version.user_role if version else None,
            scenario=version.scenario if version else None,
            expected_behavior=version.expected_behavior if version else None,
            business_rules=version.business_rules if version else (),
            acceptance_criteria=version.acceptance_criteria if version else (),
            risk_level=version.risk_level.value if version else None,
            confidence=version.confidence if version else None,
            evidence=tuple(evidence_summaries),
            issues=tuple(issue_summaries),
            analysis_decisions=tuple(decision_summaries),
            action_items=tuple(action_item_summaries),
        )
