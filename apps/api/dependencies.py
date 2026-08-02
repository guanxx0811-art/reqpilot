"""FastAPI 依赖注入。"""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any

from fastapi import Depends
from qdrant_client import QdrantClient
from sqlalchemy.orm import Session

if TYPE_CHECKING:
    from reqpilot.application.ports.model_gateway import QueryRewriteGateway, RerankGateway
    from reqpilot.application.retrieval.orchestrated_retrieval_service import (
        OrchestratedRetrievalService,
    )
    from reqpilot.application.retrieval.query_rewriter import QueryRewriter
    from reqpilot.application.retrieval.rerank_service import RerankService

from reqpilot.application.ingestion.ingestion_service import IngestionService
from reqpilot.application.ports.file_storage import FileStorage
from reqpilot.application.ports.model_gateway import ModelGateway
from reqpilot.application.ports.sparse_encoder import SparseEncoder
from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.application.retrieval.retrieval_service import RetrievalService
from reqpilot.application.retrieval.sparse_backfill_service import SparseBackfillService
from reqpilot.application.services.document_deletion_service import DocumentDeletionService
from reqpilot.application.services.document_service import DocumentService
from reqpilot.application.services.document_version_service import DocumentVersionService
from reqpilot.application.services.ingestion_api_service import IngestionApiService
from reqpilot.application.services.project_service import ProjectService
from reqpilot.domain.document_versions.repository import DocumentVersionRepository
from reqpilot.domain.documents.repository import DocumentRepository
from reqpilot.domain.modeling import ModelRole
from reqpilot.domain.projects.repository import ProjectRepository
from reqpilot.infrastructure.chunking.chunker import Chunker
from reqpilot.infrastructure.config import Settings, get_settings
from reqpilot.infrastructure.database.repositories.document_repository import (
    SqlAlchemyDocumentRepository,
)
from reqpilot.infrastructure.database.repositories.document_version_repository import (
    SqlAlchemyDocumentVersionRepository,
)
from reqpilot.infrastructure.database.repositories.project_repository import (
    SqlAlchemyProjectRepository,
)
from reqpilot.infrastructure.database.repositories.work_order_repository import (
    SqlAlchemyWorkOrderRepository,
)
from reqpilot.infrastructure.database.session import get_db, get_default_factory
from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from reqpilot.infrastructure.embedding.http_embedding_gateway import HttpEmbeddingGateway
from reqpilot.infrastructure.model.zhipu_model_gateway import (
    ZhipuModelGateway,
    ZhipuRoleParameters,
)
from reqpilot.infrastructure.parsing.registry import ParserRegistry
from reqpilot.infrastructure.retrieval.lexical_sparse_encoder import LexicalSparseEncoder
from reqpilot.infrastructure.storage.local_file_storage import LocalFileStorage
from reqpilot.infrastructure.vector.qdrant_chunk_index import QdrantChunkIndex

SessionDep = Annotated[Session, Depends(get_db)]

_ALLOWED_EXTENSIONS = frozenset({"pdf", "docx", "pptx", "xlsx", "txt"})
_STALE_TIMEOUT = timedelta(minutes=10)


def get_model_gateway() -> ModelGateway:
    """构造 ModelGateway——real=deepseek / fake 禁用正常运行。"""
    settings = get_settings()
    if settings.model_gateway_mode != "real":
        raise ValueError(f"MODEL_GATEWAY_MODE={settings.model_gateway_mode}，非 real 模式不支持")
    if settings.model_provider == "deepseek":
        if not settings.deepseek_api_key or not settings.deepseek_api_key.strip():
            raise ValueError("DEEPSEEK_API_KEY 未配置")
        from reqpilot.infrastructure.model.deepseek_model_gateway import (
            DeepSeekModelGateway,
        )
        return DeepSeekModelGateway(
            api_key=settings.deepseek_api_key.strip(),
            endpoint=settings.deepseek_chat_endpoint.strip(),
            model=settings.model_fast.strip(),
            max_tokens=settings.model_standard_max_tokens,
            timeout=settings.model_timeout_seconds,
            max_retries=settings.model_max_retries,
        )
    raise ValueError(f"不支持的 MODEL_PROVIDER: {settings.model_provider}")


def get_project_repository(session: SessionDep) -> ProjectRepository:
    return SqlAlchemyProjectRepository(session)


def get_document_repository(session: SessionDep) -> DocumentRepository:
    return SqlAlchemyDocumentRepository(session)


def get_document_version_repository(session: SessionDep) -> DocumentVersionRepository:
    return SqlAlchemyDocumentVersionRepository(session)


def get_project_service(
    project_repo: Annotated[ProjectRepository, Depends(get_project_repository)],
) -> ProjectService:
    return ProjectService(project_repo)


def get_document_service(
    document_repo: Annotated[DocumentRepository, Depends(get_document_repository)],
    project_repo: Annotated[ProjectRepository, Depends(get_project_repository)],
) -> DocumentService:
    return DocumentService(document_repo, project_repo)


def get_document_version_service(
    version_repo: Annotated[DocumentVersionRepository, Depends(get_document_version_repository)],
    document_repo: Annotated[DocumentRepository, Depends(get_document_repository)],
    project_repo: Annotated[ProjectRepository, Depends(get_project_repository)],
) -> DocumentVersionService:
    return DocumentVersionService(version_repo, document_repo, project_repo)


def get_uow_factory() -> Callable[[], UnitOfWork]:
    return lambda: SqlAlchemyUnitOfWork(get_default_factory())


def get_document_deletion_service(
    uow_factory: Annotated[Callable[[], UnitOfWork], Depends(get_uow_factory)],
) -> DocumentDeletionService:
    return DocumentDeletionService(uow_factory=uow_factory)


def get_file_storage() -> FileStorage:
    settings = get_settings()
    return LocalFileStorage(
        Path(settings.storage_root), _ALLOWED_EXTENSIONS, settings.max_upload_size
    )


def get_ingestion_api_service(
    uow_factory: Annotated[Callable[[], UnitOfWork], Depends(get_uow_factory)],
    file_storage: Annotated[FileStorage, Depends(get_file_storage)],
) -> IngestionApiService:
    return IngestionApiService(uow_factory=uow_factory, file_storage=file_storage)


def build_chunk_index() -> QdrantChunkIndex:
    settings = get_settings()
    return QdrantChunkIndex(
        client=QdrantClient(url=settings.qdrant_url),
        collection_name=settings.qdrant_collection,
        vector_size=settings.embedding_dimension,
    )


def build_sparse_encoder() -> SparseEncoder:
    settings = get_settings()
    return LexicalSparseEncoder(k1=settings.sparse_bm25_k1)


def build_retrieval_service() -> RetrievalService:
    settings = get_settings()
    chunk_index = build_chunk_index()
    return RetrievalService(
        embedding_gateway=HttpEmbeddingGateway(
            endpoint=settings.embedding_endpoint,
            api_key=settings.zai_api_key,
            model=settings.embedding_model,
            dimension=settings.embedding_dimension,
            batch_size=settings.embedding_batch_size,
            timeout=settings.embedding_timeout_seconds,
        ),
        sparse_encoder=build_sparse_encoder(),
        retrieval_index=chunk_index,
        candidate_multiplier=settings.retrieval_candidate_multiplier,
        max_candidate_limit=settings.retrieval_max_candidate_limit,
        rrf_k=settings.retrieval_rrf_k,
    )


def build_sparse_backfill_service() -> SparseBackfillService:
    return SparseBackfillService(
        uow_factory=get_uow_factory(),
        sparse_encoder=build_sparse_encoder(),
        sparse_vector_writer=build_chunk_index(),
    )


# ------------------------------------------------------------------ #
# Phase 3 B5：模型增强检索
# ------------------------------------------------------------------ #


def build_query_rewrite_gateway() -> QueryRewriteGateway:
    """返回 ZhipuQueryRewriteGateway——构造时不联网。"""
    from reqpilot.infrastructure.model.zhipu_query_rewrite_gateway import (
        ZhipuQueryRewriteGateway,
    )

    settings = get_settings()
    return ZhipuQueryRewriteGateway(
        endpoint=settings.zai_chat_endpoint,
        api_key=settings.zai_api_key,
        model=settings.model_fast,
        timeout=settings.model_timeout_seconds,
        max_retries=settings.model_max_retries,
        rewrite_max_chars=settings.query_rewrite_max_chars,
    )


def build_rerank_gateway() -> RerankGateway:
    """返回 ZhipuRerankGateway——构造时不联网。"""
    from reqpilot.infrastructure.model.zhipu_rerank_gateway import ZhipuRerankGateway

    settings = get_settings()
    return ZhipuRerankGateway(
        endpoint=settings.zai_rerank_endpoint,
        api_key=settings.zai_api_key,
        model=settings.model_rerank,
        timeout=settings.model_timeout_seconds,
        max_retries=settings.model_max_retries,
        max_query_chars=settings.rerank_max_query_chars,
        max_documents=settings.rerank_max_documents,
        max_document_chars=settings.rerank_max_document_chars,
    )


def build_query_rewriter() -> QueryRewriter:
    from reqpilot.application.retrieval.query_rewriter import QueryRewriter

    gw = build_query_rewrite_gateway()
    return QueryRewriter(gw)


def build_rerank_service() -> RerankService:
    from reqpilot.application.retrieval.rerank_service import RerankService

    settings = get_settings()
    gw = build_rerank_gateway()
    return RerankService(
        gw,
        max_query_chars=settings.rerank_max_query_chars,
        max_documents=settings.rerank_max_documents,
        max_document_chars=settings.rerank_max_document_chars,
    )


def build_orchestrated_retrieval_service() -> OrchestratedRetrievalService:
    from reqpilot.application.retrieval.evidence_selector import EvidenceSelector
    from reqpilot.application.retrieval.orchestrated_retrieval_service import (
        OrchestratedRetrievalService,
    )

    return OrchestratedRetrievalService(
        query_rewriter=build_query_rewriter(),
        retrieval_service=build_retrieval_service(),
        rerank_service=build_rerank_service(),
        evidence_selector=EvidenceSelector(),
    )


def build_ingestion_service() -> IngestionService:
    settings = get_settings()
    chunk_index = build_chunk_index()
    return IngestionService(
        uow_factory=get_uow_factory(),
        file_storage=get_file_storage(),
        parser_provider=ParserRegistry().get,
        chunker=Chunker(),
        embedding_gateway=HttpEmbeddingGateway(
            endpoint=settings.embedding_endpoint,
            api_key=settings.zai_api_key,
            model=settings.embedding_model,
            dimension=settings.embedding_dimension,
            batch_size=settings.embedding_batch_size,
            timeout=settings.embedding_timeout_seconds,
        ),
        chunk_index=chunk_index,
        stale_timeout=_STALE_TIMEOUT,
        sparse_encoder=build_sparse_encoder(),
        sparse_vector_writer=chunk_index,
    )


# ------------------------------------------------------------------ #
# Phase 4：结构化模型网关
# ------------------------------------------------------------------ #


def _build_role_parameters(
    settings: Settings | None = None,
) -> dict[ModelRole, ZhipuRoleParameters]:
    """构建三角色 ZhipuRoleParameters 映射。"""
    s = settings or get_settings()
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


def build_model_gateway() -> ModelGateway:
    """构造 ZhipuModelGateway——不联网，不创建数据库 Session，不访问 Qdrant。

    缺少 API key 时抛 ModelConfigurationError（脱敏，不含 key 值）。
    """
    from reqpilot.domain.errors import ModelConfigurationError

    settings = get_settings()
    if not settings.zai_api_key.strip():
        raise ModelConfigurationError("ZAI_API_KEY 未配置")

    return ZhipuModelGateway(
        api_key=settings.zai_api_key,
        endpoint=settings.zai_chat_endpoint,
        model=settings.model_fast,
        role_parameters=_build_role_parameters(settings),
        timeout=settings.model_timeout_seconds,
        max_retries=settings.model_max_retries,
    )


# ------------------------------------------------------------------ #
# Phase 5 P5-B5：Review Workflow Service
# ------------------------------------------------------------------ #


def get_review_workflow_service() -> Any:
    """构造 ReviewWorkflowService——用于 API 路由的 workflow 操作依赖。"""
    from datetime import timedelta

    from reqpilot.ai.graph.review_workflow import build_review_workflow
    from reqpilot.application.review.apply_human_review_decision import (
        ApplyHumanReviewDecisionService,
    )
    from reqpilot.application.review.assess_review_risk_service import (
        AssessReviewRiskService,
    )
    from reqpilot.application.review.detect_issues_service import (
        DetectIssuesService,
    )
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
    from reqpilot.application.review.review_workflow_recovery_service import (
        ReviewWorkflowRecoveryService,
    )
    from reqpilot.application.review.review_workflow_service import ReviewWorkflowService

    uow_factory = get_uow_factory()
    stale_td = timedelta(minutes=5)

    model_gw = build_model_gateway()
    orch_retrieval = build_orchestrated_retrieval_service()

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

    apply_decision_svc = ApplyHumanReviewDecisionService(uow_factory)
    graph = build_review_workflow(
        execute_review_run_service=execute_svc,
        checkpointer=None,
    )

    recovery_svc = ReviewWorkflowRecoveryService(
        uow_factory=uow_factory,
        graph=graph,
        worker_id="api-worker",
        stale_timeout=stale_td,
    )

    return ReviewWorkflowService(
        uow_factory=uow_factory,
        graph=graph,
        execute_review_run_service=execute_svc,
        apply_decision_service=apply_decision_svc,
        recovery_service=recovery_svc,
        worker_id="api-worker",
        stale_timeout=stale_td,
    )


# ------------------------------------------------------------------ #
# Phase 8：Requirement Read Service
# ------------------------------------------------------------------ #


def get_requirement_read_service(session: SessionDep) -> Any:
    """构造 RequirementReadService——只读查询，不写数据库。"""
    from reqpilot.application.requirement.requirement_read_service import (
        RequirementReadService,
    )
    from reqpilot.infrastructure.database.repositories.action_item_repository import (
        SqlAlchemyActionItemRepository,
    )
    from reqpilot.infrastructure.database.repositories.analysis_decision_repository import (
        SqlAlchemyAnalysisDecisionRepository,
    )
    from reqpilot.infrastructure.database.repositories.evidence_repository import (
        SqlAlchemyEvidenceRepository,
    )
    from reqpilot.infrastructure.database.repositories.issue_repository import (
        SqlAlchemyIssueRepository,
    )
    from reqpilot.infrastructure.database.repositories.project_repository import (
        SqlAlchemyProjectRepository,
    )
    from reqpilot.infrastructure.database.repositories.requirement_repository import (
        SqlAlchemyRequirementRepository,
    )
    from reqpilot.infrastructure.database.repositories.review_run_repository import (
        SqlAlchemyReviewRunRepository,
    )
    from reqpilot.infrastructure.database.repositories.work_order_repository import (
        SqlAlchemyWorkOrderRepository,
    )

    return RequirementReadService(
        project_repo=SqlAlchemyProjectRepository(session),
        requirement_repo=SqlAlchemyRequirementRepository(session),
        evidence_repo=SqlAlchemyEvidenceRepository(session),
        issue_repo=SqlAlchemyIssueRepository(session),
        decision_repo=SqlAlchemyAnalysisDecisionRepository(session),
        action_item_repo=SqlAlchemyActionItemRepository(session),
        work_order_repo=SqlAlchemyWorkOrderRepository(session),
        review_run_repo=SqlAlchemyReviewRunRepository(session),
    )


# ------------------------------------------------------------------ #
# Phase 10A：WorkOrder Service
# ------------------------------------------------------------------ #


def get_work_order_repository(session: SessionDep) -> SqlAlchemyWorkOrderRepository:
    return SqlAlchemyWorkOrderRepository(session)


def get_work_order_service(
    wo_repo: Annotated[SqlAlchemyWorkOrderRepository, Depends(get_work_order_repository)],
    project_repo: Annotated[ProjectRepository, Depends(get_project_repository)],
) -> Any:
    from reqpilot.application.services.work_order_service import WorkOrderService

    return WorkOrderService(wo_repo, project_repo)


def get_work_order_ai_service(
    session: SessionDep,
) -> Any:
    """构造 WorkOrderAIService——Phase 10A-2 AI 评审编排。"""
    from reqpilot.application.services.work_order_ai_service import WorkOrderAIService
    from reqpilot.infrastructure.database.repositories.document_version_repository import (
        SqlAlchemyDocumentVersionRepository,
    )

    return WorkOrderAIService(
        uow_factory=get_uow_factory(),
        version_repo=SqlAlchemyDocumentVersionRepository(session),
    )


def get_work_order_review_service(
    uow_factory: Annotated[Callable[[], UnitOfWork], Depends(get_uow_factory)],
) -> Any:
    """构造 WorkOrderReviewService——Phase 10A-3 人工审核编排。"""
    from reqpilot.application.services.work_order_review_service import (
        WorkOrderReviewService,
    )

    return WorkOrderReviewService(uow_factory=uow_factory)


def get_work_order_registration_service(
    uow_factory: Annotated[Callable[[], UnitOfWork], Depends(get_uow_factory)],
) -> Any:
    """构造 WorkOrderRegistrationService——Phase 10A-3 需求登记编排。"""
    from reqpilot.application.services.work_order_registration_service import (
        WorkOrderRegistrationService,
    )

    return WorkOrderRegistrationService(uow_factory=uow_factory)


def get_work_order_edit_lock_service(
    uow_factory: Annotated[Callable[[], UnitOfWork], Depends(get_uow_factory)],
) -> Any:
    """构造 WorkOrderEditLockService——Phase 10A-4 编辑锁。"""
    from reqpilot.application.services.work_order_edit_lock_service import (
        WorkOrderEditLockService,
    )

    return WorkOrderEditLockService(uow_factory=uow_factory)


# ------------------------------------------------------------------ #
# Phase 10B1-A：Brainstorm Session & SkillRun Services
# ------------------------------------------------------------------ #


def get_brainstorm_session_service(
    uow_factory: Annotated[Callable[[], UnitOfWork], Depends(get_uow_factory)],
) -> Any:
    """构造 BrainstormSessionService——Phase 10B1-A 会话生命周期。"""
    from reqpilot.application.services.brainstorm_session_service import (
        BrainstormSessionService,
    )

    return BrainstormSessionService(uow_factory)


def get_skill_run_service(
    uow_factory: Annotated[Callable[[], UnitOfWork], Depends(get_uow_factory)],
) -> Any:
    """构造 SkillRunService——Phase 10B1-A fake/stub Skill 执行。

    10B1-A 使用 FakeModelGateway；后续批次替换为真实 ModelGateway。
    """

    from reqpilot.ai.skills.brainstorm_schemas import (
        RequirementBrainstormOutput,
        StructuredDelta,
    )
    from reqpilot.ai.skills.executor import SkillExecutor
    from reqpilot.ai.skills.registry import create_default_registry
    from reqpilot.application.services.skill_run_service import SkillRunService
    from tests.fakes.model_gateway import FakeModelGateway

    registry = create_default_registry()
    fake_output = RequirementBrainstormOutput(
        assistant_reply="stub reply",
        structured_delta=StructuredDelta(actions=[], source_refs=[], assumptions=[]),
    )
    gateway = FakeModelGateway(result=fake_output)
    executor = SkillExecutor(registry, gateway)
    return SkillRunService(uow_factory, executor)


# ------------------------------------------------------------------ #
# Phase 10B1-B：Brainstorm Turn、Context、Conclusion Services
# ------------------------------------------------------------------ #


def get_context_service(
    uow_factory: Annotated[Callable[[], UnitOfWork], Depends(get_uow_factory)],
) -> Any:
    """构造 ContextService——Phase 10B1-B 上下文选择与资源加载。"""
    from reqpilot.application.services.context_service import ContextService

    return ContextService(uow_factory)


def get_conclusion_service(
    uow_factory: Annotated[Callable[[], UnitOfWork], Depends(get_uow_factory)],
) -> Any:
    """构造 ConclusionService——Phase 10B1-B 结构化结论人工操作。"""
    from reqpilot.application.services.conclusion_service import ConclusionService

    return ConclusionService(uow_factory)


def get_brainstorm_turn_service() -> Any:
    """构造 BrainstormTurnService——Phase 10B1-B 头脑风暴 turn 编排。

    10B1-B 使用 FakeModelGateway；后续批次替换为真实 ModelGateway。
    """
    from reqpilot.ai.skills.brainstorm_schemas import (
        ConclusionDeltaItem,
        RequirementBrainstormOutput,
        StructuredDelta,
    )
    from reqpilot.ai.skills.executor import SkillExecutor
    from reqpilot.ai.skills.registry import create_default_registry
    from reqpilot.application.services.brainstorm_turn_service import (
        BrainstormTurnService,
    )
    from reqpilot.application.services.context_service import ContextService
    from reqpilot.domain.enums import (
        ConclusionCategory,
        ConclusionDeltaAction,
        ConclusionItemStatus,
    )
    from tests.fakes.model_gateway import FakeModelGateway

    uow_factory = get_uow_factory()
    registry = create_default_registry()
    fake_output = RequirementBrainstormOutput(
        assistant_reply="这是一个 fake 回复，用于测试头脑风暴 turn 编排。",
        follow_up_needed=False,
        follow_up_questions=[],
        structured_delta=StructuredDelta(
            actions=[
                ConclusionDeltaItem(
                    action=ConclusionDeltaAction.ADD,
                    category=ConclusionCategory.USER_ROLE,
                    content="测试用户角色",
                    status=ConclusionItemStatus.AI_SUGGESTED,
                    reason="fake extraction",
                ),
                ConclusionDeltaItem(
                    action=ConclusionDeltaAction.ADD,
                    category=ConclusionCategory.USER_GOAL,
                    content="测试用户目标",
                    status=ConclusionItemStatus.AI_SUGGESTED,
                    reason="fake extraction",
                ),
            ],
            source_refs=[],
            assumptions=[],
            readiness="partial",
        ),
        readiness="partial",
        assumptions=[],
        warnings=[],
        model_provider="fake",
        model_name="stub",
    )
    gateway = FakeModelGateway(result=fake_output)
    executor = SkillExecutor(registry, gateway)
    context_service = ContextService(uow_factory)
    return BrainstormTurnService(uow_factory, executor, context_service)


# ── Phase 10B1-C：User Story Services ──


def get_story_generation_service(
    uow_factory: Annotated[Any, Depends(get_uow_factory)],
) -> Any:
    """构造 StoryGenerationService——10B1-C 生成准备度和 batch 生成。"""
    from reqpilot.ai.skills.executor import SkillExecutor
    from reqpilot.ai.skills.registry import create_default_registry
    from reqpilot.ai.skills.story_generation_schemas import (
        StoryCandidate,
        StoryGenerationOutput,
    )
    from reqpilot.application.services.story_generation_service import (
        StoryGenerationService,
    )
    from tests.fakes.model_gateway import FakeModelGateway

    registry = create_default_registry()
    fake_output = StoryGenerationOutput(
        batch_summary="fake batch",
        stories=[
            StoryCandidate(
                title="Fake Story",
                user_role="测试用户",
                goal="测试目标",
                business_value="测试价值",
                description="测试描述",
                acceptance_criteria=["验收标准 1"],
            )
        ],
        assumptions=[],
        warnings=[],
        model_provider="fake",
        model_name="stub",
    )
    gateway = FakeModelGateway(result=fake_output)
    executor = SkillExecutor(registry, gateway)
    return StoryGenerationService(uow_factory, executor)


def get_story_refinement_service(
    uow_factory: Annotated[Any, Depends(get_uow_factory)],
) -> Any:
    """构造 StoryRefinementService——10B1-C AI 调整、人工编辑、版本比较。"""
    from reqpilot.ai.skills.executor import SkillExecutor
    from reqpilot.ai.skills.registry import create_default_registry
    from reqpilot.ai.skills.story_refinement_schemas import (
        RefinementResult,
        StoryRefinementOutput,
    )
    from reqpilot.application.services.skill_run_service import SkillRunService
    from reqpilot.application.services.story_refinement_service import (
        StoryRefinementService,
    )
    from tests.fakes.model_gateway import FakeModelGateway

    registry = create_default_registry()
    fake_output = StoryRefinementOutput(
        new_candidate_version=RefinementResult(
            title="Fake Refined",
            user_role="测试用户",
            goal="测试目标",
            business_value="测试价值",
            description="调整后描述",
            acceptance_criteria=["验收标准 1"],
            change_summary="fake refinement",
        ),
        change_summary="fake refinement",
        assumptions=[],
        warnings=[],
        model_provider="fake",
        model_name="stub",
    )
    gateway = FakeModelGateway(result=fake_output)
    executor = SkillExecutor(registry, gateway)
    skill_run_service = SkillRunService(uow_factory, executor)
    return StoryRefinementService(uow_factory, executor, skill_run_service)


def get_story_lifecycle_service(
    uow_factory: Annotated[Any, Depends(get_uow_factory)],
) -> Any:
    """构造 StoryLifecycleService——10B1-C adopt、confirm、discard。"""
    from reqpilot.application.services.story_lifecycle_service import (
        StoryLifecycleService,
    )

    return StoryLifecycleService(uow_factory)


def get_work_order_grouping_service(
    uow_factory: Annotated[Any, Depends(get_uow_factory)],
) -> Any:
    """构造 WorkOrderGroupingService——10B1-E preview、confirm、snapshot。"""
    from reqpilot.application.services.work_order_grouping_service import (
        WorkOrderGroupingService,
    )

    return WorkOrderGroupingService(uow_factory)
