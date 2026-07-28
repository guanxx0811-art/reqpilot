"""P5-B5 Pipeline 直接测试——AssessRisk + ReportCatalog（fake model）。"""

from __future__ import annotations

from uuid import uuid4

import pytest

from reqpilot.application.ai.citation_mapping import (
    CitationBinding,
    CitationCatalog,
    CitationHandle,
    PromptCitation,
)
from reqpilot.application.ai.issue_catalog import (
    HandledIssueCandidate,
    IssueCandidateCatalog,
    IssueHandle,
)
from reqpilot.application.ai.schemas import (
    ActionItemCandidateSchema,
    AnalysisDecisionCandidateSchema,
    ReviewReportOutput,
)
from reqpilot.application.review.assess_review_risk_service import AssessReviewRiskService
from reqpilot.application.review.report_catalog import validate_report_output
from reqpilot.domain.enums import IssueCategory, IssueSeverity, RiskLevel

# ── helpers ──


def _make_catalog(project_id=None, review_run_id=None, num=3):
    pid = project_id or uuid4()
    rid = review_run_id or uuid4()
    bindings = []
    prompts = []
    for i in range(num):
        h = CitationHandle(f"E{i + 1}")
        eid = uuid4()
        bindings.append(
            CitationBinding(handle=h, evidence_id=eid, project_id=pid, review_run_id=rid)
        )
        prompts.append(
            PromptCitation(handle=h, text_snapshot=f"text{i}", reference_snapshot=f"ref{i}")
        )
    return CitationCatalog(
        bindings=tuple(bindings), prompt_items=tuple(prompts), project_id=pid, review_run_id=rid
    )


def _make_issue_candidate(
    handle, category, severity, title="Issue", description="desc", citation="E1"
):
    return HandledIssueCandidate(
        handle=IssueHandle(handle),
        category=category,
        severity_hint=severity,
        title=title,
        description=description,
        citation_handles=(CitationHandle(citation),),
        requirement_handles=(),
    )


# ── AssessRisk ──


class TestAssessReviewRisk:
    def test_no_issues_low(self):
        svc = AssessReviewRiskService()
        cat = IssueCandidateCatalog(
            candidates=(),
            project_id=uuid4(),
            review_run_id=uuid4(),
            analysis_sufficient=True,
        )
        assert svc.execute(cat) == RiskLevel.LOW

    def test_critical_issue_critical(self):
        svc = AssessReviewRiskService()
        cat = IssueCandidateCatalog(
            candidates=(
                _make_issue_candidate("I1", IssueCategory.DIRECT_CONFLICT, IssueSeverity.CRITICAL),
            ),
            project_id=uuid4(),
            review_run_id=uuid4(),
            analysis_sufficient=True,
        )
        assert svc.execute(cat) == RiskLevel.CRITICAL

    def test_high_issue_high(self):
        svc = AssessReviewRiskService()
        cat = IssueCandidateCatalog(
            candidates=(_make_issue_candidate("I1", IssueCategory.AMBIGUITY, IssueSeverity.HIGH),),
            project_id=uuid4(),
            review_run_id=uuid4(),
            analysis_sufficient=True,
        )
        assert svc.execute(cat) == RiskLevel.HIGH

    def test_prompt_injection_force_high(self):
        svc = AssessReviewRiskService()
        cat = IssueCandidateCatalog(
            candidates=(
                _make_issue_candidate("I1", IssueCategory.PROMPT_INJECTION_RISK, IssueSeverity.LOW),
            ),
            project_id=uuid4(),
            review_run_id=uuid4(),
            analysis_sufficient=True,
        )
        assert svc.execute(cat) == RiskLevel.HIGH

    def test_insufficient_evidence_force_high(self):
        svc = AssessReviewRiskService()
        cat = IssueCandidateCatalog(
            candidates=(),
            project_id=uuid4(),
            review_run_id=uuid4(),
            analysis_sufficient=False,
            reason="no data",
        )
        assert svc.execute(cat) == RiskLevel.HIGH

    def test_medium_issue_medium(self):
        svc = AssessReviewRiskService()
        cat = IssueCandidateCatalog(
            candidates=(
                _make_issue_candidate("I1", IssueCategory.AMBIGUITY, IssueSeverity.MEDIUM),
            ),
            project_id=uuid4(),
            review_run_id=uuid4(),
            analysis_sufficient=True,
        )
        assert svc.execute(cat) == RiskLevel.MEDIUM


# ── ReportCatalog ──


class TestReportCatalog:
    def test_valid_report(self):
        cat = _make_catalog(num=3)
        ic = IssueCandidateCatalog(
            candidates=(
                _make_issue_candidate("I1", IssueCategory.DIRECT_CONFLICT, IssueSeverity.HIGH),
            ),
            project_id=cat.project_id,
            review_run_id=cat.review_run_id,
            analysis_sufficient=True,
        )
        output = ReviewReportOutput(
            decision=AnalysisDecisionCandidateSchema(
                summary="结论",
                rationale="理由",
                issue_handles=["I1"],
                citation_ids=["E1"],
            ),
        )
        validated = validate_report_output(output, issue_catalog=ic, citation_catalog=cat)
        assert len(validated.decision_issue_handles) == 1

    def test_unknown_issue_handle_raises(self):
        cat = _make_catalog(num=2)
        ic = IssueCandidateCatalog(
            candidates=(),
            project_id=cat.project_id,
            review_run_id=cat.review_run_id,
            analysis_sufficient=True,
        )
        output = ReviewReportOutput(
            decision=AnalysisDecisionCandidateSchema(
                summary="结论",
                rationale="理由",
                issue_handles=["I99"],
            ),
        )
        with pytest.raises(Exception, match="未知 issue handle"):
            validate_report_output(output, issue_catalog=ic, citation_catalog=cat)

    def test_unknown_citation_handle_raises(self):
        cat = _make_catalog(num=2)  # only E1, E2
        ic = IssueCandidateCatalog(
            candidates=(_make_issue_candidate("I1", IssueCategory.AMBIGUITY, IssueSeverity.LOW),),
            project_id=cat.project_id,
            review_run_id=cat.review_run_id,
            analysis_sufficient=True,
        )
        output = ReviewReportOutput(
            decision=AnalysisDecisionCandidateSchema(
                summary="结论",
                rationale="理由",
                issue_handles=["I1"],
                citation_ids=["E99"],
            ),
        )
        with pytest.raises(Exception, match="未知 citation handle"):
            validate_report_output(output, issue_catalog=ic, citation_catalog=cat)

    def test_duplicate_action_item_raises(self):
        """Pydantic schema 层拒绝重复 ActionItem。"""
        from pydantic import ValidationError as PydanticValidationError

        with pytest.raises(PydanticValidationError, match="重复 ActionItem"):
            ReviewReportOutput(
                decision=AnalysisDecisionCandidateSchema(
                    summary="s", rationale="r", issue_handles=["I1"]
                ),
                action_items=[
                    ActionItemCandidateSchema(description="相同描述", source_issue_handles=["I1"]),
                    ActionItemCandidateSchema(description="相同描述", source_issue_handles=["I1"]),
                ],
            )

    def test_insufficient_catalog_raises(self):
        cat = _make_catalog(num=1)
        ic = IssueCandidateCatalog(
            candidates=(),
            project_id=cat.project_id,
            review_run_id=cat.review_run_id,
            analysis_sufficient=False,
            reason="no data",
        )
        output = ReviewReportOutput(
            decision=AnalysisDecisionCandidateSchema(
                summary="s", rationale="r", citation_ids=["E1"]
            ),
        )
        with pytest.raises(Exception, match="insufficient"):
            validate_report_output(output, issue_catalog=ic, citation_catalog=cat)
