"""P5-B4-I6 E2E tests: retry idempotency + complete workflow E2E.

Groups E and F from the I6 verification matrix.
Uses real PostgreSQL + PostgresSaver. All external capabilities (model,
retrieval) are deterministic fakes. No Qdrant or network calls.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass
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
    RequirementCandidateSchema,
    RequirementExtractionOutput,
    RequirementType,
)
from reqpilot.application.review.apply_human_review_decision import (
    ApplyHumanReviewDecisionService,
)
from reqpilot.application.review.execute_review_run_service import (
    ExecuteReviewRunService,
)
from reqpilot.application.review.extract_requirement_candidates_service import (
    ExtractRequirementCandidatesService,
)
from reqpilot.application.review.persist_requirement_candidates_service import (
    PersistRequirementCandidatesService,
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
from reqpilot.domain.enums import DocumentType, ReviewRunStatus, SourceKind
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
# Deterministic fake helpers
# ==================================================================


class _CountingModelGateway:
    """Fake ModelGateway that counts generate_structured calls."""

    def __init__(self, result: RequirementExtractionOutput | None = None) -> None:
        self._result = result
        self.call_count = 0

    def generate_structured(
        self, *, role: object, messages: object, output_schema: object, context: object
    ) -> RequirementExtractionOutput:
        self.call_count += 1
        if self._result is not None:
            return self._result
        raise RuntimeError("_CountingModelGateway: result not configured")


class _FakeOrchestratedRetrieval:
    """Deterministic fake retrieval that returns pre-built EvidenceCandidates.

    No Qdrant, no embedding, no rerank. The returned candidates reference
    the seeded document_version so scope validation passes.
    """

    def __init__(
        self,
        project_id: UUID,
        document_id: UUID,
        document_version_id: UUID,
        evidence_text: str = SAMPLE_TEXT,
    ) -> None:
        self._pid = project_id
        self._did = document_id
        self._dvid = document_version_id
        self._text = evidence_text
        self.search_calls: list[object] = []

    def search(self, query: object) -> OrchestratedRetrievalResult:
        self.search_calls.append(query)
        chunk = ScoredChunk(
            project_id=self._pid,
            document_id=self._did,
            document_version_id=self._dvid,
            chunk_id=uuid4(),
            chunk_index=0,
            text=self._text,
            source_type="txt",
            char_count=len(self._text),
            score=1.0,
        )
        candidate = EvidenceCandidate(chunk=chunk, reference="test-doc.txt · page:1")
        return OrchestratedRetrievalResult(
            original_query=getattr(query, "text", ""),
            effective_query=getattr(query, "text", ""),
            rewrite_applied=False,
            rerank_applied=False,
            degradations=(),
            evidence=(candidate,),
            reranked_chunks=(),
        )


def _model_output(citation_ids: list[str] | None = None) -> RequirementExtractionOutput:
    return RequirementExtractionOutput(
        candidates=[
            RequirementCandidateSchema(
                title="用户登录需求",
                requirement_type=RequirementType.FUNCTIONAL,
                citation_ids=citation_ids or ["E1"],
            )
        ],
        evidence_sufficient=True,
    )


# ==================================================================
# Service builders
# ==================================================================


def _build_coordinator(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
    fake_retrieval: _FakeOrchestratedRetrieval,
    model_gateway: _CountingModelGateway,
) -> ExecuteReviewRunService:
    prepare_svc = PrepareReviewEvidenceService(
        uow_factory=uow_factory,
        orchestrated_retrieval_service=fake_retrieval,  # type: ignore[arg-type]
    )
    extract_svc = ExtractRequirementCandidatesService(
        prepare_review_evidence_service=prepare_svc,
        model_gateway=model_gateway,
    )
    persist_svc = PersistRequirementCandidatesService(uow_factory=uow_factory)
    return ExecuteReviewRunService(
        uow_factory=uow_factory,
        extract_service=extract_svc,
        persist_service=persist_svc,
        stale_timeout=timedelta(minutes=5),
    )


def _build_workflow_services(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
    execute_svc: ExecuteReviewRunService,
    saver: object | None = None,
    worker_id: str = "w1",
) -> tuple[ReviewWorkflowService, ReviewWorkflowRecoveryService, object]:
    apply_svc = ApplyHumanReviewDecisionService(uow_factory)
    graph = build_review_workflow(
        execute_review_run_service=execute_svc,  # type: ignore[arg-type]
        checkpointer=saver,  # type: ignore[arg-type]
    )
    recovery = ReviewWorkflowRecoveryService(
        uow_factory=uow_factory,
        graph=graph,
        worker_id=worker_id,
    )
    wf = ReviewWorkflowService(
        uow_factory=uow_factory,
        graph=graph,
        execute_review_run_service=execute_svc,  # type: ignore[arg-type]
        apply_decision_service=apply_svc,
        recovery_service=recovery,
        worker_id=worker_id,
    )
    return wf, recovery, graph


def _delete_thread(normalized_dsn: str, thread_id: str) -> None:
    try:
        cm = PostgresSaver.from_conn_string(normalized_dsn)
        with cm as s:
            s.delete_thread(thread_id)
    except Exception:
        pass


# ==================================================================
# Seed data helpers
# ==================================================================


@dataclass(frozen=True, slots=True)
class _SeedResult:
    project_id: UUID
    review_run_id: UUID
    workflow_execution_id: UUID
    document_id: UUID
    document_version_id: UUID


def _seed_full_review_run(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
    project_name: str = "e2e-proj",
) -> _SeedResult:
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
    return _SeedResult(
        project_id=pid,
        review_run_id=rid,
        workflow_execution_id=wid,
        document_id=doc.id,
        document_version_id=dv.id,
    )


@dataclass(frozen=True, slots=True)
class _BusinessSnapshot:
    requirement_ids: frozenset[UUID]
    version_ids: frozenset[UUID]
    evidence_ids: frozenset[UUID]
    link_keys: frozenset[tuple[UUID, UUID]]  # (requirement_version_id, evidence_id)
    decision_ids: frozenset[UUID]


def _snapshot_business_data(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork], pid: UUID, rid: UUID
) -> _BusinessSnapshot:
    """Read-only snapshot — does NOT commit, to preserve savepoint chain."""
    with uow_factory() as uow:
        reqs = uow.requirements.list_by_project(pid)
        req_ids = frozenset(r.id for r in reqs)
        ver_ids: set[UUID] = set()
        link_keys: set[tuple[UUID, UUID]] = set()
        for r in reqs:
            for rv in uow.requirements.list_versions(pid, r.id):
                ver_ids.add(rv.id)
                for ev, _rel in uow.evidence.list_for_requirement_version(pid, rv.id):
                    link_keys.add((rv.id, ev.id))
        evs = uow.evidence.list_by_review_run(pid, rid)
        ev_ids = frozenset(e.id for e in evs)
        dec = uow.review_decisions.get_for_review_run(pid, rid)
        dec_ids = frozenset({dec.id}) if dec is not None else frozenset()
        # read-only: do NOT call uow.commit()
    return _BusinessSnapshot(
        requirement_ids=req_ids,
        version_ids=frozenset(ver_ids),
        evidence_ids=ev_ids,
        link_keys=frozenset(link_keys),
        decision_ids=dec_ids,
    )


# ── Workflow control snapshot (ReviewRun + WorkflowExecution) ──


@dataclass(frozen=True, slots=True)
class _WorkflowControlSnapshot:
    rr_id: UUID
    rr_status: str
    rr_processing_token: UUID | None
    rr_processing_started_at: object | None  # datetime | None, but no import
    rr_completed_at: object | None
    rr_error_code: str | None
    we_id: UUID
    we_status: str
    we_processing_token: UUID | None
    we_processing_started_at: object | None
    we_worker_id: str | None
    we_checkpoint_generation: int
    we_checkpoint_synchronized: bool
    we_checkpoint_sync_token: UUID | None
    we_checkpoint_sync_started_at: object | None
    we_checkpoint_sync_worker_id: str | None


def _snapshot_workflow_control(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
    pid: UUID,
    rid: UUID,
    wid: UUID,
) -> _WorkflowControlSnapshot:
    """Read-only control state snapshot of ReviewRun + WorkflowExecution."""
    with uow_factory() as uow:
        rr = uow.review_runs.get_by_id(pid, rid)
        we = uow.workflow_executions.get_by_id(pid, wid)
        # read-only: do NOT call uow.commit()
    if rr is None:
        raise RuntimeError(f"ReviewRun {rid} not found")
    if we is None:
        raise RuntimeError(f"WorkflowExecution {wid} not found")
    return _WorkflowControlSnapshot(
        rr_id=rr.id,
        rr_status=rr.status.value,
        rr_processing_token=rr.processing_token,
        rr_processing_started_at=rr.processing_started_at,
        rr_completed_at=rr.completed_at,
        rr_error_code=rr.error_code,
        we_id=we.id,
        we_status=we.status.value,
        we_processing_token=we.processing_token,
        we_processing_started_at=we.processing_started_at,
        we_worker_id=we.worker_id,
        we_checkpoint_generation=we.checkpoint_generation,
        we_checkpoint_synchronized=we.checkpoint_synchronized,
        we_checkpoint_sync_token=we.checkpoint_sync_token,
        we_checkpoint_sync_started_at=we.checkpoint_sync_started_at,
        we_checkpoint_sync_worker_id=we.checkpoint_sync_worker_id,
    )


# ==================================================================
# P5-B4-I6 Group E: retry does not duplicate business data
# ==================================================================


class TestRetryNoDuplicateBusinessData:
    def test_checkpoint_recovery_preserves_exact_business_snapshot(
        self,
        uow_factory: Callable[[], SqlAlchemyUnitOfWork],
        test_database_url: str,
    ) -> None:
        """After extraction+persistence, checkpoint recovery via
        REBUILD_AND_INTERRUPT does not re-run the model and the exact
        business data ID sets remain identical."""
        normalized = normalize_postgres_dsn(test_database_url)
        setup_postgres_checkpointer(normalized)

        seed = _seed_full_review_run(uow_factory)
        pid, rid, wid = seed.project_id, seed.review_run_id, seed.workflow_execution_id

        fake_retrieval = _FakeOrchestratedRetrieval(
            project_id=pid,
            document_id=seed.document_id,
            document_version_id=seed.document_version_id,
        )
        model_gw = _CountingModelGateway(result=_model_output(["E1"]))
        execute_svc = _build_coordinator(uow_factory, fake_retrieval, model_gw)

        thread_id: str | None = None
        try:
            with open_postgres_checkpointer(normalized) as saver:
                wf, rec, _ = _build_workflow_services(uow_factory, execute_svc, saver=saver)

                # Phase 1: Worker executes full pipeline → AWAITING_HUMAN
                worker = ReviewWorkflowWorker(
                    workflow_service=wf,
                    recovery_service=rec,
                    uow_factory=uow_factory,
                    worker_id="w1",
                    heartbeat_interval=30.0,
                    heartbeat_failure_threshold=3,
                )
                result = worker.run_once()
                assert result.outcome in (
                    WorkerCycleOutcome.EXECUTION_COMPLETED,
                    WorkerCycleOutcome.CHECKPOINT_SYNCED,
                )

                assert model_gw.call_count == 1
                snapshot_before = _snapshot_business_data(uow_factory, pid, rid)
                assert len(snapshot_before.requirement_ids) >= 1
                assert len(snapshot_before.evidence_ids) >= 1
                assert len(snapshot_before.version_ids) >= 1
                assert len(snapshot_before.link_keys) >= 1
                assert len(snapshot_before.decision_ids) == 0  # no decision yet

                with uow_factory() as uow:
                    we = uow.workflow_executions.get_by_id(pid, wid)
                    assert we is not None
                    gen = we.checkpoint_generation
                    assert we.checkpoint_synchronized is True
                    uow.commit()

                thread_id = build_workflow_config(pid, wid, gen)["configurable"]["thread_id"]

                # Phase 2: simulate checkpoint loss
                saver.delete_thread(thread_id)

                from sqlalchemy import text

                with uow_factory() as uow:
                    uow._session.execute(
                        text(
                            "UPDATE review_workflow_executions "
                            "SET checkpoint_synchronized = false, "
                            "checkpoint_synced_at = NULL, "
                            "checkpoint_sync_token = NULL, "
                            "checkpoint_sync_started_at = NULL, "
                            "checkpoint_sync_worker_id = NULL, "
                            "checkpoint_sync_error_code = NULL "
                            "WHERE project_id = :pid AND id = :wid"
                        ),
                        {"pid": pid, "wid": wid},
                    )
                    uow.commit()

                # Phase 3: recovery rebuilds checkpoint, extraction NOT re-run
                sync_claim = wf.claim_next_checkpoint_sync()
                assert sync_claim is not None
                synced = rec.recover_checkpoint(sync_claim)
                assert synced is True

                assert model_gw.call_count == 1  # NOT called again

            # Phase 4: business snapshot identical
            snapshot_after = _snapshot_business_data(uow_factory, pid, rid)
            assert snapshot_after == snapshot_before

            # Phase 5: saver reopen — correct interrupt
            with open_postgres_checkpointer(normalized) as saver2:
                graph2 = build_review_workflow(
                    execute_review_run_service=execute_svc, checkpointer=saver2
                )
                cfg = build_workflow_config(pid, wid, gen)
                snap = graph2.get_state(cfg)
                assert snap is not None
                assert snap.next == ("human_review",)
                values = snap.values
                assert isinstance(values, dict)
                assert values.get("review_run_status") == ReviewRunStatus.AWAITING_REVIEW.value

        finally:
            if thread_id:
                _delete_thread(normalized, thread_id)


# ==================================================================
# P5-B4-I6 Group F: complete PostgreSQL + PostgresSaver E2E
# ==================================================================


class TestE2EFullBusinessCycle:
    def test_full_cycle_with_real_pipeline(
        self,
        isolated_database_url: str,
    ) -> None:
        """Complete business E2E with real services, project isolation,
        and heartbeat thread cleanup.

        Uses isolated_database_url for real commits, avoiding both
        conftest savepoint-chain interference and shared-DB pollution."""
        from alembic.config import Config as AlembicConfig
        from sqlalchemy import create_engine
        from sqlalchemy.orm import Session, sessionmaker

        from alembic import command

        # set up isolated DB with migrations
        cfg = AlembicConfig("alembic.ini")
        cfg.set_main_option("sqlalchemy.url", isolated_database_url)
        command.upgrade(cfg, "head")

        normalized = normalize_postgres_dsn(isolated_database_url)
        setup_postgres_checkpointer(normalized)

        engine = create_engine(isolated_database_url, future=True)
        sf: sessionmaker[Session] = sessionmaker(bind=engine, class_=Session, future=True)

        def _uow() -> SqlAlchemyUnitOfWork:
            return SqlAlchemyUnitOfWork(sf)

        try:
            # ── project A: full setup ──
            seed_a = _seed_full_review_run(_uow)
            pid_a, rid_a, wid_a = (
                seed_a.project_id,
                seed_a.review_run_id,
                seed_a.workflow_execution_id,
            )

            # ── project B: isolation baseline ──
            seed_b = _seed_full_review_run(_uow, project_name="e2e-proj-b")
            snapshot_b_before = _snapshot_business_data(
                _uow, seed_b.project_id, seed_b.review_run_id
            )
            ctrl_b_before = _snapshot_workflow_control(
                _uow,
                seed_b.project_id,
                seed_b.review_run_id,
                seed_b.workflow_execution_id,
            )

            fake_retrieval_a = _FakeOrchestratedRetrieval(
                project_id=pid_a,
                document_id=seed_a.document_id,
                document_version_id=seed_a.document_version_id,
            )
            model_gw_a = _CountingModelGateway(result=_model_output(["E1"]))
            execute_svc_a = _build_coordinator(_uow, fake_retrieval_a, model_gw_a)

            # record existing heartbeat threads before worker starts
            hb_threads_before: frozenset[str] = frozenset(
                t.name for t in threading.enumerate() if t.name.startswith("hb-")
            )

            thread_id_a: str | None = None
            final_thread_id: str | None = None
            with open_postgres_checkpointer(normalized) as saver:
                wf, rec, _ = _build_workflow_services(_uow, execute_svc_a, saver=saver)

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
                assert model_gw_a.call_count == 1

                # verify AWAITING_HUMAN + business data
                with _uow() as uow:
                    we = uow.workflow_executions.get_by_id(pid_a, wid_a)
                    assert we is not None
                    assert we.status == WorkflowExecutionStatus.AWAITING_HUMAN
                    assert we.checkpoint_synchronized is True
                    gen = we.checkpoint_generation
                    uow.commit()

                thread_id_a = build_workflow_config(pid_a, wid_a, gen)["configurable"]["thread_id"]

                snapshot_before_decision = _snapshot_business_data(_uow, pid_a, rid_a)
                assert len(snapshot_before_decision.requirement_ids) >= 1
                assert len(snapshot_before_decision.evidence_ids) >= 1
                assert len(snapshot_before_decision.version_ids) >= 1
                assert len(snapshot_before_decision.link_keys) >= 1
                assert len(snapshot_before_decision.decision_ids) == 0

                # ── Phase 2: Human decision ──
                submission_id = uuid4()
                decision_result = wf.apply_human_decision(
                    project_id=pid_a,
                    review_run_id=rid_a,
                    workflow_execution_id=wid_a,
                    submission_id=submission_id,
                    decision=HumanReviewDecision.APPROVE,
                    comment="approved",
                )
                assert decision_result.decision.idempotent is False
                assert decision_result.checkpoint_synchronized is True

                # ── Phase 3: COMPLETED verification ──
                with _uow() as uow:
                    we2 = uow.workflow_executions.get_by_id(pid_a, wid_a)
                    assert we2 is not None
                    assert we2.status == WorkflowExecutionStatus.COMPLETED
                    assert we2.checkpoint_synchronized is True

                    rr = uow.review_runs.get_by_id(pid_a, rid_a)
                    assert rr is not None
                    assert rr.status == ReviewRunStatus.COMPLETED

                    dec = uow.review_decisions.get_for_review_run(pid_a, rid_a)
                    assert dec is not None
                    assert dec.decision == HumanReviewDecision.APPROVE
                    decision_id = dec.id
                    final_gen = we2.checkpoint_generation
                    uow.commit()

                final_thread_id = build_workflow_config(pid_a, wid_a, final_gen)["configurable"][
                    "thread_id"
                ]

                # business data unchanged after decision
                snapshot_after_decision = _snapshot_business_data(_uow, pid_a, rid_a)
                assert (
                    snapshot_after_decision.requirement_ids
                    == snapshot_before_decision.requirement_ids
                )
                assert snapshot_after_decision.version_ids == snapshot_before_decision.version_ids
                assert snapshot_after_decision.evidence_ids == snapshot_before_decision.evidence_ids
                assert snapshot_after_decision.link_keys == snapshot_before_decision.link_keys
                assert snapshot_after_decision.decision_ids == frozenset({decision_id})

                # ── Phase 4: Idempotent decision retry ──
                result_idem = wf.apply_human_decision(
                    project_id=pid_a,
                    review_run_id=rid_a,
                    workflow_execution_id=wid_a,
                    submission_id=submission_id,
                    decision=HumanReviewDecision.APPROVE,
                    comment="approved",
                )
                assert result_idem.decision.idempotent is True

                # only one ReviewDecision exists
                snapshot_after_idem = _snapshot_business_data(_uow, pid_a, rid_a)
                assert snapshot_after_idem.decision_ids == frozenset({decision_id})

            # ── Phase 5: Saver reopen — terminal checkpoint ──
            with open_postgres_checkpointer(normalized) as saver2:
                graph2 = build_review_workflow(
                    execute_review_run_service=execute_svc_a, checkpointer=saver2
                )
                cfg2 = build_workflow_config(pid_a, wid_a, final_gen)
                snap2 = graph2.get_state(cfg2)
                assert snap2 is not None
                assert snap2.next == ()
                values = snap2.values
                assert isinstance(values, dict)
                assert values.get("review_run_status") == ReviewRunStatus.COMPLETED.value
                assert values.get("workflow_status") == WorkflowExecutionStatus.COMPLETED.value
                assert values.get("decision_id") == decision_id

            # ── Phase 6: project B isolation ──
            snapshot_b_after = _snapshot_business_data(
                _uow, seed_b.project_id, seed_b.review_run_id
            )
            assert snapshot_b_after == snapshot_b_before, (
                "project B business data must not change during project A workflow"
            )
            ctrl_b_after = _snapshot_workflow_control(
                _uow,
                seed_b.project_id,
                seed_b.review_run_id,
                seed_b.workflow_execution_id,
            )
            assert ctrl_b_after == ctrl_b_before, (
                "project B workflow control state must not change during project A workflow"
            )

            # cross-project access denied
            with _uow() as uow:
                we_cross = uow.workflow_executions.get_by_id(seed_b.project_id, wid_a)
                assert we_cross is None
                uow.commit()

            # ── Phase 7: no lingering heartbeat threads ──
            hb_threads_after: frozenset[str] = frozenset(
                t.name for t in threading.enumerate() if t.name.startswith("hb-")
            )
            new_hb = hb_threads_after - hb_threads_before
            assert new_hb == frozenset(), f"lingering heartbeat threads: {new_hb}"

        finally:
            if thread_id_a:
                _delete_thread(normalized, thread_id_a)
            if final_thread_id:
                _delete_thread(normalized, final_thread_id)
            engine.dispose()
