"""PersistReviewAnalysisService——单个业务事务内原子持久化分析结果。

持久化：Issue + IssueRequirementVersionLink + IssueEvidenceLink
       + AnalysisDecision + AnalysisDecisionIssueLink + ActionItem。
使用 deterministic origin_key + origin_key 幂等。
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from reqpilot.application.ai.candidate_mapping import CandidateHandle
from reqpilot.application.ai.citation_mapping import CitationCatalog
from reqpilot.application.ai.issue_catalog import HandledIssueCandidate, IssueCandidateCatalog
from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.application.review.persist_requirement_candidates_service import (
    PersistenceResult,
)
from reqpilot.application.review.report_catalog import ValidatedReport
from reqpilot.domain.action_items.entity import ActionItem
from reqpilot.domain.analysis_decisions.entity import (
    AnalysisDecision,
    AnalysisDecisionIssueLink,
)
from reqpilot.domain.enums import RiskLevel
from reqpilot.domain.errors import ConflictError
from reqpilot.domain.issues.entity import (
    Issue,
    IssueEvidenceLink,
    IssueRequirementVersionLink,
)

ORIGIN_KEY_SCHEMA = "p5b5_v1"


def _make_issue_origin_key(
    project_id: UUID, review_run_id: UUID, candidate: HandledIssueCandidate
) -> str:
    payload = {
        "schema": ORIGIN_KEY_SCHEMA,
        "entity": "issue",
        "project_id": str(project_id),
        "review_run_id": str(review_run_id),
        "fingerprint": candidate.fingerprint(),
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return f"issue:{hashlib.sha256(raw.encode('utf-8')).hexdigest()[:64]}"


def _make_decision_origin_key(project_id: UUID, review_run_id: UUID, summary: str) -> str:
    payload = {
        "schema": ORIGIN_KEY_SCHEMA,
        "entity": "analysis_decision",
        "project_id": str(project_id),
        "review_run_id": str(review_run_id),
        "summary": summary.strip().casefold(),
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return f"ad:{hashlib.sha256(raw.encode('utf-8')).hexdigest()[:64]}"


def _make_action_item_origin_key(
    project_id: UUID,
    review_run_id: UUID,
    description: str,
    source_issue_handles: tuple[str, ...],
) -> str:
    payload = {
        "schema": ORIGIN_KEY_SCHEMA,
        "entity": "action_item",
        "project_id": str(project_id),
        "review_run_id": str(review_run_id),
        "description": description.strip().casefold(),
        "source_issue_handles": sorted(source_issue_handles),
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return f"ai:{hashlib.sha256(raw.encode('utf-8')).hexdigest()[:64]}"


@dataclass(frozen=True, slots=True)
class PersistAnalysisResult:
    created_issue_count: int
    created_action_item_count: int


class PersistReviewAnalysisService:
    def __init__(self, uow_factory: Callable[[], UnitOfWork]) -> None:
        self._uow_factory = uow_factory

    def execute(
        self,
        *,
        project_id: UUID,
        review_run_id: UUID,
        issue_catalog: IssueCandidateCatalog,
        citation_catalog: CitationCatalog,
        persistence_result: PersistenceResult,
        report: ValidatedReport,
        risk_level: RiskLevel,
    ) -> PersistAnalysisResult:
        """原子持久化全部分析结果。

        persistence_result 提供 R handle → requirement_version_id 映射。
        所有 origin_key 幂等：相同内容复用，不同内容 ConflictError。
        """
        # Build R handle → version ID mapping
        r_handle_to_version_id: dict[CandidateHandle, UUID] = {}
        for b in persistence_result.bindings:
            r_handle_to_version_id[b.candidate_handle] = b.requirement_version_id

        uow = self._uow_factory()
        with uow:
            # ── Issues ──
            # 分离新/复用 Issue；已存在的 origin_key 只做内容校验
            candidates_to_create: list[tuple[HandledIssueCandidate, str]] = []
            all_issue_map: dict[str, Issue] = {}

            for c in issue_catalog.candidates:
                origin_key = _make_issue_origin_key(project_id, review_run_id, c)
                existing = uow.issues.get_by_origin_key(project_id, review_run_id, origin_key)
                if existing is not None:
                    _verify_issue_match(existing, c, origin_key)
                    all_issue_map[origin_key] = existing
                else:
                    candidates_to_create.append((c, origin_key))

            # 批量创建新 Issue
            if candidates_to_create:
                new_issues = [
                    Issue(
                        project_id=project_id,
                        review_run_id=review_run_id,
                        category=c.category,
                        severity=c.severity_hint,
                        title=c.title,
                        description=c.description,
                        origin_key=ok,
                    )
                    for c, ok in candidates_to_create
                ]
                created = uow.issues.create_many(new_issues)
                for ci in created:
                    all_issue_map[ci.origin_key] = ci

            # ── Issue ↔ RequirementVersion links ──
            rv_links: list[IssueRequirementVersionLink] = []
            for c in issue_catalog.candidates:
                origin_key = _make_issue_origin_key(project_id, review_run_id, c)
                issue = all_issue_map[origin_key]
                for rh in c.requirement_handles:
                    rv_id = r_handle_to_version_id.get(rh)
                    if rv_id is None:
                        raise ConflictError(
                            f"Issue {origin_key} 引用未知 requirement handle: {rh}"
                        )
                    rv_links.append(
                        IssueRequirementVersionLink(
                            project_id=project_id,
                            issue_id=issue.id,
                            requirement_version_id=rv_id,
                        )
                    )
            if rv_links:
                uow.issues.link_requirement_versions(rv_links)

            # ── Issue ↔ Evidence links ──
            ev_links: list[IssueEvidenceLink] = []
            for c in issue_catalog.candidates:
                origin_key = _make_issue_origin_key(project_id, review_run_id, c)
                issue = all_issue_map[origin_key]
                for ch in c.citation_handles:
                    binding = citation_catalog.resolve(ch)
                    ev_links.append(
                        IssueEvidenceLink(
                            project_id=project_id,
                            issue_id=issue.id,
                            evidence_id=binding.evidence_id,
                        )
                    )
            if ev_links:
                uow.issues.link_evidence(ev_links)

            # ── AnalysisDecision ──
            ad_origin_key = _make_decision_origin_key(
                project_id, review_run_id, report.decision_summary
            )
            existing_ad = uow.analysis_decisions.get_by_origin_key(
                project_id, review_run_id, ad_origin_key
            )
            if existing_ad is not None:
                if _decision_content_changed(existing_ad, report):
                    raise ConflictError(
                        f"AnalysisDecision origin_key {ad_origin_key} 已有不同内容"
                    )
                decision = existing_ad
            else:
                decision = uow.analysis_decisions.create(
                    AnalysisDecision(
                        project_id=project_id,
                        review_run_id=review_run_id,
                        origin_key=ad_origin_key,
                        summary=report.decision_summary,
                        rationale=report.decision_rationale,
                        recommendation=report.decision_recommendation,
                        risk_level=risk_level,
                    )
                )

            # ── AnalysisDecision ↔ Issue links ──
            ad_links: list[AnalysisDecisionIssueLink] = []
            for ih in report.decision_issue_handles:
                candidate = issue_catalog.resolve(ih)
                origin_key = _make_issue_origin_key(project_id, review_run_id, candidate)
                linked_issue = all_issue_map[origin_key]
                ad_links.append(
                    AnalysisDecisionIssueLink(
                        project_id=project_id,
                        analysis_decision_id=decision.id,
                        issue_id=linked_issue.id,
                    )
                )
            if ad_links:
                uow.analysis_decisions.link_issues(ad_links)

            # ── ActionItems ──
            ai_count = 0
            for vai in report.action_items:
                ih_strs = tuple(str(h) for h in vai.source_issue_handles)
                ai_origin_key = _make_action_item_origin_key(
                    project_id, review_run_id, vai.description, ih_strs
                )
                existing_ai = uow.action_items.get_by_origin_key(
                    project_id, review_run_id, ai_origin_key
                )
                if existing_ai is not None:
                    continue

                src_issue_id: UUID | None = None
                if vai.source_issue_handles:
                    src_candidate = issue_catalog.resolve(vai.source_issue_handles[0])
                    src_ok = _make_issue_origin_key(
                        project_id, review_run_id, src_candidate
                    )
                    src_issue_id = all_issue_map[src_ok].id

                uow.action_items.create_many(
                    [
                        ActionItem(
                            project_id=project_id,
                            review_run_id=review_run_id,
                            origin_key=ai_origin_key,
                            description=vai.description,
                            source_issue_id=src_issue_id,
                            source_analysis_decision_id=decision.id,
                        )
                    ]
                )
                ai_count += 1

            uow.commit()

        return PersistAnalysisResult(
            created_issue_count=len(all_issue_map),
            created_action_item_count=ai_count,
        )


def _verify_issue_match(
    existing: Issue, candidate: HandledIssueCandidate, origin_key: str
) -> None:
    if (
        existing.category != candidate.category
        or existing.title != candidate.title
        or existing.description != candidate.description
    ):
        raise ConflictError(f"Issue origin_key {origin_key} 已有不同内容")


def _decision_content_changed(existing: AnalysisDecision, report: ValidatedReport) -> bool:
    return (
        existing.summary != report.decision_summary
        or existing.rationale != report.decision_rationale
        or existing.recommendation != report.decision_recommendation
    )
