"""P5-B4-I6 E2E tests: retry idempotency + complete workflow E2E.

Groups E and F from the I6 verification matrix.
Uses real PostgreSQL + PostgresSaver + real Qdrant (deterministic fake embedding).
No external model/embedding/rerank calls.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from langgraph.checkpoint.postgres import PostgresSaver
from qdrant_client import QdrantClient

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
from reqpilot.application.retrieval.evidence_selector import EvidenceSelector
from reqpilot.application.retrieval.orchestrated_retrieval_service import (
    OrchestratedRetrievalService,
)
from reqpilot.application.retrieval.query_rewriter import QueryRewriter
from reqpilot.application.retrieval.rerank_service import RerankService
from reqpilot.application.retrieval.retrieval_service import RetrievalService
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
    ClaimNextOutcome,
    ReviewWorkflowService,
)
from reqpilot.domain.document_versions.entity import DocumentVersion
from reqpilot.domain.documents.entity import Document
from reqpilot.domain.enums import DocumentType, ReviewRunStatus, SourceKind
from reqpilot.domain.projects.entity import Project
from reqpilot.domain.reviews.entity import ReviewRun, ReviewRunSource
from reqpilot.domain.reviews.review_decision import HumanReviewDecision
from reqpilot.domain.reviews.workflow_execution import (
    ReviewWorkflowExecution,
    WorkflowExecutionStatus,
)
from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from reqpilot.infrastructure.retrieval.lexical_sparse_encoder import LexicalSparseEncoder
from reqpilot.infrastructure.vector.qdrant_chunk_index import QdrantChunkIndex

QDRANT_URL = "http://localhost:6333"
VECTOR_SIZE = 4
RRF_K = 60
SAMPLE_TEXT = "系统必须支持用户通过邮箱和密码进行登录。登录失败三次后锁定账户30分钟。"


# ==================================================================
# Deterministic fake helpers
# ==================================================================


class _DetEmbed:
    def __init__(self, dim: int = VECTOR_SIZE) -> None:
        self._dim = dim

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        out: list[list[float]] = []
        for t in texts:
            h = int.from_bytes(hashlib.sha256(t.encode()).digest()[:8], "little")
            v: list[float] = []
            for i in range(self._dim):
                v.append(float((h >> (i * 8)) & 0xFF) / 255.0)
            out.append(v)
        return out


class _CountingModelGateway:
    """Fake ModelGateway that counts generate_structured calls and returns
    a pre-configured extraction output."""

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


class _NoopRewriter:
    def rewrite_query(self, text: str) -> str:
        return text


class _PassthroughReranker:
    def rerank(self, query: str, documents: list[str]) -> list[object]:
        from reqpilot.domain.retrieval.model_types import RerankScore

        return [RerankScore(index=i, relevance_score=1.0) for i in range(len(documents))]


class _ChunkAdapter:
    def __init__(self, data: dict[str, object]) -> None:
        self.id = data["chunk_id"]
        self.project_id = data["project_id"]
        self.document_id = data["document_id"]
        self.document_version_id = data["document_version_id"]
        self.chunk_index = data["chunk_index"]
        self.text = data["text"]
        self.source_type = data["source_type"]
        self.char_count = data["char_count"]
        self.page_number = data["page_number"]
        self.slide_number = data["slide_number"]
        self.sheet_name = data["sheet_name"]
        self.cell_range = data["cell_range"]
        self.heading_path = data["heading_path"]
        self.source_metadata = data["source_metadata"]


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
# Qdrant helpers
# ==================================================================


def _ingest_chunks(chunk_index: QdrantChunkIndex, dv: DocumentVersion, text: str) -> None:
    chunk_id = uuid4()
    chunk_data: dict[str, object] = {
        "project_id": str(dv.project_id),
        "document_id": str(dv.document_id),
        "document_version_id": str(dv.id),
        "chunk_id": str(chunk_id),
        "chunk_index": 0,
        "text": text,
        "source_type": "txt",
        "char_count": len(text),
        "page_number": None,
        "slide_number": None,
        "sheet_name": None,
        "cell_range": None,
        "heading_path": (),
        "source_metadata": {"filename": f"{dv.filename or 'doc'}.txt"},
    }
    chunk_index.ensure_collection()
    embedding = _DetEmbed(dim=VECTOR_SIZE)
    dense_vec = embedding.embed([text])[0]
    sparse_vec = LexicalSparseEncoder().encode_documents([text])[0]
    chunk_index.upsert_chunks(chunks=[_ChunkAdapter(chunk_data)], vectors=[dense_vec])
    chunk_index.upsert_sparse_vectors(chunk_ids=[chunk_id], vectors=[sparse_vec])


# ==================================================================
# Service builders
# ==================================================================


def _build_orchestrated(chunk_index: QdrantChunkIndex) -> OrchestratedRetrievalService:
    embedding = _DetEmbed(dim=VECTOR_SIZE)
    sparse_encoder = LexicalSparseEncoder()
    retrieval_svc = RetrievalService(
        embedding_gateway=embedding,
        sparse_encoder=sparse_encoder,
        retrieval_index=chunk_index,
        candidate_multiplier=3,
        max_candidate_limit=100,
        rrf_k=RRF_K,
    )
    rewriter = QueryRewriter(_NoopRewriter())
    reranker = RerankService(
        _PassthroughReranker(),
        max_query_chars=4096,
        max_documents=128,
        max_document_chars=4096,
    )
    return OrchestratedRetrievalService(
        query_rewriter=rewriter,
        retrieval_service=retrieval_svc,
        rerank_service=reranker,
        evidence_selector=EvidenceSelector(),
    )


def _build_coordinator(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
    orchestrated: OrchestratedRetrievalService,
    model_gateway: _CountingModelGateway,
) -> ExecuteReviewRunService:
    prepare_svc = PrepareReviewEvidenceService(
        uow_factory=uow_factory,
        orchestrated_retrieval_service=orchestrated,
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
    document_version: DocumentVersion


def _seed_full_review_run(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
) -> _SeedResult:
    """Create project, document, doc version, review run with source, and WE."""
    rid = uuid4()
    wid = uuid4()
    with uow_factory() as uow:
        p = Project(name="e2e-proj")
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
        document_version=dv,
    )


def _count_business_data(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork], pid: UUID, rid: UUID
) -> dict[str, int]:
    """Count requirements, versions, evidence, and links for a review run."""
    with uow_factory() as uow:
        reqs = uow.requirements.list_by_project(pid)
        all_ev = uow.evidence.list_by_review_run(pid, rid)
        links = 0
        versions = 0
        for r in reqs:
            vers = uow.requirements.list_versions(pid, r.id)
            versions += len(vers)
            for rv in vers:
                ev_links = uow.evidence.list_for_requirement_version(pid, rv.id)
                links += len(ev_links)
        uow.commit()
    return {
        "requirements": len(reqs),
        "versions": versions,
        "evidence": len(all_ev),
        "links": links,
    }


# ==================================================================
# Qdrant fixture
# ==================================================================


@pytest.fixture
def qdrant_collection() -> Iterator[str]:
    client = QdrantClient(url=QDRANT_URL)
    name = f"reqpilot_e2e_{uuid4().hex[:8]}"
    try:
        yield name
    finally:
        if client.collection_exists(name):
            client.delete_collection(name)
        client.close()


# ==================================================================
# P5-B4-I6 Group E: retry does not duplicate business data
# ==================================================================


class TestRetryNoDuplicateBusinessData:
    def test_checkpoint_recovery_does_not_re_run_extraction(
        self,
        uow_factory: Callable[[], SqlAlchemyUnitOfWork],
        test_database_url: str,
        qdrant_collection: str,
    ) -> None:
        """After successful extraction+persistence, checkpoint recovery
        (REBUILD_AND_INTERRUPT) does not call the model gateway again,
        and business data counts remain identical."""
        normalized = normalize_postgres_dsn(test_database_url)
        setup_postgres_checkpointer(normalized)

        seed = _seed_full_review_run(uow_factory)
        pid, rid, wid = seed.project_id, seed.review_run_id, seed.workflow_execution_id

        # ingest a chunk so extraction produces real evidence
        client = QdrantClient(url=QDRANT_URL)
        chunk_index = QdrantChunkIndex(
            client=client, collection_name=qdrant_collection, vector_size=VECTOR_SIZE
        )
        _ingest_chunks(chunk_index, seed.document_version, SAMPLE_TEXT)

        orchestrated = _build_orchestrated(chunk_index)
        model_gw = _CountingModelGateway(result=_model_output(["E1"]))
        execute_svc = _build_coordinator(uow_factory, orchestrated, model_gw)

        thread_id: str | None = None
        try:
            with open_postgres_checkpointer(normalized) as saver:
                wf, rec, _ = _build_workflow_services(uow_factory, execute_svc, saver=saver)

                # Phase 1: run worker → executes real pipeline → AWAITING_HUMAN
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

                # verify extraction happened exactly once
                assert model_gw.call_count == 1

                # record business data counts
                counts_before = _count_business_data(uow_factory, pid, rid)
                assert counts_before["requirements"] >= 1
                assert counts_before["evidence"] >= 1
                assert counts_before["versions"] >= 1
                assert counts_before["links"] >= 1

                # record current generation
                with uow_factory() as uow:
                    we = uow.workflow_executions.get_by_id(pid, wid)
                    assert we is not None
                    gen = we.checkpoint_generation
                    assert we.checkpoint_synchronized is True
                    uow.commit()

                thread_id = build_workflow_config(pid, wid, gen)["configurable"]["thread_id"]

                # Phase 2: simulate checkpoint loss
                saver.delete_thread(thread_id)

                # mark checkpoint unsynchronized so recovery will run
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

                # Phase 3: claim_next_checkpoint_sync → recover_checkpoint
                sync_claim = wf.claim_next_checkpoint_sync()
                assert sync_claim is not None
                synced = rec.recover_checkpoint(sync_claim)
                assert synced is True

                # verify model gateway was NOT called again
                assert model_gw.call_count == 1

            # Phase 4: verify business data unchanged
            counts_after = _count_business_data(uow_factory, pid, rid)
            assert counts_after == counts_before

            # Phase 5: saver reopen — checkpoint exists with correct interrupt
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
        uow_factory: Callable[[], SqlAlchemyUnitOfWork],
        test_database_url: str,
        qdrant_collection: str,
    ) -> None:
        """Complete business E2E with real ExecuteReviewRunService,
        PersistRequirementCandidatesService, and Workflow."""
        normalized = normalize_postgres_dsn(test_database_url)
        setup_postgres_checkpointer(normalized)

        seed = _seed_full_review_run(uow_factory)
        pid, rid, wid = seed.project_id, seed.review_run_id, seed.workflow_execution_id

        client = QdrantClient(url=QDRANT_URL)
        chunk_index = QdrantChunkIndex(
            client=client, collection_name=qdrant_collection, vector_size=VECTOR_SIZE
        )
        _ingest_chunks(chunk_index, seed.document_version, SAMPLE_TEXT)

        orchestrated = _build_orchestrated(chunk_index)
        model_gw = _CountingModelGateway(result=_model_output(["E1"]))
        execute_svc = _build_coordinator(uow_factory, orchestrated, model_gw)

        thread_id: str | None = None
        final_thread_id: str | None = None
        try:
            with open_postgres_checkpointer(normalized) as saver:
                wf, rec, _ = _build_workflow_services(uow_factory, execute_svc, saver=saver)

                # ── Phase 1: Worker executes → AWAITING_HUMAN ──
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

                # verify AWAITING_HUMAN + business data
                with uow_factory() as uow:
                    we = uow.workflow_executions.get_by_id(pid, wid)
                    assert we is not None
                    assert we.status == WorkflowExecutionStatus.AWAITING_HUMAN
                    assert we.checkpoint_synchronized is True
                    gen = we.checkpoint_generation
                    rr = uow.review_runs.get_by_id(pid, rid)
                    assert rr is not None
                    assert rr.status == ReviewRunStatus.AWAITING_REVIEW
                    # real requirements exist
                    reqs = uow.requirements.list_by_project(pid)
                    assert len(reqs) >= 1
                    rid_req = reqs[0].id
                    vers = uow.requirements.list_versions(pid, rid_req)
                    assert len(vers) >= 1
                    ver_id = vers[0].id
                    evs = uow.evidence.list_by_review_run(pid, rid)
                    assert len(evs) >= 1
                    links = uow.evidence.list_for_requirement_version(pid, ver_id)
                    assert len(links) >= 1
                    uow.commit()

                thread_id = build_workflow_config(pid, wid, gen)["configurable"]["thread_id"]

                # record requirement/version/evidence ids for later comparison
                req_ids_before = {r.id for r in reqs}
                ver_ids_before = {v.id for v in vers}
                ev_ids_before = {e.id for e in evs}

                # ── Phase 2: Human decision ──
                submission_id = uuid4()
                decision_result = wf.apply_human_decision(
                    project_id=pid,
                    review_run_id=rid,
                    workflow_execution_id=wid,
                    submission_id=submission_id,
                    decision=HumanReviewDecision.APPROVE,
                    comment="approved",
                )
                assert decision_result.decision.idempotent is False
                assert decision_result.checkpoint_synchronized is True

                # ── Phase 3: Verify COMPLETED state ──
                with uow_factory() as uow:
                    we2 = uow.workflow_executions.get_by_id(pid, wid)
                    assert we2 is not None
                    assert we2.status == WorkflowExecutionStatus.COMPLETED
                    assert we2.checkpoint_synchronized is True

                    rr2 = uow.review_runs.get_by_id(pid, rid)
                    assert rr2 is not None
                    assert rr2.status == ReviewRunStatus.COMPLETED

                    dec = uow.review_decisions.get_for_review_run(pid, rid)
                    assert dec is not None
                    assert dec.decision == HumanReviewDecision.APPROVE
                    decision_id = dec.id

                    # business data unchanged
                    reqs_after = uow.requirements.list_by_project(pid)
                    assert {r.id for r in reqs_after} == req_ids_before
                    vers_after = uow.requirements.list_versions(pid, rid_req)
                    assert {v.id for v in vers_after} == ver_ids_before
                    evs_after = uow.evidence.list_by_review_run(pid, rid)
                    assert {e.id for e in evs_after} == ev_ids_before

                    final_gen = we2.checkpoint_generation
                    uow.commit()

                final_thread_id = build_workflow_config(pid, wid, final_gen)["configurable"][
                    "thread_id"
                ]

                # ── Phase 4: Idempotent decision retry ──
                result_idem = wf.apply_human_decision(
                    project_id=pid,
                    review_run_id=rid,
                    workflow_execution_id=wid,
                    submission_id=submission_id,
                    decision=HumanReviewDecision.APPROVE,
                    comment="approved",
                )
                assert result_idem.decision.idempotent is True

                # verify no second decision created
                with uow_factory() as uow:
                    dec2 = uow.review_decisions.get_for_review_run(pid, rid)
                    assert dec2 is not None
                    assert dec2.id == decision_id
                    uow.commit()

            # ── Phase 5: Saver reopen — terminal checkpoint ──
            with open_postgres_checkpointer(normalized) as saver2:
                graph2 = build_review_workflow(
                    execute_review_run_service=execute_svc, checkpointer=saver2
                )
                cfg2 = build_workflow_config(pid, wid, final_gen)
                snap2 = graph2.get_state(cfg2)
                assert snap2 is not None
                assert snap2.next == ()
                values = snap2.values
                assert isinstance(values, dict)
                assert values.get("review_run_status") == ReviewRunStatus.COMPLETED.value
                assert values.get("workflow_status") == WorkflowExecutionStatus.COMPLETED.value
                assert values.get("decision_id") == decision_id

        finally:
            if thread_id:
                _delete_thread(normalized, thread_id)
            if final_thread_id:
                _delete_thread(normalized, final_thread_id)

    def test_project_isolation_with_real_pipeline(
        self,
        uow_factory: Callable[[], SqlAlchemyUnitOfWork],
        test_database_url: str,
        qdrant_collection: str,
    ) -> None:
        """Project A's complete workflow does not read or affect project B."""
        normalized = normalize_postgres_dsn(test_database_url)
        setup_postgres_checkpointer(normalized)

        # project A: full setup
        seed_a = _seed_full_review_run(uow_factory)
        pid_a, _rid_a, wid_a = (
            seed_a.project_id,
            seed_a.review_run_id,
            seed_a.workflow_execution_id,
        )

        client = QdrantClient(url=QDRANT_URL)
        chunk_index = QdrantChunkIndex(
            client=client, collection_name=qdrant_collection, vector_size=VECTOR_SIZE
        )
        _ingest_chunks(chunk_index, seed_a.document_version, SAMPLE_TEXT)

        orchestrated = _build_orchestrated(chunk_index)
        model_gw_a = _CountingModelGateway(result=_model_output(["E1"]))
        execute_svc_a = _build_coordinator(uow_factory, orchestrated, model_gw_a)

        # project B: empty review run (no WE, no chunks)
        rid_b = uuid4()
        with uow_factory() as uow:
            p_b = Project(name="e2e-proj-b")
            uow.projects.create(p_b)
            doc_b = Document(project_id=p_b.id, title="d-b")
            uow.documents.create(doc_b)
            dv_b = DocumentVersion(
                project_id=p_b.id,
                document_id=doc_b.id,
                document_type=DocumentType.TXT,
                source_kind=SourceKind.FILE,
                version_number=1,
                filename="b.txt",
            )
            uow.document_versions.create(dv_b)
            src_b = ReviewRunSource(
                project_id=p_b.id,
                review_run_id=rid_b,
                document_id=doc_b.id,
                document_version_id=dv_b.id,
                ordinal=0,
            )
            rr_b = ReviewRun(project_id=p_b.id, id=rid_b, review_goal="b")
            uow.review_runs.create(rr_b, [src_b])
            uow.commit()
            pid_b = p_b.id
            # project B has no WE enqueued

        model_gw_b = _CountingModelGateway(result=_model_output(["E1"]))
        execute_svc_b = _build_coordinator(uow_factory, orchestrated, model_gw_b)

        thread_id_a: str | None = None
        try:
            with open_postgres_checkpointer(normalized) as saver:
                wf_a, rec_a, _ = _build_workflow_services(
                    uow_factory, execute_svc_a, saver=saver, worker_id="w_a"
                )
                wf_b, _, _ = _build_workflow_services(
                    uow_factory, execute_svc_b, saver=saver, worker_id="w_b"
                )

                # execute project A
                worker_a = ReviewWorkflowWorker(
                    workflow_service=wf_a,
                    recovery_service=rec_a,
                    uow_factory=uow_factory,
                    worker_id="w_a",
                )
                result_a = worker_a.run_once()
                assert result_a.outcome in (
                    WorkerCycleOutcome.EXECUTION_COMPLETED,
                    WorkerCycleOutcome.CHECKPOINT_SYNCED,
                )

                # project A has real requirements
                with uow_factory() as uow:
                    reqs_a = uow.requirements.list_by_project(pid_a)
                    assert len(reqs_a) >= 1
                    we_a = uow.workflow_executions.get_by_id(pid_a, wid_a)
                    assert we_a is not None
                    assert we_a.status == WorkflowExecutionStatus.AWAITING_HUMAN
                    gen_a = we_a.checkpoint_generation
                    uow.commit()

                thread_id_a = build_workflow_config(pid_a, wid_a, gen_a)["configurable"][
                    "thread_id"
                ]

                # project B: cross-project access denied
                with uow_factory() as uow:
                    we_cross = uow.workflow_executions.get_by_id(pid_b, wid_a)
                    assert we_cross is None
                    # project B has no requirements from project A
                    reqs_b = uow.requirements.list_by_project(pid_b)
                    assert len(reqs_b) == 0
                    uow.commit()

                # project B claim_next → EMPTY (no WE enqueued)
                result_b = wf_b.claim_next_execution()
                assert result_b.outcome == ClaimNextOutcome.EMPTY

        finally:
            if thread_id_a:
                _delete_thread(normalized, thread_id_a)
