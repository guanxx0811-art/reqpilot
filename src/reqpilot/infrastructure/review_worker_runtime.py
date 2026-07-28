"""P5-B4-I5 Worker runtime — 生产级 composition root。

复用 apps/api/dependencies.py 的中性 builder 模式，不导入 FastAPI。
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta

from qdrant_client import QdrantClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from reqpilot.ai.graph.checkpointer_adapter import (
    normalize_postgres_dsn,
    open_postgres_checkpointer,
    setup_postgres_checkpointer,
)
from reqpilot.ai.graph.review_workflow import build_review_workflow
from reqpilot.application.ports.model_call_recorder import ModelCallRecorder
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
from reqpilot.application.review.review_worker import ReviewWorkflowWorker
from reqpilot.application.review.review_workflow_recovery_service import (
    ReviewWorkflowRecoveryService,
)
from reqpilot.application.review.review_workflow_service import ReviewWorkflowService
from reqpilot.domain.modeling import ModelRole
from reqpilot.infrastructure.config import Settings, get_settings
from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from reqpilot.infrastructure.embedding.http_embedding_gateway import (
    HttpEmbeddingGateway,
)
from reqpilot.infrastructure.model.zhipu_model_gateway import (
    ZhipuModelGateway,
    ZhipuRoleParameters,
)
from reqpilot.infrastructure.model.zhipu_query_rewrite_gateway import (
    ZhipuQueryRewriteGateway,
)
from reqpilot.infrastructure.model.zhipu_rerank_gateway import ZhipuRerankGateway
from reqpilot.infrastructure.retrieval.lexical_sparse_encoder import (
    LexicalSparseEncoder,
)
from reqpilot.infrastructure.vector.qdrant_chunk_index import QdrantChunkIndex


def _build_role_parameters(s: Settings) -> dict[ModelRole, ZhipuRoleParameters]:
    return {
        ModelRole.FAST: ZhipuRoleParameters(
            thinking_type="disabled",
            reasoning_effort=None,
            max_tokens=s.model_fast_max_tokens,
        ),
        ModelRole.STANDARD: ZhipuRoleParameters(
            thinking_type="enabled",
            reasoning_effort="high",
            max_tokens=s.model_standard_max_tokens,
        ),
        ModelRole.REASONING: ZhipuRoleParameters(
            thinking_type="enabled",
            reasoning_effort="max",
            max_tokens=s.model_reasoning_max_tokens,
        ),
    }


def _build_model_gateway(
    s: Settings,
    recorder: ModelCallRecorder | None = None,
) -> ZhipuModelGateway:
    return ZhipuModelGateway(
        api_key=s.zai_api_key,
        endpoint=s.zai_chat_endpoint,
        model=s.model_fast,
        role_parameters=_build_role_parameters(s),
        timeout=s.model_timeout_seconds,
        max_retries=s.model_max_retries,
        model_call_recorder=recorder,
    )


def _build_orchestrated_retrieval(s: Settings) -> OrchestratedRetrievalService:
    chunk_idx = QdrantChunkIndex(
        client=QdrantClient(url=s.qdrant_url),
        collection_name=s.qdrant_collection,
        vector_size=s.embedding_dimension,
    )
    retrieval_svc = RetrievalService(
        embedding_gateway=HttpEmbeddingGateway(
            endpoint=s.embedding_endpoint,
            api_key=s.zai_api_key,
            model=s.embedding_model,
            dimension=s.embedding_dimension,
            batch_size=s.embedding_batch_size,
            timeout=s.embedding_timeout_seconds,
        ),
        sparse_encoder=LexicalSparseEncoder(k1=s.sparse_bm25_k1),
        retrieval_index=chunk_idx,
        candidate_multiplier=s.retrieval_candidate_multiplier,
        max_candidate_limit=s.retrieval_max_candidate_limit,
        rrf_k=s.retrieval_rrf_k,
    )
    qw = QueryRewriter(
        ZhipuQueryRewriteGateway(
            endpoint=s.zai_chat_endpoint,
            api_key=s.zai_api_key,
            model=s.model_fast,
            timeout=s.model_timeout_seconds,
            max_retries=s.model_max_retries,
            rewrite_max_chars=s.query_rewrite_max_chars,
        )
    )
    rerank = RerankService(
        ZhipuRerankGateway(
            endpoint=s.zai_rerank_endpoint,
            api_key=s.zai_api_key,
            model=s.model_rerank,
            timeout=s.model_timeout_seconds,
            max_retries=s.model_max_retries,
            max_query_chars=s.rerank_max_query_chars,
            max_documents=s.rerank_max_documents,
            max_document_chars=s.rerank_max_document_chars,
        ),
        max_query_chars=s.rerank_max_query_chars,
        max_documents=s.rerank_max_documents,
        max_document_chars=s.rerank_max_document_chars,
    )
    return OrchestratedRetrievalService(
        query_rewriter=qw,
        retrieval_service=retrieval_svc,
        rerank_service=rerank,
        evidence_selector=EvidenceSelector(),
    )


@contextmanager
def build_worker_runtime(
    settings: Settings | None = None,
) -> Iterator[ReviewWorkflowWorker]:
    if settings is None:
        settings = get_settings()

    engine = create_engine(settings.database_url, future=True)
    try:
        session_factory: sessionmaker[Session] = sessionmaker(
            bind=engine,
            class_=Session,
            future=True,
        )

        def uow_factory() -> SqlAlchemyUnitOfWork:
            return SqlAlchemyUnitOfWork(session_factory)

        normalized_dsn = normalize_postgres_dsn(settings.database_url)
        setup_postgres_checkpointer(normalized_dsn)
        stale_td = timedelta(seconds=settings.worker_stale_timeout)
        from reqpilot.infrastructure.model.sql_model_call_recorder import (
            SqlAlchemyModelCallRecorder,
        )

        recorder = SqlAlchemyModelCallRecorder(uow_factory=uow_factory)
        model_gw = _build_model_gateway(settings, recorder=recorder)
        orch_retrieval = _build_orchestrated_retrieval(settings)
        prepare_evidence = PrepareReviewEvidenceService(
            uow_factory=uow_factory,
            orchestrated_retrieval_service=orch_retrieval,
        )
        extract_svc = ExtractRequirementCandidatesService(
            prepare_review_evidence_service=prepare_evidence,
            model_gateway=model_gw,
        )
        persist_svc = PersistRequirementCandidatesService(uow_factory=uow_factory)
        detect_issues_svc = DetectIssuesService(model_gateway=model_gw)
        assess_risk_svc = AssessReviewRiskService()
        generate_report_svc = GenerateReviewReportService(model_gateway=model_gw)
        persist_analysis_svc = PersistReviewAnalysisService(uow_factory=uow_factory)
        execute_svc = ExecuteReviewRunService(
            uow_factory=uow_factory,
            extract_service=extract_svc,
            persist_service=persist_svc,
            detect_issues_service=detect_issues_svc,
            assess_risk_service=assess_risk_svc,
            generate_report_service=generate_report_svc,
            persist_analysis_service=persist_analysis_svc,
            stale_timeout=stale_td,
        )
        apply_svc = ApplyHumanReviewDecisionService(uow_factory)

        with open_postgres_checkpointer(normalized_dsn) as saver:
            graph = build_review_workflow(
                execute_review_run_service=execute_svc,
                checkpointer=saver,
            )
            recovery_svc = ReviewWorkflowRecoveryService(
                uow_factory=uow_factory,
                graph=graph,
                worker_id=settings.worker_id,
                stale_timeout=stale_td,
            )
            workflow_svc = ReviewWorkflowService(
                uow_factory=uow_factory,
                graph=graph,
                execute_review_run_service=execute_svc,
                apply_decision_service=apply_svc,
                recovery_service=recovery_svc,
                worker_id=settings.worker_id,
                stale_timeout=stale_td,
            )
            worker = ReviewWorkflowWorker(
                workflow_service=workflow_svc,
                recovery_service=recovery_svc,
                uow_factory=uow_factory,
                worker_id=settings.worker_id,
                poll_interval=settings.worker_poll_interval,
                max_idle_backoff=settings.worker_max_idle_backoff,
                heartbeat_interval=settings.worker_heartbeat_interval,
                heartbeat_failure_threshold=settings.worker_heartbeat_failure_threshold,
            )
            try:
                yield worker
            finally:
                worker.stop()
    finally:
        engine.dispose()
