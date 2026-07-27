"""ExtractRequirementCandidatesService：编排 evidence 准备 + 模型提取 + candidate mapping。

P5-B3c 提交 2。
不持久化 Requirement、不修改 ReviewRun 状态、不进入 LangGraph。
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID, uuid4

from reqpilot.application.ai.candidate_mapping import RequirementCandidateCatalog
from reqpilot.application.ai.citation_mapping import CitationCatalog
from reqpilot.application.ai.prompts.requirement_extraction import (
    REQUIREMENT_EXTRACTION_PROMPT_VERSION,
    build_requirement_extraction_messages,
)
from reqpilot.application.ai.schemas import RequirementExtractionOutput
from reqpilot.application.ports.model_gateway import ModelGateway
from reqpilot.application.review.prepare_review_evidence_service import (
    PrepareReviewEvidenceInput,
    PrepareReviewEvidenceService,
)
from reqpilot.domain.evidence.entity import Evidence
from reqpilot.domain.modeling import ModelCallContext, ModelRole
from reqpilot.domain.retrieval.model_types import DegradationCode

_EMPTY_EVIDENCE_REASON = "未检索到可用于需求提取的证据。"


@dataclass(frozen=True, slots=True)
class ExtractRequirementCandidatesInput:
    """ExtractRequirementCandidatesService 输入——只允许 project_id + review_run_id。"""

    project_id: UUID
    review_run_id: UUID

    def __post_init__(self) -> None:
        if not isinstance(self.project_id, UUID):
            raise ValueError("project_id 必须为 UUID")
        if not isinstance(self.review_run_id, UUID):
            raise ValueError("review_run_id 必须为 UUID")


@dataclass(frozen=True, slots=True)
class ExtractionResult:
    """ExtractRequirementCandidatesService 输出。

    candidate_catalog 是唯一业务结果载体。
    不暴露 raw model_output、ScoredChunk、score 或 Requirement entity。
    """

    candidate_catalog: RequirementCandidateCatalog
    canonical_evidence: tuple[Evidence, ...]
    citation_catalog: CitationCatalog
    degradations: tuple[DegradationCode, ...]
    selected_document_version_ids: tuple[UUID, ...]


class ExtractRequirementCandidatesService:
    """编排 evidence 准备 → Prompt 构建 → ModelGateway 调用 → candidate mapping。

    执行顺序：
    1. PrepareReviewEvidenceService（含 Evidence 持久化 + commit）
    2. Prompt Builder（纯函数，无外部调用）
    3. ModelGateway.generate_structured()（所有 DB 事务外）
    4. RequirementCandidateCatalog.from_output()

    P5-B3c 不持久化 Requirement/RequirementVersion，不修改 ReviewRun 状态。
    """

    def __init__(
        self,
        *,
        prepare_review_evidence_service: PrepareReviewEvidenceService,
        model_gateway: ModelGateway,
    ) -> None:
        self._prepare_evidence = prepare_review_evidence_service
        self._model_gateway = model_gateway

    def execute(self, input: ExtractRequirementCandidatesInput) -> ExtractionResult:
        # Step 1: prepare evidence（含 Evidence 持久化 + commit）
        prepared = self._prepare_evidence.execute(
            PrepareReviewEvidenceInput(
                project_id=input.project_id,
                review_run_id=input.review_run_id,
            )
        )

        # Step 2: 空 Evidence — 不调用 Prompt Builder，不调用模型
        if not prepared.canonical_evidence:
            return ExtractionResult(
                candidate_catalog=RequirementCandidateCatalog(
                    candidates=(),
                    project_id=input.project_id,
                    review_run_id=input.review_run_id,
                    evidence_sufficient=False,
                    insufficient_evidence_reason=_EMPTY_EVIDENCE_REASON,
                ),
                canonical_evidence=prepared.canonical_evidence,
                citation_catalog=prepared.citation_catalog,
                degradations=prepared.degradations,
                selected_document_version_ids=prepared.selected_document_version_ids,
            )

        # Step 3: build Prompt messages
        system_msg, user_msg = build_requirement_extraction_messages(
            review_goal=prepared.review_goal,
            prompt_items=prepared.citation_catalog.prompt_items,
        )

        # Step 4: build ModelCallContext
        context = ModelCallContext(
            trace_id=uuid4(),
            operation="requirement_extraction",
            prompt_version=REQUIREMENT_EXTRACTION_PROMPT_VERSION,
            project_id=input.project_id,
        )

        # Step 5: call ModelGateway（所有 DB 事务外）
        model_output = self._model_gateway.generate_structured(
            role=ModelRole.STANDARD,
            messages=(system_msg, user_msg),
            output_schema=RequirementExtractionOutput,
            context=context,
        )

        # Step 6: build CandidateCatalog
        candidate_catalog = RequirementCandidateCatalog.from_output(
            model_output, prepared.citation_catalog
        )

        return ExtractionResult(
            candidate_catalog=candidate_catalog,
            canonical_evidence=prepared.canonical_evidence,
            citation_catalog=prepared.citation_catalog,
            degradations=prepared.degradations,
            selected_document_version_ids=prepared.selected_document_version_ids,
        )
