"""P5-B5 幂等与 retry 收口测试——4 个直接场景。"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import text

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
from reqpilot.application.review.persist_requirement_candidates_service import (
    PersistenceResult,
)
from reqpilot.application.review.persist_review_analysis_service import (
    PersistReviewAnalysisService,
)
from reqpilot.application.review.report_catalog import ValidatedActionItem, ValidatedReport
from reqpilot.application.review.retry_review_execution_service import (
    RetryExecutionInput,
    RetryReviewExecutionService,
)
from reqpilot.domain.action_items.entity import ActionItem
from reqpilot.domain.analysis_decisions.entity import AnalysisDecision
from reqpilot.domain.enums import IssueCategory, IssueSeverity, RiskLevel
from reqpilot.domain.errors import ConflictError
from reqpilot.domain.issues.entity import Issue
from reqpilot.domain.reviews.workflow_execution import (
    ReviewWorkflowExecution,
    WorkflowExecutionStatus,
)


def _setup_fks(conn, pid, rid):
    now = datetime.now(UTC)
    conn.execute(
        text(
            "INSERT INTO projects (id, name, status, created_at, updated_at) "
            "VALUES (:id, 'test', 'active', :now, :now) ON CONFLICT (id) DO NOTHING"
        ),
        {"id": pid, "now": now},
    )
    conn.execute(
        text(
            "INSERT INTO review_runs (id, project_id, status, created_at, updated_at) "
            "VALUES (:id, :pid, 'pending', :now, :now) "
            "ON CONFLICT (project_id, id) DO NOTHING"
        ),
        {"id": rid, "pid": pid, "now": now},
    )
    conn.commit()


def _ensure_evidence_rows(conn, pid, rid, catalog: CitationCatalog):
    """为 catalog 中的 evidence_id 创建真实 evidence 行，满足 FK 约束。"""
    for b in catalog.bindings:
        conn.execute(
            text(
                "INSERT INTO evidence (id, project_id, review_run_id, document_id, "
                "document_version_id, chunk_id, chunk_index, text_snapshot, "
                "reference_snapshot, source_type, created_at) "
                "VALUES (:id, :pid, :rid, '00000000-0000-0000-0000-000000000001', "
                "'00000000-0000-0000-0000-000000000001', "
                "'00000000-0000-0000-0000-000000000001', 0, 'text', 'ref', 'pdf', :now) "
                "ON CONFLICT DO NOTHING"
            ),
            {"id": b.evidence_id, "pid": pid, "rid": rid, "now": datetime.now(UTC)},
        )
    conn.commit()


def _make_citation_catalog(pid, rid, num=3):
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


def _ensure_failed_execution(conn, pid, rid, wid):
    """直接通过 SQL 创建 FAILED execution（绕过 enqueue QUEUED 校验）。"""
    conn.execute(
        text(
            "INSERT INTO review_workflow_executions "
            "(id, project_id, review_run_id, request_id, attempt_number, status, "
            "last_error_code, last_error_message, checkpoint_generation, "
            "checkpoint_synchronized, created_at, updated_at) "
            "VALUES (:id, :pid, :rid, :req, 1, 'failed', 'test', 'test error', "
            "0, false, :now, :now)"
        ),
        {"id": wid, "pid": pid, "rid": rid, "req": uuid4(), "now": datetime.now(UTC)},
    )
    conn.commit()


def _set_review_run_failed(conn, pid, rid):
    conn.execute(
        text(
            "UPDATE review_runs SET status = 'failed', error_code = 'test', "
            "error_message = 'test', processing_token = NULL, "
            "processing_started_at = NULL WHERE project_id = :pid AND id = :rid"
        ),
        {"pid": pid, "rid": rid},
    )
    conn.commit()


class TestIssueSeverityIdempotency:
    def test_same_origin_key_different_severity_conflict(self, uow_factory):
        pid, rid = uuid4(), uuid4()
        import hashlib, json

        payload = {
            "schema": "p5b5_v1",
            "entity": "issue",
            "project_id": str(pid),
            "review_run_id": str(rid),
            "fingerprint": HandledIssueCandidate(
                handle=IssueHandle("I1"),
                category=IssueCategory.DIRECT_CONFLICT,
                severity_hint=IssueSeverity.LOW,
                title="冲突",
                description="描述",
                citation_handles=(CitationHandle("E1"),),
                requirement_handles=(),
            ).fingerprint(),
        }
        raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        ok = f"issue:{hashlib.sha256(raw.encode('utf-8')).hexdigest()[:64]}"

        with uow_factory() as uow:
            _setup_fks(uow._session, pid, rid)
            issue = Issue(
                project_id=pid,
                review_run_id=rid,
                category=IssueCategory.DIRECT_CONFLICT,
                severity=IssueSeverity.LOW,
                title="冲突",
                description="描述",
                origin_key=ok,
            )
            uow.issues.create_many([issue])
            uow.commit()

        # 相同 origin_key，不同 severity_hint → ConflictError
        c2 = HandledIssueCandidate(
            handle=IssueHandle("I1"),
            category=IssueCategory.DIRECT_CONFLICT,
            severity_hint=IssueSeverity.HIGH,
            title="冲突",
            description="描述",
            citation_handles=(CitationHandle("E1"),),
            requirement_handles=(),
        )
        with uow_factory() as uow:
            cat = _make_citation_catalog(pid, rid)
            ic = IssueCandidateCatalog(
                candidates=(c2,),
                project_id=pid,
                review_run_id=rid,
                analysis_sufficient=True,
            )
            report = ValidatedReport(
                decision_summary="s",
                decision_rationale="r",
                decision_recommendation=None,
                decision_issue_handles=(),
                decision_citation_handles=(),
                action_items=(),
            )
            pr = PersistenceResult(bindings=())
            svc = PersistReviewAnalysisService(uow_factory=lambda: uow)
            with pytest.raises(ConflictError, match="已有不同内容"):
                svc.execute(
                    project_id=pid,
                    review_run_id=rid,
                    issue_catalog=ic,
                    citation_catalog=cat,
                    persistence_result=pr,
                    report=report,
                    risk_level=RiskLevel.LOW,
                )


class TestActionItemIdempotency:
    def test_same_origin_key_different_source_conflict(self, uow_factory):
        pid, rid = uuid4(), uuid4()
        with uow_factory() as uow:
            _setup_fks(uow._session, pid, rid)

            ad = AnalysisDecision(
                project_id=pid,
                review_run_id=rid,
                origin_key="ad:ai_test:001",
                summary="s",
                rationale="r",
                risk_level=RiskLevel.LOW,
            )
            uow.analysis_decisions.create(ad)
            uow.commit()

        # 先通过 persist service 创建第一个 ActionItem（与第一个 AD 关联）
        with uow_factory() as uow:
            cat = _make_citation_catalog(pid, rid)
            ic = IssueCandidateCatalog(
                candidates=(),
                project_id=pid,
                review_run_id=rid,
                analysis_sufficient=True,
            )
            report1 = ValidatedReport(
                decision_summary="s",
                decision_rationale="r",
                decision_recommendation=None,
                decision_issue_handles=(),
                decision_citation_handles=(),
                action_items=(
                    ValidatedActionItem(
                        description="修复问题",
                        source_issue_handles=(),
                    ),
                ),
            )
            pr = PersistenceResult(bindings=())
            svc = PersistReviewAnalysisService(uow_factory=lambda: uow)
            svc.execute(
                project_id=pid,
                review_run_id=rid,
                issue_catalog=ic,
                citation_catalog=cat,
                persistence_result=pr,
                report=report1,
                risk_level=RiskLevel.LOW,
            )

        # 使用不同的 decision_summary → 创建新的 AD → 不同的 decision.id
        with uow_factory() as uow:
            cat = _make_citation_catalog(pid, rid)
            ic = IssueCandidateCatalog(
                candidates=(),
                project_id=pid,
                review_run_id=rid,
                analysis_sufficient=True,
            )
            report2 = ValidatedReport(
                decision_summary="different_summary",
                decision_rationale="r",
                decision_recommendation=None,
                decision_issue_handles=(),
                decision_citation_handles=(),
                action_items=(
                    ValidatedActionItem(
                        description="修复问题",
                        source_issue_handles=(),
                    ),
                ),
            )
            pr = PersistenceResult(bindings=())
            svc = PersistReviewAnalysisService(uow_factory=lambda: uow)
            # origin_key same (same description + same empty source_issue_handles)
            # but source_analysis_decision_id differs → ConflictError
            with pytest.raises(ConflictError, match="已有不同内容或 source"):
                svc.execute(
                    project_id=pid,
                    review_run_id=rid,
                    issue_catalog=ic,
                    citation_catalog=cat,
                    persistence_result=pr,
                    report=report2,
                    risk_level=RiskLevel.LOW,
                )


class TestRetryIdempotencyAndConcurrency:
    def test_same_request_id_idempotent(self, uow_factory):
        pid, rid, wid = uuid4(), uuid4(), uuid4()
        req_id = uuid4()
        with uow_factory() as uow:
            _setup_fks(uow._session, pid, rid)
            _ensure_failed_execution(uow._session, pid, rid, wid)
            _set_review_run_failed(uow._session, pid, rid)
            uow.commit()

        svc = RetryReviewExecutionService(uow_factory=uow_factory)
        r1 = svc.execute(
            RetryExecutionInput(
                project_id=pid,
                review_run_id=rid,
                failed_execution_id=wid,
                request_id=req_id,
            )
        )
        assert not r1.idempotent

        r2 = svc.execute(
            RetryExecutionInput(
                project_id=pid,
                review_run_id=rid,
                failed_execution_id=wid,
                request_id=req_id,
            )
        )
        assert r2.idempotent
        assert r2.workflow_execution_id == r1.workflow_execution_id

    def test_concurrent_retry_one_wins(self, uow_factory):
        pid, rid, wid = uuid4(), uuid4(), uuid4()
        with uow_factory() as uow:
            _setup_fks(uow._session, pid, rid)
            _ensure_failed_execution(uow._session, pid, rid, wid)
            _set_review_run_failed(uow._session, pid, rid)
            uow.commit()

        req_a, req_b = uuid4(), uuid4()
        svc_a = RetryReviewExecutionService(uow_factory=uow_factory)
        svc_b = RetryReviewExecutionService(uow_factory=uow_factory)

        result_a = svc_a.execute(
            RetryExecutionInput(
                project_id=pid,
                review_run_id=rid,
                failed_execution_id=wid,
                request_id=req_a,
            )
        )
        assert not result_a.idempotent
        assert result_a.attempt_number > 0

        with pytest.raises(ConflictError):
            svc_b.execute(
                RetryExecutionInput(
                    project_id=pid,
                    review_run_id=rid,
                    failed_execution_id=wid,
                    request_id=req_b,
                )
            )

        with uow_factory() as uow:
            existing = uow.workflow_executions.get_by_request_id(pid, req_a)
            assert existing is not None
            assert existing.status is WorkflowExecutionStatus.QUEUED
            old_still = uow.workflow_executions.get_by_id(pid, wid)
            assert old_still is not None
            assert old_still.status is WorkflowExecutionStatus.FAILED
            uow.commit()
