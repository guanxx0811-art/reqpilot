"""PrepareReviewEvidenceService：加载 ReviewRun source、检索、持久化 Evidence、构造
CitationCatalog。

P5-B3c 提交 1。
不调用 ModelGateway、不持久化 Requirement、不修改 ReviewRun 状态。
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from reqpilot.application.ai.citation_mapping import CitationCatalog
from reqpilot.application.ai.prompts.requirement_extraction import (
    DEFAULT_REQUIREMENT_EXTRACTION_GOAL,
)
from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.application.retrieval.evidence_selector import build_evidence_reference
from reqpilot.application.retrieval.orchestrated_retrieval_service import (
    OrchestratedRetrievalService,
)
from reqpilot.domain.errors import NotFoundError, ValidationError
from reqpilot.domain.evidence.entity import Evidence
from reqpilot.domain.retrieval.entity import RetrievalQuery, ScoredChunk
from reqpilot.domain.retrieval.model_types import DegradationCode
from reqpilot.domain.reviews.entity import ReviewRun, ReviewRunSource


@dataclass(frozen=True, slots=True)
class PrepareReviewEvidenceInput:
    """PrepareReviewEvidenceService 输入——只允许 project_id + review_run_id。

    不允许调用者提供 query_text、document_version_ids、retrieval_limit 或模型参数。
    """

    project_id: UUID
    review_run_id: UUID

    def __post_init__(self) -> None:
        if not isinstance(self.project_id, UUID):
            raise ValueError("project_id 必须为 UUID")
        if not isinstance(self.review_run_id, UUID):
            raise ValueError("review_run_id 必须为 UUID")


@dataclass(frozen=True, slots=True)
class PreparedEvidence:
    """PrepareReviewEvidenceService 输出——包含规范化 Evidence、CitationCatalog 和可观察性信息。

    prompt_citations 通过 citation_catalog.prompt_items 获取，不重复返回。
    retrieval_empty 由 len(canonical_evidence) == 0 推导。
    """

    canonical_evidence: tuple[Evidence, ...]
    citation_catalog: CitationCatalog
    degradations: tuple[DegradationCode, ...]
    selected_document_version_ids: tuple[UUID, ...]
    review_goal: str | None


class PrepareReviewEvidenceService:
    """加载 ReviewRun source → scope 映射 → orchestrated retrieval → Evidence
    持久化 → CitationCatalog。

    事务边界：
    - 读事务（加载 ReviewRun + Source）→ 关闭
    - 事务外 Qdrant retrieval
    - 写事务（Evidence create_many + commit）→ 关闭
    - 事务外 CitationCatalog 构造

    P5-B3c 只保证 scope isolation，不保证 source coverage 或 index readiness。
    """

    def __init__(
        self,
        *,
        uow_factory: Callable[[], UnitOfWork],
        orchestrated_retrieval_service: OrchestratedRetrievalService,
    ) -> None:
        self._uow_factory = uow_factory
        self._orchestrated_retrieval = orchestrated_retrieval_service

    def execute(self, input: PrepareReviewEvidenceInput) -> PreparedEvidence:
        # ── 读事务：加载 ReviewRun + Source ──
        with self._uow_factory() as uow:
            run = uow.review_runs.get_by_id(input.project_id, input.review_run_id)
            if run is None:
                raise NotFoundError(
                    f"ReviewRun {input.review_run_id} 不存在（project={input.project_id}）"
                )

            sources = uow.review_runs.list_sources(input.project_id, input.review_run_id)
            # 不 commit——只读事务，__exit__ 自动 rollback

        # ── source 验证 ──
        self._validate_sources(sources, input)

        # ── scope 构造 ──
        document_version_ids = tuple(src.document_version_id for src in sources)

        # ── query 构造 ──
        resolved_query_text = (
            run.review_goal if run.review_goal is not None else DEFAULT_REQUIREMENT_EXTRACTION_GOAL
        )
        query = RetrievalQuery(
            project_id=input.project_id,
            text=resolved_query_text,
            document_version_ids=document_version_ids,
        )

        # ── 事务外 retrieval ──
        retrieval_result = self._orchestrated_retrieval.search(query)

        # ── 空 retrieval shortcut ──
        if not retrieval_result.evidence:
            return PreparedEvidence(
                canonical_evidence=(),
                citation_catalog=CitationCatalog.from_evidence_list(
                    [], input.project_id, input.review_run_id
                ),
                degradations=retrieval_result.degradations,
                selected_document_version_ids=document_version_ids,
                review_goal=run.review_goal,
            )

        # ── 映射 ScoredChunk → Evidence ──
        mapped_evidence = [
            self._chunk_to_evidence(chunk_candidate.chunk, run)
            for chunk_candidate in retrieval_result.evidence
        ]

        # ── 写事务：持久化 + 规范化 ──
        with self._uow_factory() as uow:
            persisted = uow.evidence.create_many(mapped_evidence)

            # canonicalization：按原始 selection 顺序通过 chunk_id 重建
            canonical = self._canonicalize(mapped_evidence, persisted)
            uow.commit()

        # ── CitationCatalog ──
        citation_catalog = CitationCatalog.from_evidence_list(
            canonical, input.project_id, input.review_run_id
        )

        return PreparedEvidence(
            canonical_evidence=tuple(canonical),
            citation_catalog=citation_catalog,
            degradations=retrieval_result.degradations,
            selected_document_version_ids=document_version_ids,
            review_goal=run.review_goal,
        )

    # ------------------------------------------------------------------ #
    # 内部方法
    # ------------------------------------------------------------------ #

    @staticmethod
    def _validate_sources(
        sources: list[ReviewRunSource],
        input: PrepareReviewEvidenceInput,
    ) -> None:
        """显式校验 source 的 project_id、review_run_id、ordinal 和 version 唯一性。"""
        if not sources:
            raise ValidationError(f"ReviewRun {input.review_run_id} 没有关联的 source")

        seen_ordinals: set[int] = set()
        seen_versions: set[UUID] = set()
        prev_ordinal: int | None = None

        for src in sources:
            if src.project_id != input.project_id:
                raise ValidationError(
                    f"source project_id ({src.project_id}) 与 "
                    f"input.project_id ({input.project_id}) 不一致"
                )
            if src.review_run_id != input.review_run_id:
                raise ValidationError(
                    f"source review_run_id ({src.review_run_id}) 与 "
                    f"input.review_run_id ({input.review_run_id}) 不一致"
                )

            if src.ordinal in seen_ordinals:
                raise ValidationError(f"source ordinal 重复: {src.ordinal}")
            seen_ordinals.add(src.ordinal)

            if prev_ordinal is not None and src.ordinal <= prev_ordinal:
                raise ValidationError(f"source ordinal 非严格递增: {prev_ordinal} → {src.ordinal}")
            prev_ordinal = src.ordinal

            if src.document_version_id in seen_versions:
                raise ValidationError(f"source document_version_id 重复: {src.document_version_id}")
            seen_versions.add(src.document_version_id)

    @staticmethod
    def _chunk_to_evidence(
        chunk: ScoredChunk,
        run: ReviewRun,
    ) -> Evidence:
        """将 ScoredChunk 映射为不可变 Evidence 快照。

        reference_snapshot 由 build_evidence_reference(chunk) 确定性构造。
        score 不进入 Evidence。supports/refutes/context 不在此层表达。
        """
        return Evidence(
            project_id=run.project_id,
            review_run_id=run.id,
            document_id=chunk.document_id,
            document_version_id=chunk.document_version_id,
            chunk_id=chunk.chunk_id,
            chunk_index=chunk.chunk_index,
            text_snapshot=chunk.text,
            reference_snapshot=build_evidence_reference(chunk),
            source_type=chunk.source_type,
            page_number=chunk.page_number,
            slide_number=chunk.slide_number,
            sheet_name=chunk.sheet_name,
            cell_range=chunk.cell_range,
            heading_path=chunk.heading_path,
        )

    @staticmethod
    def _canonicalize(
        mapped: list[Evidence],
        persisted: list[Evidence],
    ) -> list[Evidence]:
        """按 mapped 顺序，通过 chunk_id 从 persisted 中取规范记录重建有序列表。

        - create_many 返回数据库规范 Evidence（含规范 id 和 created_at）。
        - 同一 (review_run_id, chunk_id) 冲突时返回数据库已有记录。
        - 缺失或重复 chunk_id → fail closed。
        """
        by_chunk_id: dict[UUID, Evidence] = {}
        for ev in persisted:
            if ev.chunk_id in by_chunk_id:
                raise RuntimeError(f"create_many 返回重复 chunk_id: {ev.chunk_id}")
            by_chunk_id[ev.chunk_id] = ev

        canonical: list[Evidence] = []
        for ev in mapped:
            persisted_ev = by_chunk_id.get(ev.chunk_id)
            if persisted_ev is None:
                raise RuntimeError(
                    f"create_many 返回记录缺少 chunk_id={ev.chunk_id}，无法完成规范化"
                )
            canonical.append(persisted_ev)

        return canonical
