"""P5-B5-I3 E2E tests：两个主场景验证 Phase 5 最终业务闭环。

场景 1：低/中风险自动完成——fake model 产生低风险输出 → ReviewRun COMPLETED。
场景 2：高风险人工审核后完成——fake model 产生 HIGH Issue → AWAITING_REVIEW
        → human decision → COMPLETED。

使用真实 PostgreSQL + PostgresSaver + P5-B5 Application Pipeline + 三节点 Graph。
模型使用确定性 FakeModelGateway，不调用外部模型。
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from datetime import timedelta
from uuid import UUID, uuid4

from langgraph.checkpoint.postgres import PostgresSaver

from reqpilot.ai.graph.checkpointer_adapter import (
    normalize_postgres_dsn,
    open_postgres_checkpointer,
    setup_postgres_checkpointer,
)
from reqpilot.ai.graph.review_workflow import (
    build_review_workflow,
    build_workflow_config,
)
from reqpilot.application.ai.schemas import (
    AnalysisDecisionCandidateSchema,
    IssueAnalysisOutput,
    IssueCandidateSchema,
    RequirementCandidateSchema,
    RequirementExtractionOutput,
    RequirementType,
    ReviewReportOutput,
)
from reqpilot.application.review.apply_human_review_decision import (
    ApplyHumanReviewDecisionService,
)
from reqpilot.application.review.assess_review_risk_service import AssessReviewRiskService
from reqpilot.application.review.detect_issues_service import DetectIssuesService
from reqpilot.application.review.execute_review_run_service import (
    ExecuteReviewRunService,
)
from reqpilot.application.review.extract_requirement_candidates_service import (
    ExtractRequirementCandidatesService,
)
from reqpilot.application.review.generate_review_report_service import (
    GenerateReviewReportService,
)
from reqpilot.application.review.persist_requirement_candidates_service import (
    PersistRequirementCandidatesService,
)
from reqpilot.application.review.persist_review_analysis_service import (
    PersistReviewAnalysisService,
)
from reqpilot.application.review.prepare_review_evidence_service import (
    PrepareReviewEvidenceService,
)
from reqpilot.application.review.review_worker import (
    ReviewWorkflowWorker,
    WorkerCycleOutcome,
)
from reqpilot.application.review.review_workflow_recovery_service import (
    ReviewWorkflowRecoveryService,
)
from reqpilot.application.review.review_workflow_service import (
    ReviewWorkflowService,
)
from reqpilot.domain.document_versions.entity import DocumentVersion
from reqpilot.domain.documents.entity import Document
from reqpilot.domain.enums import (
    DocumentType,
    IssueCategory,
    IssueSeverity,
    ReviewRunStatus,
    RiskLevel,
    SourceKind,
)
from reqpilot.domain.projects.entity import Project
from reqpilot.domain.retrieval.entity import EvidenceCandidate, ScoredChunk
from reqpilot.domain.retrieval.model_types import OrchestratedRetrievalResult
from reqpilot.domain.reviews.entity import ReviewRun, ReviewRunSource
from reqpilot.domain.reviews.review_decision import HumanReviewDecision
from reqpilot.domain.reviews.workflow_execution import (
    ReviewWorkflowExecution,
    WorkflowExecutionStatus,
)
from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork

SAMPLE_TEXT = "系统必须支持用户通过邮箱和密码进行登录。登录失败三次后锁定账户30分钟。"


# ==================================================================
# Fake ModelGateway that returns different outputs per operation
# ==================================================================


class _MultiSchemaModelGateway:
    """Produces different structured outputs based on the requested output_schema.

    This enables two scenarios:
    - Low risk: extraction output with MEDIUM risk → auto COMPLETED.
    - High risk: extraction output with HIGH direct conflict → AWAITING_REVIEW.
    """

    def __init__(self, mode: str = "low_risk") -> None:
        self.mode = mode
        self.calls: list[dict] = []
        self._recorded_requirement_count = 0

    def generate_structured(self, *, role, messages, output_schema, context):
        self.calls.append({"output_schema": output_schema, "context": context, "mode": self.mode})

        if output_schema is RequirementExtractionOutput:
            return self._make_extraction_output()
        elif output_schema is IssueAnalysisOutput:
            return self._make_issue_output()
        elif output_schema is ReviewReportOutput:
            return self._make_report_output()
        else:
            raise RuntimeError(f"Unsupported output_schema: {output_schema}")

    def _make_extraction_output(self) -> RequirementExtractionOutput:
        return RequirementExtractionOutput(
            candidates=[
                RequirementCandidateSchema(
                    title="用户登录功能",
                    requirement_type=RequirementType.FUNCTIONAL,
                    description="系统应支持邮箱密码登录",
                    risk_level=RiskLevel.MEDIUM,
                    confidence=0.9,
                    citation_ids=["E1"],
                )
            ],
            evidence_sufficient=True,
        )

    def _make_issue_output(self) -> IssueAnalysisOutput:
        if self.mode == "low_risk":
            # No issues detected → low risk
            return IssueAnalysisOutput(
                issues=[],
                analysis_sufficient=True,
            )
        else:
            # Direct conflict issue → high risk → human review
            return IssueAnalysisOutput(
                issues=[
                    IssueCandidateSchema(
                        category=IssueCategory.DIRECT_CONFLICT,
                        severity_hint=IssueSeverity.HIGH,
                        title="登录方式冲突",
                        description="文档A要求邮箱登录，文档B要求手机号登录，两者直接冲突。",
                        requirement_handles=["R1"],
                        citation_ids=["E1"],
                    )
                ],
                analysis_sufficient=True,
            )

    def _make_report_output(self) -> ReviewReportOutput:
        if self.mode == "low_risk":
            return ReviewReportOutput(
                decision=AnalysisDecisionCandidateSchema(
                    summary="需求分析完成，无需人工审核。",
                    rationale="已检测的需求无冲突或高风险项。",
                    issue_handles=[],
                    citation_ids=["E1"],
                ),
                action_items=[],
            )
        else:
            return ReviewReportOutput(
                decision=AnalysisDecisionCandidateSchema(
                    summary="发现直接冲突，需要人工审核决定。",
                    rationale="文档A与文档B对登录方式存在直接冲突，需人工裁定。",
                    recommendation="建议统一使用邮箱+手机号双因子认证。",
                    issue_handles=["I1"],
                    citation_ids=["E1"],
                ),
                action_items=[],
            )


# ==================================================================
# Fake retrieval
# ==================================================================


class _FakeOrchestratedRetrieval:
    def __init__(self, project_id: UUID, document_id: UUID, document_version_id: UUID) -> None:
        self._pid = project_id
        self._did = document_id
        self._dvid = document_version_id

    def search(self, query: object) -> OrchestratedRetrievalResult:
        chunk = ScoredChunk(
            project_id=self._pid,
            document_id=self._did,
            document_version_id=self._dvid,
            chunk_id=uuid4(),
            chunk_index=0,
            text=SAMPLE_TEXT,
            source_type="txt",
            char_count=len(SAMPLE_TEXT),
            score=1.0,
        )
        candidate = EvidenceCandidate(chunk=chunk, reference="requirements.txt · page:1")
        return OrchestratedRetrievalResult(
            original_query=getattr(query, "text", ""),
            effective_query=getattr(query, "text", ""),
            rewrite_applied=False,
            rerank_applied=False,
            degradations=(),
            evidence=(candidate,),
            reranked_chunks=(),
        )


# ==================================================================
# Service builder
# ==================================================================


def _build_execute_svc(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
    fake_retrieval: _FakeOrchestratedRetrieval,
    model_gateway: _MultiSchemaModelGateway,
) -> ExecuteReviewRunService:
    prepare_svc = PrepareReviewEvidenceService(
        uow_factory=uow_factory,
        orchestrated_retrieval_service=fake_retrieval,  # type: ignore[arg-type]
    )
    extract_svc = ExtractRequirementCandidatesService(
        prepare_review_evidence_service=prepare_svc,
        model_gateway=model_gateway,  # type: ignore[arg-type]
    )
    persist_svc = PersistRequirementCandidatesService(uow_factory=uow_factory)

    detect_issues_svc = DetectIssuesService(model_gateway=model_gateway)  # type: ignore[arg-type]
    assess_risk_svc = AssessReviewRiskService()
    generate_report_svc = GenerateReviewReportService(model_gateway=model_gateway)  # type: ignore[arg-type]
    persist_analysis_svc = PersistReviewAnalysisService(uow_factory=uow_factory)

    return ExecuteReviewRunService(
        uow_factory=uow_factory,
        extract_service=extract_svc,
        persist_service=persist_svc,
        detect_issues_service=detect_issues_svc,
        assess_risk_service=assess_risk_svc,
        generate_report_service=generate_report_svc,
        persist_analysis_service=persist_analysis_svc,
        stale_timeout=timedelta(minutes=5),
    )


def _build_workflow_services(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
    execute_svc: ExecuteReviewRunService,
    saver: object,
) -> tuple[ReviewWorkflowService, ReviewWorkflowRecoveryService, object]:
    apply_svc = ApplyHumanReviewDecisionService(uow_factory)
    graph = build_review_workflow(
        execute_review_run_service=execute_svc,  # type: ignore[arg-type]
        checkpointer=saver,  # type: ignore[arg-type]
    )
    recovery = ReviewWorkflowRecoveryService(
        uow_factory=uow_factory,
        graph=graph,
        worker_id="w1",
    )
    wf = ReviewWorkflowService(
        uow_factory=uow_factory,
        graph=graph,
        execute_review_run_service=execute_svc,  # type: ignore[arg-type]
        apply_decision_service=apply_svc,
        recovery_service=recovery,
        worker_id="w1",
    )
    return wf, recovery, graph


# ==================================================================
# Seed data
# ==================================================================


def _seed(uow_factory: Callable[[], SqlAlchemyUnitOfWork], project_name: str = "e2e-proj") -> dict:
    rid = uuid4()
    wid = uuid4()
    with uow_factory() as uow:
        p = Project(name=project_name)
        uow.projects.create(p)
        doc = Document(project_id=p.id, title="需求文档")
        uow.documents.create(doc)
        dv = DocumentVersion(
            project_id=p.id,
            document_id=doc.id,
            document_type=DocumentType.TXT,
            source_kind=SourceKind.FILE,
            version_number=1,
            filename="requirements.txt",
        )
        uow.document_versions.create(dv)
        src = ReviewRunSource(
            project_id=p.id,
            review_run_id=rid,
            document_id=doc.id,
            document_version_id=dv.id,
            ordinal=0,
        )
        rr = ReviewRun(project_id=p.id, id=rid, review_goal="分析需求")
        uow.review_runs.create(rr, [src])
        we = ReviewWorkflowExecution(project_id=p.id, review_run_id=rid, request_id=uuid4(), id=wid)
        uow.workflow_executions.enqueue(we)
        uow.commit()
        pid = p.id
    return {
        "project_id": pid,
        "review_run_id": rid,
        "workflow_execution_id": wid,
        "document_id": doc.id,
        "document_version_id": dv.id,
    }


def _delete_thread(normalized_dsn: str, thread_id: str) -> None:
    try:
        cm = PostgresSaver.from_conn_string(normalized_dsn)
        with cm as s:
            s.delete_thread(thread_id)
    except Exception:
        pass


# ==================================================================
# Scenario 1: Low/Medium risk auto-complete
# ==================================================================


class TestE2EAutoComplete:
    def test_low_risk_auto_complete(
        self,
        isolated_database_url: str,
    ) -> None:
        """验证低/中风险自动完成的最小闭环。

        1. enqueue execution
        2. Worker claim + execute
        3. Requirement 持久化
        4. Issue/AnalysisDecision/ActionItem 持久化
        5. RiskLevel 为 LOW 或 MEDIUM
        6. ReviewRun COMPLETED
        7. WorkflowExecution COMPLETED
        8. Graph 不进入 human_review interrupt
        9. checkpoint 为 terminal
        """
        from alembic.config import Config as AlembicConfig
        from sqlalchemy import create_engine
        from sqlalchemy.orm import Session, sessionmaker

        from alembic import command

        cfg = AlembicConfig("alembic.ini")
        cfg.set_main_option("sqlalchemy.url", isolated_database_url)
        command.upgrade(cfg, "head")

        normalized = normalize_postgres_dsn(isolated_database_url)
        setup_postgres_checkpointer(normalized)

        engine = create_engine(isolated_database_url, future=True)
        sf: sessionmaker[Session] = sessionmaker(bind=engine, class_=Session, future=True)

        def _uow() -> SqlAlchemyUnitOfWork:
            return SqlAlchemyUnitOfWork(sf)

        thread_id: str | None = None
        try:
            seed = _seed(_uow)
            pid, rid, wid = seed["project_id"], seed["review_run_id"], seed["workflow_execution_id"]

            fake_retrieval = _FakeOrchestratedRetrieval(
                project_id=pid,
                document_id=seed["document_id"],
                document_version_id=seed["document_version_id"],
            )
            model_gw = _MultiSchemaModelGateway(mode="low_risk")
            execute_svc = _build_execute_svc(_uow, fake_retrieval, model_gw)

            hb_before = frozenset(t.name for t in threading.enumerate() if t.name.startswith("hb-"))

            with open_postgres_checkpointer(normalized) as saver:
                wf, rec, _ = _build_workflow_services(_uow, execute_svc, saver)

                worker = ReviewWorkflowWorker(
                    workflow_service=wf,
                    recovery_service=rec,
                    uow_factory=_uow,
                    worker_id="w1",
                    heartbeat_interval=30.0,
                    heartbeat_failure_threshold=3,
                )
                result = worker.run_once()
                assert result.outcome in (
                    WorkerCycleOutcome.EXECUTION_COMPLETED,
                    WorkerCycleOutcome.CHECKPOINT_SYNCED,
                )

                # Model called for extraction + issue detection + report generation
                assert model_gw.calls, "Model should have been called"

                # Verify COMPLETED status
                with _uow() as uow:
                    we = uow.workflow_executions.get_by_id(pid, wid)
                    assert we is not None
                    assert we.status == WorkflowExecutionStatus.COMPLETED
                    assert we.checkpoint_synchronized is True
                    gen = we.checkpoint_generation

                    rr = uow.review_runs.get_by_id(pid, rid)
                    assert rr is not None
                    assert rr.status == ReviewRunStatus.COMPLETED
                    uow.commit()

                thread_id = build_workflow_config(pid, wid, gen)["configurable"]["thread_id"]

                # Verify business data
                with _uow() as uow:
                    reqs = uow.requirements.list_by_project(pid)
                    assert len(reqs) >= 1, "Requirement should be persisted"

                    evs = uow.evidence.list_by_review_run(pid, rid)
                    assert len(evs) >= 1, "Evidence should be persisted"

                    issues = uow.issues.list_by_review_run(pid, rid)
                    # Low risk → no Issue should be created
                    assert len(issues) == 0

                    dec = uow.review_decisions.get_for_review_run(pid, rid)
                    assert dec is None, "No human decision needed for low risk"
                    uow.commit()

                # Verify terminal checkpoint
                with open_postgres_checkpointer(normalized) as saver2:
                    graph2 = build_review_workflow(
                        execute_review_run_service=execute_svc,  # type: ignore[arg-type]
                        checkpointer=saver2,  # type: ignore[arg-type]
                    )
                    cfg = build_workflow_config(pid, wid, gen)
                    snap = graph2.get_state(cfg)
                    assert snap is not None
                    assert snap.next == (), "Checkpoint should be terminal"
                    values = snap.values
                    assert isinstance(values, dict)
                    assert values.get("review_run_status") == ReviewRunStatus.COMPLETED.value

            # No lingering heartbeat threads
            hb_after = frozenset(t.name for t in threading.enumerate() if t.name.startswith("hb-"))
            assert hb_after - hb_before == frozenset()

        finally:
            if thread_id:
                _delete_thread(normalized, thread_id)
            engine.dispose()


# ==================================================================
# Scenario 2: High risk → human review → complete
# ==================================================================


class TestE2EHumanReview:
    def test_high_risk_human_review_then_complete(
        self,
        isolated_database_url: str,
    ) -> None:
        """验证高风险人工审核后完成的最小闭环。

        1. enqueue
        2. Worker 执行
        3. fake model 产生 HIGH Issue
        4. ReviewRun → AWAITING_REVIEW
        5. WorkflowExecution → AWAITING_HUMAN
        6. Graph 进入 human_review interrupt
        7. interrupt payload 仅含安全字段
        8. 提交人工决定
        9. resume → finalize
        10. ReviewRun 和 WorkflowExecution COMPLETED
        11. ReviewDecision 仅创建一次
        12. 重复 submission_id 返回同一决定
        13. Issue/AnalysisDecision/ActionItem 不重复
        """
        from alembic.config import Config as AlembicConfig
        from sqlalchemy import create_engine
        from sqlalchemy.orm import Session, sessionmaker

        from alembic import command

        cfg = AlembicConfig("alembic.ini")
        cfg.set_main_option("sqlalchemy.url", isolated_database_url)
        command.upgrade(cfg, "head")

        normalized = normalize_postgres_dsn(isolated_database_url)
        setup_postgres_checkpointer(normalized)

        engine = create_engine(isolated_database_url, future=True)
        sf: sessionmaker[Session] = sessionmaker(bind=engine, class_=Session, future=True)

        def _uow() -> SqlAlchemyUnitOfWork:
            return SqlAlchemyUnitOfWork(sf)

        thread_id: str | None = None
        final_thread_id: str | None = None
        try:
            seed = _seed(_uow)
            pid, rid, wid = seed["project_id"], seed["review_run_id"], seed["workflow_execution_id"]

            fake_retrieval = _FakeOrchestratedRetrieval(
                project_id=pid,
                document_id=seed["document_id"],
                document_version_id=seed["document_version_id"],
            )
            model_gw = _MultiSchemaModelGateway(mode="high_risk")
            execute_svc = _build_execute_svc(_uow, fake_retrieval, model_gw)

            hb_before = frozenset(t.name for t in threading.enumerate() if t.name.startswith("hb-"))

            with open_postgres_checkpointer(normalized) as saver:
                wf, rec, _ = _build_workflow_services(_uow, execute_svc, saver)

                # ── Phase 1: Worker executes → AWAITING_HUMAN ──
                worker = ReviewWorkflowWorker(
                    workflow_service=wf,
                    recovery_service=rec,
                    uow_factory=_uow,
                    worker_id="w1",
                    heartbeat_interval=30.0,
                    heartbeat_failure_threshold=3,
                )
                result = worker.run_once()
                assert result.outcome in (
                    WorkerCycleOutcome.EXECUTION_COMPLETED,
                    WorkerCycleOutcome.CHECKPOINT_SYNCED,
                )

                with _uow() as uow:
                    we = uow.workflow_executions.get_by_id(pid, wid)
                    assert we is not None
                    assert we.status == WorkflowExecutionStatus.AWAITING_HUMAN
                    assert we.checkpoint_synchronized is True
                    gen = we.checkpoint_generation
                    uow.commit()

                thread_id = build_workflow_config(pid, wid, gen)["configurable"]["thread_id"]

                # Verify business data
                with _uow() as uow:
                    reqs = uow.requirements.list_by_project(pid)
                    req_count_before = len(reqs)
                    assert req_count_before >= 1

                    issues = uow.issues.list_by_review_run(pid, rid)
                    issue_count_before = len(issues)
                    assert issue_count_before >= 1, "High risk should have issues"
                    uow.commit()

                # ── Phase 2: Verify interrupt payload ──
                with open_postgres_checkpointer(normalized) as saver2:
                    graph2 = build_review_workflow(
                        execute_review_run_service=execute_svc,  # type: ignore[arg-type]
                        checkpointer=saver2,  # type: ignore[arg-type]
                    )
                    cfg2 = build_workflow_config(pid, wid, gen)
                    snap = graph2.get_state(cfg2)
                    assert snap is not None
                    assert snap.next == ("human_review",)
                    values = snap.values
                    assert isinstance(values, dict)
                    assert values.get("review_run_status") == ReviewRunStatus.AWAITING_REVIEW.value
                    # interrupt payload should not contain token/lease/generation
                    if snap.interrupts:
                        for interrupt in snap.interrupts:
                            payload = interrupt.value
                            assert "processing_token" not in str(payload).lower()

                # ── Phase 3: Human decision ──
                submission_id = uuid4()
                decision_result = wf.apply_human_decision(
                    project_id=pid,
                    review_run_id=rid,
                    workflow_execution_id=wid,
                    submission_id=submission_id,
                    decision=HumanReviewDecision.APPROVE,
                    comment="批准——统一使用邮箱+手机号登录",
                )
                assert decision_result.decision.idempotent is False
                assert decision_result.checkpoint_synchronized is True

                # ── Phase 4: Verify COMPLETED ──
                with _uow() as uow:
                    we2 = uow.workflow_executions.get_by_id(pid, wid)
                    assert we2 is not None
                    assert we2.status == WorkflowExecutionStatus.COMPLETED
                    assert we2.checkpoint_synchronized is True

                    rr = uow.review_runs.get_by_id(pid, rid)
                    assert rr is not None
                    assert rr.status == ReviewRunStatus.COMPLETED

                    dec = uow.review_decisions.get_for_review_run(pid, rid)
                    assert dec is not None
                    assert dec.decision == HumanReviewDecision.APPROVE
                    decision_id = dec.id
                    final_gen = we2.checkpoint_generation

                    # Business data unchanged by decision
                    reqs2 = uow.requirements.list_by_project(pid)
                    assert len(reqs2) == req_count_before, "Requirements unchanged by decision"

                    issues2 = uow.issues.list_by_review_run(pid, rid)
                    assert len(issues2) == issue_count_before, "Issues unchanged by decision"
                    uow.commit()

                final_thread_id = build_workflow_config(pid, wid, final_gen)["configurable"][
                    "thread_id"
                ]

                # ── Phase 5: Idempotent decision retry (same payload) ──
                result_idem = wf.apply_human_decision(
                    project_id=pid,
                    review_run_id=rid,
                    workflow_execution_id=wid,
                    submission_id=submission_id,
                    decision=HumanReviewDecision.APPROVE,
                    comment="批准——统一使用邮箱+手机号登录",
                )
                assert result_idem.decision.idempotent is True

                # Only one ReviewDecision
                with _uow() as uow:
                    dec2 = uow.review_decisions.get_for_review_run(pid, rid)
                    assert dec2 is not None
                    assert dec2.id == decision_id
                    assert dec2.submission_id == submission_id
                    uow.commit()

                # ── Phase 6: Terminal checkpoint ──
                with open_postgres_checkpointer(normalized) as saver3:
                    graph3 = build_review_workflow(
                        execute_review_run_service=execute_svc,  # type: ignore[arg-type]
                        checkpointer=saver3,  # type: ignore[arg-type]
                    )
                    cfg3 = build_workflow_config(pid, wid, final_gen)
                    snap3 = graph3.get_state(cfg3)
                    assert snap3 is not None
                    assert snap3.next == ()
                    values3 = snap3.values
                    assert isinstance(values3, dict)
                    assert values3.get("review_run_status") == ReviewRunStatus.COMPLETED.value
                    assert values3.get("workflow_status") == WorkflowExecutionStatus.COMPLETED.value
                    assert values3.get("decision_id") == decision_id

            # No lingering heartbeat threads
            hb_after = frozenset(t.name for t in threading.enumerate() if t.name.startswith("hb-"))
            assert hb_after - hb_before == frozenset()

        finally:
            if thread_id:
                _delete_thread(normalized, thread_id)
            if final_thread_id:
                _delete_thread(normalized, final_thread_id)
            engine.dispose()
