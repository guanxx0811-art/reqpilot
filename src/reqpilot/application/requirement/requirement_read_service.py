"""Requirement 只读查询服务。

不修改 Domain Entity、不写入数据库、不调用模型。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

from reqpilot.domain.enums import RequirementStatus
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
class SourceWorkOrderRef:
    work_order_id: str
    workflow_version: int | None = None
    work_order_name: str | None = None
    work_order_status: str | None = None


@dataclass(frozen=True, slots=True)
class RequirementVersionSummary:
    version_id: str
    requirement_id: str
    version_number: int
    title: str
    requirement_type: str | None = None
    status: str = ""
    is_latest: bool = False
    is_current_effective: bool = False
    previous_version_id: str | None = None
    source_work_order: SourceWorkOrderRef | None = None
    registry_action: str | None = None
    created_at: str | None = None


@dataclass(frozen=True, slots=True)
class RequirementVersionDetail:
    version_id: str
    requirement_id: str
    version_number: int
    title: str
    description: str | None = None
    requirement_type: str | None = None
    user_role: str | None = None
    scenario: str | None = None
    expected_behavior: str | None = None
    business_rules: list[str] = field(default_factory=list)
    acceptance_criteria: list[str] = field(default_factory=list)
    risk_level: str | None = None
    confidence: float | None = None
    status: str = ""
    is_latest: bool = False
    is_current_effective: bool = False
    previous_version_id: str | None = None
    source_work_order: SourceWorkOrderRef | None = None
    registry_action: str | None = None
    created_at: str | None = None


@dataclass(frozen=True, slots=True)
class RequirementDetail:
    id: UUID
    project_id: UUID
    origin_key: str
    status: str
    current_version: int
    latest_version: int
    total_versions: int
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
    source_work_order: SourceWorkOrderRef | None = None
    current_effective_version: int | None = None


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
        work_order_repo: Any = None,
        review_run_repo: Any = None,
    ) -> None:
        self._project_repo = project_repo
        self._requirement_repo = requirement_repo
        self._evidence_repo = evidence_repo
        self._issue_repo = issue_repo
        self._decision_repo = decision_repo
        self._action_item_repo = action_item_repo
        self._work_order_repo = work_order_repo
        self._review_run_repo = review_run_repo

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

        # Compute version history info
        all_versions = self._requirement_repo.list_versions(project_id, requirement_id)
        total_versions = len(all_versions)
        latest_version = req.current_version

        # Source WorkOrder for current version
        source_wo = None
        if version is not None and version.review_run_id is not None:
            source_wo = self._resolve_source_work_order(project_id, version.review_run_id)

        # current_effective: the latest version that's not superseded/no_longer_applicable
        current_effective = (
            req.current_version if req.status not in (RequirementStatus.SUPERSEDED,) else None
        )

        return RequirementDetail(
            id=req.id,
            project_id=req.project_id,
            origin_key=req.origin_key,
            status=req.status.value,
            current_version=req.current_version,
            latest_version=latest_version,
            total_versions=total_versions,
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
            source_work_order=source_wo,
            current_effective_version=current_effective,
        )

    # ── 版本历史 ──

    def list_requirement_versions(
        self, project_id: UUID, requirement_id: UUID
    ) -> list[RequirementVersionSummary]:
        """列出某个 Requirement 的全部版本——按 version_number 降序。"""
        req = self._requirement_repo.get_by_id(project_id, requirement_id)
        if req is None:
            raise NotFoundError(f"Requirement {requirement_id} 不存在")

        versions = self._requirement_repo.list_versions(project_id, requirement_id)
        latest_vn = req.current_version
        result: list[RequirementVersionSummary] = []
        for v in sorted(versions, key=lambda x: x.version_number, reverse=True):
            is_latest = v.version_number == latest_vn
            is_current_effective = is_latest and req.status not in (RequirementStatus.SUPERSEDED,)

            source_wo = None
            if v.review_run_id is not None:
                source_wo = self._resolve_source_work_order(project_id, v.review_run_id)

            result.append(
                RequirementVersionSummary(
                    version_id=str(v.id),
                    requirement_id=str(v.requirement_id),
                    version_number=v.version_number,
                    title=v.title,
                    requirement_type=v.requirement_type.value,
                    status=req.status.value,
                    is_latest=is_latest,
                    is_current_effective=is_current_effective,
                    previous_version_id=None,
                    source_work_order=source_wo,
                    registry_action=None,
                    created_at=v.created_at.isoformat() if v.created_at else None,
                )
            )
        return result

    def get_requirement_version_detail(
        self, project_id: UUID, requirement_id: UUID, version_number: int
    ) -> RequirementVersionDetail:
        """获取单个 RequirementVersion 完整详情——只读。"""
        req = self._requirement_repo.get_by_id(project_id, requirement_id)
        if req is None:
            raise NotFoundError(f"Requirement {requirement_id} 不存在")

        versions = self._requirement_repo.list_versions(project_id, requirement_id)
        target = None
        for v in versions:
            if v.version_number == version_number:
                target = v
                break
        if target is None:
            raise NotFoundError(f"Version {version_number} 不属于 Requirement {requirement_id}")

        latest_vn = req.current_version
        is_latest = target.version_number == latest_vn
        is_current_effective = is_latest and req.status not in (RequirementStatus.SUPERSEDED,)

        source_wo = None
        if target.review_run_id is not None:
            source_wo = self._resolve_source_work_order(project_id, target.review_run_id)

        return RequirementVersionDetail(
            version_id=str(target.id),
            requirement_id=str(target.requirement_id),
            version_number=target.version_number,
            title=target.title,
            description=target.description,
            requirement_type=target.requirement_type.value,
            user_role=target.user_role,
            scenario=target.scenario,
            expected_behavior=target.expected_behavior,
            business_rules=list(target.business_rules),
            acceptance_criteria=list(target.acceptance_criteria),
            risk_level=target.risk_level.value,
            confidence=target.confidence,
            status=req.status.value,
            is_latest=is_latest,
            is_current_effective=is_current_effective,
            previous_version_id=None,
            source_work_order=source_wo,
            registry_action=None,
            created_at=target.created_at.isoformat() if target.created_at else None,
        )

    def _resolve_source_work_order(
        self, project_id: UUID, review_run_id: UUID
    ) -> SourceWorkOrderRef | None:
        """通过 review_run_id 解析来源 WorkOrder。"""
        if self._review_run_repo is None or self._work_order_repo is None:
            return None
        try:
            rr = self._review_run_repo.get_by_id(project_id, review_run_id)
            if rr is None or rr.work_order_id is None:
                return None
            wo = self._work_order_repo.get_by_id(project_id, rr.work_order_id)
            if wo is None:
                return None
            return SourceWorkOrderRef(
                work_order_id=str(wo.id),
                workflow_version=wo.workflow_version,
                work_order_name=wo.name,
                work_order_status=wo.status.value,
            )
        except Exception:
            return None
