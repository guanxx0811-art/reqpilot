"""PersistReviewAnalysisService——单个业务事务内原子持久化分析结果。

持久化：Issue + IssueRequirementVersionLink + IssueEvidenceLink
       + AnalysisDecision + AnalysisDecisionIssueLink + ActionItem。
使用 deterministic origin_key + 完整 link-set 幂等验证。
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


def _issue_origin_key(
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


def _decision_origin_key(project_id: UUID, review_run_id: UUID, summary: str) -> str:
    payload = {
        "schema": ORIGIN_KEY_SCHEMA,
        "entity": "analysis_decision",
        "project_id": str(project_id),
        "review_run_id": str(review_run_id),
        "summary": summary.strip().casefold(),
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return f"ad:{hashlib.sha256(raw.encode('utf-8')).hexdigest()[:64]}"


def _action_item_origin_key(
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
        r_handle_to_rv: dict[CandidateHandle, UUID] = {
            b.candidate_handle: b.requirement_version_id for b in persistence_result.bindings
        }

        # Precompute expected link sets
        expected_rv_ids: dict[str, frozenset[UUID]] = {}
        expected_ev_ids: dict[str, frozenset[UUID]] = {}
        for c in issue_catalog.candidates:
            ok = _issue_origin_key(project_id, review_run_id, c)
            try:
                expected_rv_ids[ok] = frozenset(r_handle_to_rv[rh] for rh in c.requirement_handles)
            except KeyError as e:
                raise ConflictError(f"Issue {ok} 引用未知 requirement handle: {e.args[0]}") from e
            expected_ev_ids[ok] = frozenset(
                citation_catalog.resolve(ch).evidence_id for ch in c.citation_handles
            )

        uow = self._uow_factory()
        with uow:
            # ── Issues ──
            new_issues: list[Issue] = []
            all_issues: dict[str, Issue] = {}

            for c in issue_catalog.candidates:
                ok = _issue_origin_key(project_id, review_run_id, c)
                existing = uow.issues.get_by_origin_key(project_id, review_run_id, ok)
                if existing is not None:
                    _verify_issue(existing, c, ok)
                    # verify link sets match
                    actual_rv = uow.issues.list_requirement_version_ids(project_id, existing.id)
                    if actual_rv != expected_rv_ids[ok]:
                        raise ConflictError(
                            f"Issue {ok}: RequirementVersion link set 与已存在记录不一致"
                        )
                    actual_ev = uow.issues.list_evidence_ids(project_id, existing.id)
                    if actual_ev != expected_ev_ids[ok]:
                        raise ConflictError(f"Issue {ok}: Evidence link set 与已存在记录不一致")
                    all_issues[ok] = existing
                else:
                    issue = Issue(
                        project_id=project_id,
                        review_run_id=review_run_id,
                        category=c.category,
                        severity=c.severity_hint,
                        title=c.title,
                        description=c.description,
                        origin_key=ok,
                    )
                    new_issues.append(issue)
                    all_issues[ok] = issue

            if new_issues:
                created = uow.issues.create_many(new_issues)
                for ci in created:
                    all_issues[ci.origin_key] = ci

            # Create links (ON CONFLICT DO NOTHING — link set verified above)
            rv_links: list[IssueRequirementVersionLink] = []
            ev_links: list[IssueEvidenceLink] = []
            for c in issue_catalog.candidates:
                ok = _issue_origin_key(project_id, review_run_id, c)
                issue = all_issues[ok]
                for rh in c.requirement_handles:
                    rv_id = r_handle_to_rv[rh]
                    rv_links.append(
                        IssueRequirementVersionLink(
                            project_id=project_id,
                            issue_id=issue.id,
                            requirement_version_id=rv_id,
                        )
                    )
                for ch in c.citation_handles:
                    b = citation_catalog.resolve(ch)
                    ev_links.append(
                        IssueEvidenceLink(
                            project_id=project_id,
                            issue_id=issue.id,
                            evidence_id=b.evidence_id,
                        )
                    )
            if rv_links:
                uow.issues.link_requirement_versions(rv_links)
            if ev_links:
                uow.issues.link_evidence(ev_links)

            # ── AnalysisDecision ──
            ad_ok = _decision_origin_key(project_id, review_run_id, report.decision_summary)
            expected_ad_issues = frozenset(
                all_issues[
                    _issue_origin_key(
                        project_id,
                        review_run_id,
                        issue_catalog.resolve(ih),
                    )
                ].id
                for ih in report.decision_issue_handles
            )

            existing_ad = uow.analysis_decisions.get_by_origin_key(project_id, review_run_id, ad_ok)
            if existing_ad is not None:
                if _decision_changed(existing_ad, report, risk_level):
                    raise ConflictError(f"AnalysisDecision origin_key {ad_ok} 已有不同内容")
                actual_ad_issues = uow.analysis_decisions.list_issue_ids(project_id, existing_ad.id)
                if actual_ad_issues != expected_ad_issues:
                    raise ConflictError(
                        f"AnalysisDecision {ad_ok}: Issue link set 与已存在记录不一致"
                    )
                decision = existing_ad
            else:
                decision = uow.analysis_decisions.create(
                    AnalysisDecision(
                        project_id=project_id,
                        review_run_id=review_run_id,
                        origin_key=ad_ok,
                        summary=report.decision_summary,
                        rationale=report.decision_rationale,
                        recommendation=report.decision_recommendation,
                        risk_level=risk_level,
                    )
                )
                ad_links = [
                    AnalysisDecisionIssueLink(
                        project_id=project_id,
                        analysis_decision_id=decision.id,
                        issue_id=issue_id,
                    )
                    for issue_id in expected_ad_issues
                ]
                if ad_links:
                    uow.analysis_decisions.link_issues(ad_links)

            # ── ActionItems ──
            ai_count = 0
            for vai in report.action_items:
                ih_strs = tuple(str(h) for h in vai.source_issue_handles)
                ai_ok = _action_item_origin_key(project_id, review_run_id, vai.description, ih_strs)

                expected_src_issue_id: UUID | None = None
                if vai.source_issue_handles:
                    src_c = issue_catalog.resolve(vai.source_issue_handles[0])
                    src_ok = _issue_origin_key(project_id, review_run_id, src_c)
                    expected_src_issue_id = all_issues[src_ok].id

                existing_ai = uow.action_items.get_by_origin_key(project_id, review_run_id, ai_ok)
                if existing_ai is not None:
                    if (
                        existing_ai.description != vai.description
                        or existing_ai.source_issue_id != expected_src_issue_id
                        or existing_ai.source_analysis_decision_id != decision.id
                    ):
                        raise ConflictError(f"ActionItem origin_key {ai_ok} 已有不同内容或 source")
                    continue

                uow.action_items.create_many(
                    [
                        ActionItem(
                            project_id=project_id,
                            review_run_id=review_run_id,
                            origin_key=ai_ok,
                            description=vai.description,
                            source_issue_id=expected_src_issue_id,
                            source_analysis_decision_id=decision.id,
                        )
                    ]
                )
                ai_count += 1

            uow.commit()

        return PersistAnalysisResult(
            created_issue_count=len(all_issues),
            created_action_item_count=ai_count,
        )


def _verify_issue(existing: Issue, candidate: HandledIssueCandidate, origin_key: str) -> None:
    if (
        existing.category != candidate.category
        or existing.severity != candidate.severity_hint
        or existing.title != candidate.title
        or existing.description != candidate.description
    ):
        raise ConflictError(f"Issue origin_key {origin_key} 已有不同内容")


def _decision_changed(
    existing: AnalysisDecision, report: ValidatedReport, risk_level: RiskLevel
) -> bool:
    return (
        existing.summary != report.decision_summary
        or existing.rationale != report.decision_rationale
        or existing.recommendation != report.decision_recommendation
        or existing.risk_level != risk_level
    )
