"""P5-B3c ExtractRequirementCandidatesService 集成测试——真实 PostgreSQL + Qdrant。

使用 Fake ModelGateway + 确定性 fake embedding/rewrite/rerank。
不调用真实模型或外部网络。
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterator
from uuid import UUID, uuid4

import pytest
from alembic.config import Config as AlembicConfig
from qdrant_client import QdrantClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from reqpilot.application.ai.schemas import (
    RequirementCandidateSchema,
    RequirementExtractionOutput,
    RequirementType,
)
from reqpilot.application.retrieval.evidence_selector import (
    EvidenceSelector,
)
from reqpilot.application.retrieval.orchestrated_retrieval_service import (
    OrchestratedRetrievalService,
)
from reqpilot.application.retrieval.query_rewriter import QueryRewriter
from reqpilot.application.retrieval.rerank_service import RerankService
from reqpilot.application.retrieval.retrieval_service import RetrievalService
from reqpilot.application.review.extract_requirement_candidates_service import (
    ExtractRequirementCandidatesInput,
    ExtractRequirementCandidatesService,
)
from reqpilot.application.review.prepare_review_evidence_service import (
    PrepareReviewEvidenceService,
)
from reqpilot.domain.document_versions.entity import DocumentVersion
from reqpilot.domain.documents.entity import Document
from reqpilot.domain.enums import DocumentType, SourceKind
from reqpilot.domain.errors import ModelTransientError
from reqpilot.domain.evidence.entity import Evidence
from reqpilot.domain.modeling import ModelCallContext, ModelMessage, ModelRole
from reqpilot.domain.projects.entity import Project
from reqpilot.domain.reviews.entity import ReviewRun, ReviewRunSource
from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from reqpilot.infrastructure.retrieval.lexical_sparse_encoder import LexicalSparseEncoder
from reqpilot.infrastructure.vector.qdrant_chunk_index import QdrantChunkIndex

QDRANT_URL = "http://localhost:6333"
VECTOR_SIZE = 4
RRF_K = 60
CANDIDATE_MULTIPLIER = 3
MAX_CANDIDATE_LIMIT = 100

SAMPLE_CHUNK_TEXT_A1 = "系统必须支持用户通过邮箱和密码进行登录。登录失败三次后锁定账户30分钟。"
SAMPLE_CHUNK_TEXT_A2 = "密码策略：最小长度8字符，包含大小写字母和数字，有效期90天。"
SAMPLE_CHUNK_TEXT_A3 = "系统应记录所有用户操作日志，包括登录、查询、修改和删除操作。"
SAMPLE_CHUNK_TEXT_B1 = "系统应支持多语言界面，默认中文，可切换英文。"


# ------------------------------------------------------------------ #
# Deterministic fake embedding
# ------------------------------------------------------------------ #


class _DetEmbed:
    """SHA-256 确定性 dense embedding。"""

    def __init__(self, dim: int = VECTOR_SIZE):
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


# ------------------------------------------------------------------ #
# Fake Query Rewrite Gateway
# ------------------------------------------------------------------ #


class _NoopRewriter:
    """No-op Query Rewriter——直接返回原 query。"""

    def rewrite_query(self, text: str) -> str:
        return text


# ------------------------------------------------------------------ #
# Fake Rerank Gateway
# ------------------------------------------------------------------ #


class _PassthroughReranker:
    """Passthrough rerank——保持原 RRF 分数不变。"""

    def rerank(self, query: str, documents: list[str]) -> list:
        from reqpilot.domain.retrieval.model_types import RerankScore

        return [RerankScore(index=i, relevance_score=1.0) for i in range(len(documents))]


# ------------------------------------------------------------------ #
# Fake ModelGateway
# ------------------------------------------------------------------ #


class _FakeModelGateway:
    """Fake ModelGateway——返回 RequirementExtractionOutput，记录调用。"""

    def __init__(
        self,
        result: object | None = None,
        error: Exception | None = None,
    ) -> None:
        self._result = result
        self._error = error
        self.calls: list[dict[str, object]] = []

    def generate_structured(
        self,
        *,
        role: ModelRole,
        messages: tuple[ModelMessage, ...],
        output_schema: type,
        context: ModelCallContext,
    ):
        self.calls.append(
            {
                "role": role,
                "messages": list(messages),
                "output_schema": output_schema,
                "context": context,
            }
        )
        if self._error is not None:
            raise self._error
        if self._result is not None:
            return self._result
        raise RuntimeError("FakeModelGateway 未配置 result")


# ------------------------------------------------------------------ #
# Qdrant fixtures
# ------------------------------------------------------------------ #


@pytest.fixture
def qdrant_client() -> Iterator[QdrantClient]:
    client = QdrantClient(url=QDRANT_URL)
    try:
        yield client
    finally:
        client.close()


@pytest.fixture
def collection_name(qdrant_client: QdrantClient) -> Iterator[str]:
    name = f"reqpilot_test_{uuid4().hex[:8]}"
    try:
        yield name
    finally:
        if qdrant_client.collection_exists(name):
            qdrant_client.delete_collection(name)


# guard default collection
DEFAULT_COL = "reqpilot_chunks"


@pytest.fixture(autouse=True)
def _guard_default_collection(qdrant_client: QdrantClient) -> Iterator[None]:
    existed = qdrant_client.collection_exists(DEFAULT_COL)
    count_before = qdrant_client.count(DEFAULT_COL, exact=True).count if existed else None
    yield
    exists_after = qdrant_client.collection_exists(DEFAULT_COL)
    if existed:
        assert exists_after
        count_after = qdrant_client.count(DEFAULT_COL, exact=True).count
        assert count_after == count_before
    else:
        assert not exists_after


# ------------------------------------------------------------------ #
# PG fixtures
# ------------------------------------------------------------------ #


@pytest.fixture
def _pg_session_factory(isolated_database_url: str) -> Iterator[sessionmaker[Session]]:
    cfg = AlembicConfig("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", isolated_database_url)
    command.upgrade(cfg, "head")
    engine = create_engine(isolated_database_url, future=True)
    factory = sessionmaker(bind=engine, class_=Session, future=True)
    try:
        yield factory
    finally:
        engine.dispose()


@pytest.fixture
def uow_factory(
    _pg_session_factory: sessionmaker[Session],
) -> Callable[[], SqlAlchemyUnitOfWork]:
    return lambda: SqlAlchemyUnitOfWork(_pg_session_factory)


# ------------------------------------------------------------------ #
# Build retrieval pipeline
# ------------------------------------------------------------------ #


def _build_orchestrated(
    chunk_index: QdrantChunkIndex,
) -> OrchestratedRetrievalService:
    embedding = _DetEmbed(dim=VECTOR_SIZE)
    sparse_encoder = LexicalSparseEncoder()
    retrieval_svc = RetrievalService(
        embedding_gateway=embedding,
        sparse_encoder=sparse_encoder,
        retrieval_index=chunk_index,
        candidate_multiplier=CANDIDATE_MULTIPLIER,
        max_candidate_limit=MAX_CANDIDATE_LIMIT,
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


# ------------------------------------------------------------------ #
# Test data helpers
# ------------------------------------------------------------------ #


def _create_project(uow: SqlAlchemyUnitOfWork, name: str) -> Project:
    p = Project(name=name)
    uow.projects.create(p)
    uow.commit()
    return p


def _create_document_version(
    uow: SqlAlchemyUnitOfWork,
    project_id: UUID,
    title: str,
) -> DocumentVersion:
    doc = Document(project_id=project_id, title=title)
    uow.documents.create(doc)
    uow.commit()
    dv = DocumentVersion(
        project_id=project_id,
        document_id=doc.id,
        document_type=DocumentType.TXT,
        source_kind=SourceKind.FILE,
        version_number=1,
        filename=f"{title}.txt",
    )
    uow.document_versions.create(dv)
    uow.commit()
    return dv


def _create_review_run(
    uow: SqlAlchemyUnitOfWork,
    project_id: UUID,
    sources: list[ReviewRunSource],
    review_goal: str | None = None,
) -> ReviewRun:
    run = ReviewRun(project_id=project_id, review_goal=review_goal)
    # Ensure sources use the run's id
    for s in sources:
        object.__setattr__(s, "review_run_id", run.id)
    uow.review_runs.create(run, sources)
    uow.commit()
    return run


def _ingest_chunks(
    chunk_index: QdrantChunkIndex,
    dv: DocumentVersion,
    text: str,
) -> None:
    """直接向 Qdrant 写入一个 chunk——模拟已摄入的文档版本。"""
    chunk_id = uuid4()
    chunk_data = {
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
    chunk_index.upsert_chunks(
        chunks=[_ChunkAdapter(chunk_data)],
        vectors=[dense_vec],
    )
    chunk_index.upsert_sparse_vectors(
        chunk_ids=[chunk_id],
        vectors=[sparse_vec],
    )


class _ChunkAdapter:
    """适配 QdrantChunkIndex.upsert_chunks 所需的 Chunk 接口。"""

    def __init__(self, data: dict):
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


# ------------------------------------------------------------------ #
# Model output factory
# ------------------------------------------------------------------ #


def _model_output(
    citation_ids: list[str] | None = None,
) -> RequirementExtractionOutput:
    return RequirementExtractionOutput(
        candidates=[
            RequirementCandidateSchema(
                title="测试需求",
                requirement_type=RequirementType.FUNCTIONAL,
                citation_ids=citation_ids or ["E1"],
            )
        ],
        evidence_sufficient=True,
    )


# ------------------------------------------------------------------ #
# Tests
# ------------------------------------------------------------------ #


class TestScopeIsolation:
    def test_selected_scope_and_evidence_project_isolation(
        self,
        uow_factory: Callable[[], SqlAlchemyUnitOfWork],
        qdrant_client: QdrantClient,
        collection_name: str,
    ) -> None:
        chunk_index = QdrantChunkIndex(
            client=qdrant_client,
            collection_name=collection_name,
            vector_size=VECTOR_SIZE,
        )
        orchestrated = _build_orchestrated(chunk_index)
        fake_gw = _FakeModelGateway(result=_model_output(["E1"]))

        # setup project A with A1, A2 (selected) and A3 (not selected)
        with uow_factory() as uow:
            proj_a = _create_project(uow, "proj-a")
            dv_a1 = _create_document_version(uow, proj_a.id, "doc-a1")
            dv_a2 = _create_document_version(uow, proj_a.id, "doc-a2")
            dv_a3 = _create_document_version(uow, proj_a.id, "doc-a3")
        _ingest_chunks(chunk_index, dv_a1, SAMPLE_CHUNK_TEXT_A1)
        _ingest_chunks(chunk_index, dv_a2, SAMPLE_CHUNK_TEXT_A2)
        _ingest_chunks(chunk_index, dv_a3, SAMPLE_CHUNK_TEXT_A3)

        # setup project B with B1 (different project)
        with uow_factory() as uow:
            proj_b = _create_project(uow, "proj-b")
            dv_b1 = _create_document_version(uow, proj_b.id, "doc-b1")
        _ingest_chunks(chunk_index, dv_b1, SAMPLE_CHUNK_TEXT_B1)

        # create ReviewRun A with sources A1, A2
        sources = [
            ReviewRunSource(
                project_id=proj_a.id,
                review_run_id=uuid4(),
                document_id=dv_a1.document_id,
                document_version_id=dv_a1.id,
                ordinal=0,
            ),
            ReviewRunSource(
                project_id=proj_a.id,
                review_run_id=uuid4(),
                document_id=dv_a2.document_id,
                document_version_id=dv_a2.id,
                ordinal=1,
            ),
        ]
        with uow_factory() as uow:
            run = _create_review_run(uow, proj_a.id, sources, review_goal="分析需求")
            rid = run.id

        uow_factory_fn = uow_factory
        prepare_svc = PrepareReviewEvidenceService(
            uow_factory=uow_factory_fn,
            orchestrated_retrieval_service=orchestrated,
        )
        extract_svc = ExtractRequirementCandidatesService(
            prepare_review_evidence_service=prepare_svc,
            model_gateway=fake_gw,
        )

        result = extract_svc.execute(
            ExtractRequirementCandidatesInput(project_id=proj_a.id, review_run_id=rid)
        )

        # selected_document_version_ids
        assert result.selected_document_version_ids == (dv_a1.id, dv_a2.id)

        # canonical Evidence non-empty
        assert len(result.canonical_evidence) > 0

        # all Evidence belong to project A and A1/A2 only
        version_ids = {dv_a1.id, dv_a2.id}
        for ev in result.canonical_evidence:
            assert ev.project_id == proj_a.id
            assert ev.document_version_id in version_ids
            assert ev.document_version_id != dv_a3.id
            assert ev.project_id != proj_b.id
            assert ev.document_version_id != dv_b1.id

        # DB list_by_review_run same constraint
        with uow_factory() as uow:
            db_ev = uow.evidence.list_by_review_run(proj_a.id, rid)
        assert len(db_ev) == len(result.canonical_evidence)
        for ev in db_ev:
            assert ev.project_id == proj_a.id
            assert ev.document_version_id in version_ids

    def test_second_execution_same_evidence_ids(
        self,
        uow_factory: Callable[[], SqlAlchemyUnitOfWork],
        qdrant_client: QdrantClient,
        collection_name: str,
    ) -> None:
        chunk_index = QdrantChunkIndex(
            client=qdrant_client,
            collection_name=collection_name,
            vector_size=VECTOR_SIZE,
        )
        orchestrated = _build_orchestrated(chunk_index)
        fake_gw = _FakeModelGateway(result=_model_output(["E1"]))

        with uow_factory() as uow:
            proj_a = _create_project(uow, "proj-a-retry")
            dv = _create_document_version(uow, proj_a.id, "doc-retry")
        _ingest_chunks(chunk_index, dv, SAMPLE_CHUNK_TEXT_A1)

        sources = [
            ReviewRunSource(
                project_id=proj_a.id,
                review_run_id=uuid4(),  # will be overridden by _create_review_run
                document_id=dv.document_id,
                document_version_id=dv.id,
                ordinal=0,
            )
        ]
        with uow_factory() as uow:
            run = _create_review_run(uow, proj_a.id, sources, review_goal="分析")
        actual_rid = run.id

        uow_factory_fn = uow_factory
        prepare_svc = PrepareReviewEvidenceService(
            uow_factory=uow_factory_fn,
            orchestrated_retrieval_service=orchestrated,
        )
        extract_svc = ExtractRequirementCandidatesService(
            prepare_review_evidence_service=prepare_svc,
            model_gateway=fake_gw,
        )

        # first execution
        r1 = extract_svc.execute(
            ExtractRequirementCandidatesInput(project_id=proj_a.id, review_run_id=actual_rid)
        )
        assert len(r1.canonical_evidence) > 0
        first_ids = {ev.id for ev in r1.canonical_evidence}
        first_binding_ids = {b.evidence_id for b in r1.citation_catalog.bindings}

        # Evidence count from DB
        with uow_factory() as uow:
            db_count_1 = len(uow.evidence.list_by_review_run(proj_a.id, actual_rid))

        # second execution — same input
        r2 = extract_svc.execute(
            ExtractRequirementCandidatesInput(project_id=proj_a.id, review_run_id=actual_rid)
        )
        second_ids = {ev.id for ev in r2.canonical_evidence}
        second_binding_ids = {b.evidence_id for b in r2.citation_catalog.bindings}

        # IDs unchanged
        assert second_ids == first_ids
        assert second_binding_ids == first_binding_ids

        # DB row count unchanged
        with uow_factory() as uow:
            db_count_2 = len(uow.evidence.list_by_review_run(proj_a.id, actual_rid))
        assert db_count_2 == db_count_1

        # E handle stability
        assert len(r1.citation_catalog.bindings) == len(r2.citation_catalog.bindings)
        for b1, b2 in zip(r1.citation_catalog.bindings, r2.citation_catalog.bindings, strict=True):
            assert b1.handle == b2.handle
            assert b1.evidence_id == b2.evidence_id


class TestPromptSafety:
    def test_prompt_contains_no_internal_uuids(
        self,
        uow_factory: Callable[[], SqlAlchemyUnitOfWork],
        qdrant_client: QdrantClient,
        collection_name: str,
    ) -> None:
        chunk_index = QdrantChunkIndex(
            client=qdrant_client,
            collection_name=collection_name,
            vector_size=VECTOR_SIZE,
        )
        orchestrated = _build_orchestrated(chunk_index)
        fake_gw = _FakeModelGateway(result=_model_output(["E1"]))

        with uow_factory() as uow:
            proj = _create_project(uow, "proj-prompt")
            dv = _create_document_version(uow, proj.id, "doc-prompt")
        _ingest_chunks(chunk_index, dv, SAMPLE_CHUNK_TEXT_A1)

        rid = uuid4()
        sources = [
            ReviewRunSource(
                project_id=proj.id,
                review_run_id=rid,
                document_id=dv.document_id,
                document_version_id=dv.id,
                ordinal=0,
            )
        ]
        with uow_factory() as uow:
            run = _create_review_run(uow, proj.id, sources)

        uow_factory_fn = uow_factory
        prepare_svc = PrepareReviewEvidenceService(
            uow_factory=uow_factory_fn,
            orchestrated_retrieval_service=orchestrated,
        )
        extract_svc = ExtractRequirementCandidatesService(
            prepare_review_evidence_service=prepare_svc,
            model_gateway=fake_gw,
        )

        extract_svc.execute(
            ExtractRequirementCandidatesInput(project_id=proj.id, review_run_id=run.id)
        )

        assert len(fake_gw.calls) == 1
        msgs = fake_gw.calls[0]["messages"]
        user_content = msgs[1].content  # type: ignore[union-attr]

        # no internal UUIDs in user message
        for ev in extract_svc.execute(
            ExtractRequirementCandidatesInput(project_id=proj.id, review_run_id=run.id)
        ).canonical_evidence:
            assert str(ev.id) not in user_content
            assert str(ev.chunk_id) not in user_content
            assert str(ev.document_id) not in user_content
            assert str(ev.document_version_id) not in user_content

        # reference_snapshot not in prompt
        assert dv.filename not in user_content

    def test_reference_not_in_prompt(
        self,
        uow_factory: Callable[[], SqlAlchemyUnitOfWork],
        qdrant_client: QdrantClient,
        collection_name: str,
    ) -> None:
        chunk_index = QdrantChunkIndex(
            client=qdrant_client,
            collection_name=collection_name,
            vector_size=VECTOR_SIZE,
        )
        orchestrated = _build_orchestrated(chunk_index)
        fake_gw = _FakeModelGateway(result=_model_output(["E1"]))

        with uow_factory() as uow:
            proj = _create_project(uow, "proj-ref")
            dv = _create_document_version(uow, proj.id, "doc-ref")
        _ingest_chunks(chunk_index, dv, SAMPLE_CHUNK_TEXT_A1)

        rid = uuid4()
        sources = [
            ReviewRunSource(
                project_id=proj.id,
                review_run_id=rid,
                document_id=dv.document_id,
                document_version_id=dv.id,
                ordinal=0,
            )
        ]
        with uow_factory() as uow:
            run = _create_review_run(uow, proj.id, sources)

        uow_factory_fn = uow_factory
        prepare_svc = PrepareReviewEvidenceService(
            uow_factory=uow_factory_fn,
            orchestrated_retrieval_service=orchestrated,
        )
        extract_svc = ExtractRequirementCandidatesService(
            prepare_review_evidence_service=prepare_svc,
            model_gateway=fake_gw,
        )

        extract_svc.execute(
            ExtractRequirementCandidatesInput(project_id=proj.id, review_run_id=run.id)
        )

        msgs = fake_gw.calls[0]["messages"]
        user_content = msgs[1].content  # type: ignore[union-attr]
        # reference_snapshot 不在消息中
        for ev in extract_svc.execute(
            ExtractRequirementCandidatesInput(project_id=proj.id, review_run_id=run.id)
        ).canonical_evidence:
            assert ev.reference_snapshot not in user_content

    def test_fake_citation_maps_to_canonical_evidence(
        self,
        uow_factory: Callable[[], SqlAlchemyUnitOfWork],
        qdrant_client: QdrantClient,
        collection_name: str,
    ) -> None:
        chunk_index = QdrantChunkIndex(
            client=qdrant_client,
            collection_name=collection_name,
            vector_size=VECTOR_SIZE,
        )
        orchestrated = _build_orchestrated(chunk_index)
        fake_gw = _FakeModelGateway(result=_model_output(["E1"]))

        with uow_factory() as uow:
            proj = _create_project(uow, "proj-cite")
            dv = _create_document_version(uow, proj.id, "doc-cite")
        _ingest_chunks(chunk_index, dv, SAMPLE_CHUNK_TEXT_A1)

        rid = uuid4()
        sources = [
            ReviewRunSource(
                project_id=proj.id,
                review_run_id=rid,
                document_id=dv.document_id,
                document_version_id=dv.id,
                ordinal=0,
            )
        ]
        with uow_factory() as uow:
            run = _create_review_run(uow, proj.id, sources)

        uow_factory_fn = uow_factory
        prepare_svc = PrepareReviewEvidenceService(
            uow_factory=uow_factory_fn,
            orchestrated_retrieval_service=orchestrated,
        )
        extract_svc = ExtractRequirementCandidatesService(
            prepare_review_evidence_service=prepare_svc,
            model_gateway=fake_gw,
        )

        result = extract_svc.execute(
            ExtractRequirementCandidatesInput(project_id=proj.id, review_run_id=run.id)
        )

        # E1 citation maps to canonical Evidence.id
        assert len(result.citation_catalog.bindings) >= 1
        binding = result.citation_catalog.bindings[0]
        assert str(binding.handle) == "E1"
        assert binding.evidence_id == result.canonical_evidence[0].id

        # CandidateCatalog generated
        assert len(result.candidate_catalog.candidates) >= 1
        assert str(result.candidate_catalog.candidates[0].handle) == "R1"


class TestNoSideEffects:
    def test_no_requirement_persisted(
        self,
        uow_factory: Callable[[], SqlAlchemyUnitOfWork],
        qdrant_client: QdrantClient,
        collection_name: str,
    ) -> None:
        chunk_index = QdrantChunkIndex(
            client=qdrant_client,
            collection_name=collection_name,
            vector_size=VECTOR_SIZE,
        )
        orchestrated = _build_orchestrated(chunk_index)
        fake_gw = _FakeModelGateway(result=_model_output(["E1"]))

        with uow_factory() as uow:
            proj = _create_project(uow, "proj-noside")
            dv = _create_document_version(uow, proj.id, "doc-noside")
        _ingest_chunks(chunk_index, dv, SAMPLE_CHUNK_TEXT_A1)

        rid = uuid4()
        sources = [
            ReviewRunSource(
                project_id=proj.id,
                review_run_id=rid,
                document_id=dv.document_id,
                document_version_id=dv.id,
                ordinal=0,
            )
        ]
        with uow_factory() as uow:
            run = _create_review_run(uow, proj.id, sources)

        uow_factory_fn = uow_factory
        prepare_svc = PrepareReviewEvidenceService(
            uow_factory=uow_factory_fn,
            orchestrated_retrieval_service=orchestrated,
        )
        extract_svc = ExtractRequirementCandidatesService(
            prepare_review_evidence_service=prepare_svc,
            model_gateway=fake_gw,
        )

        extract_svc.execute(
            ExtractRequirementCandidatesInput(project_id=proj.id, review_run_id=run.id)
        )

        # No Requirement/RequirementVersion created
        with uow_factory() as uow:
            reqs = uow.requirements.list_by_project(proj.id)
        assert len(reqs) == 0

        # ReviewRun status unchanged (PENDING)
        with uow_factory() as uow:
            rerun = uow.review_runs.get_by_id(proj.id, run.id)
        assert rerun is not None
        assert rerun.status.value == "pending"


class TestModelFailure:
    def test_model_failure_evidence_kept(
        self,
        uow_factory: Callable[[], SqlAlchemyUnitOfWork],
        qdrant_client: QdrantClient,
        collection_name: str,
    ) -> None:
        chunk_index = QdrantChunkIndex(
            client=qdrant_client,
            collection_name=collection_name,
            vector_size=VECTOR_SIZE,
        )
        orchestrated = _build_orchestrated(chunk_index)
        fake_gw = _FakeModelGateway(error=ModelTransientError("transient"))

        with uow_factory() as uow:
            proj = _create_project(uow, "proj-fail")
            dv = _create_document_version(uow, proj.id, "doc-fail")
        _ingest_chunks(chunk_index, dv, SAMPLE_CHUNK_TEXT_A1)

        rid = uuid4()
        sources = [
            ReviewRunSource(
                project_id=proj.id,
                review_run_id=rid,
                document_id=dv.document_id,
                document_version_id=dv.id,
                ordinal=0,
            )
        ]
        with uow_factory() as uow:
            run = _create_review_run(uow, proj.id, sources)

        uow_factory_fn = uow_factory
        prepare_svc = PrepareReviewEvidenceService(
            uow_factory=uow_factory_fn,
            orchestrated_retrieval_service=orchestrated,
        )
        extract_svc = ExtractRequirementCandidatesService(
            prepare_review_evidence_service=prepare_svc,
            model_gateway=fake_gw,
        )

        with pytest.raises(ModelTransientError, match="transient"):
            extract_svc.execute(
                ExtractRequirementCandidatesInput(project_id=proj.id, review_run_id=run.id)
            )

        # Evidence persisted despite model failure
        with uow_factory() as uow:
            db_ev = uow.evidence.list_by_review_run(proj.id, run.id)
        assert len(db_ev) > 0

    def test_model_failure_retry_no_duplicate_evidence(
        self,
        uow_factory: Callable[[], SqlAlchemyUnitOfWork],
        qdrant_client: QdrantClient,
        collection_name: str,
    ) -> None:
        chunk_index = QdrantChunkIndex(
            client=qdrant_client,
            collection_name=collection_name,
            vector_size=VECTOR_SIZE,
        )
        orchestrated = _build_orchestrated(chunk_index)

        # first: failing model
        failing_gw = _FakeModelGateway(error=ModelTransientError("transient"))

        with uow_factory() as uow:
            proj = _create_project(uow, "proj-retry2")
            dv = _create_document_version(uow, proj.id, "doc-retry2")
        _ingest_chunks(chunk_index, dv, SAMPLE_CHUNK_TEXT_A1)

        rid = uuid4()
        sources = [
            ReviewRunSource(
                project_id=proj.id,
                review_run_id=rid,
                document_id=dv.document_id,
                document_version_id=dv.id,
                ordinal=0,
            )
        ]
        with uow_factory() as uow:
            run = _create_review_run(uow, proj.id, sources)

        uow_factory_fn = uow_factory

        # first attempt — model fails, Evidence persisted
        prepare_svc_1 = PrepareReviewEvidenceService(
            uow_factory=uow_factory_fn,
            orchestrated_retrieval_service=orchestrated,
        )
        extract_svc_1 = ExtractRequirementCandidatesService(
            prepare_review_evidence_service=prepare_svc_1,
            model_gateway=failing_gw,
        )

        with pytest.raises(ModelTransientError):
            extract_svc_1.execute(
                ExtractRequirementCandidatesInput(project_id=proj.id, review_run_id=run.id)
            )

        with uow_factory() as uow:
            db_count_after_fail = len(uow.evidence.list_by_review_run(proj.id, run.id))
        assert db_count_after_fail > 0

        # second attempt — model succeeds, Evidence reused
        success_gw = _FakeModelGateway(result=_model_output(["E1"]))
        prepare_svc_2 = PrepareReviewEvidenceService(
            uow_factory=uow_factory_fn,
            orchestrated_retrieval_service=orchestrated,
        )
        extract_svc_2 = ExtractRequirementCandidatesService(
            prepare_review_evidence_service=prepare_svc_2,
            model_gateway=success_gw,
        )

        result = extract_svc_2.execute(
            ExtractRequirementCandidatesInput(project_id=proj.id, review_run_id=run.id)
        )

        with uow_factory() as uow:
            db_count_after_success = len(uow.evidence.list_by_review_run(proj.id, run.id))

        # no duplicate evidence rows
        assert db_count_after_success == db_count_after_fail
        # canonical IDs match DB IDs
        for ev in result.canonical_evidence:
            with uow_factory() as uow:
                fetched = uow.evidence.get_by_id(proj.id, ev.id)
            assert fetched is not None
            assert fetched.id == ev.id


class TestReferenceSnapshot:
    def test_reference_equals_build_evidence_reference(
        self,
        uow_factory: Callable[[], SqlAlchemyUnitOfWork],
        qdrant_client: QdrantClient,
        collection_name: str,
    ) -> None:
        chunk_index = QdrantChunkIndex(
            client=qdrant_client,
            collection_name=collection_name,
            vector_size=VECTOR_SIZE,
        )
        orchestrated = _build_orchestrated(chunk_index)
        fake_gw = _FakeModelGateway(result=_model_output(["E1"]))

        with uow_factory() as uow:
            proj = _create_project(uow, "proj-refsnap")
            dv = _create_document_version(uow, proj.id, "doc-refsnap")
        _ingest_chunks(chunk_index, dv, SAMPLE_CHUNK_TEXT_A1)

        rid = uuid4()
        sources = [
            ReviewRunSource(
                project_id=proj.id,
                review_run_id=rid,
                document_id=dv.document_id,
                document_version_id=dv.id,
                ordinal=0,
            )
        ]
        with uow_factory() as uow:
            run = _create_review_run(uow, proj.id, sources)

        uow_factory_fn = uow_factory
        prepare_svc = PrepareReviewEvidenceService(
            uow_factory=uow_factory_fn,
            orchestrated_retrieval_service=orchestrated,
        )
        extract_svc = ExtractRequirementCandidatesService(
            prepare_review_evidence_service=prepare_svc,
            model_gateway=fake_gw,
        )

        result = extract_svc.execute(
            ExtractRequirementCandidatesInput(project_id=proj.id, review_run_id=run.id)
        )

        for ev in result.canonical_evidence:
            with uow_factory() as uow:
                db_ev = uow.evidence.get_by_id(proj.id, ev.id)
            assert db_ev is not None
            assert db_ev.reference_snapshot == ev.reference_snapshot


class TestEmptyRetrieval:
    def test_empty_retrieval_no_model_call(
        self,
        uow_factory: Callable[[], SqlAlchemyUnitOfWork],
        qdrant_client: QdrantClient,
        collection_name: str,
    ) -> None:
        chunk_index = QdrantChunkIndex(
            client=qdrant_client,
            collection_name=collection_name,
            vector_size=VECTOR_SIZE,
        )
        chunk_index.ensure_collection()
        orchestrated = _build_orchestrated(chunk_index)
        fake_gw = _FakeModelGateway(result=_model_output(["E1"]))

        with uow_factory() as uow:
            proj = _create_project(uow, "proj-empty")
            dv = _create_document_version(uow, proj.id, "doc-empty")
        # Do NOT ingest any chunks — retrieval will be empty

        rid = uuid4()
        sources = [
            ReviewRunSource(
                project_id=proj.id,
                review_run_id=rid,
                document_id=dv.document_id,
                document_version_id=dv.id,
                ordinal=0,
            )
        ]
        with uow_factory() as uow:
            run = _create_review_run(uow, proj.id, sources)

        uow_factory_fn = uow_factory
        prepare_svc = PrepareReviewEvidenceService(
            uow_factory=uow_factory_fn,
            orchestrated_retrieval_service=orchestrated,
        )
        extract_svc = ExtractRequirementCandidatesService(
            prepare_review_evidence_service=prepare_svc,
            model_gateway=fake_gw,
        )

        result = extract_svc.execute(
            ExtractRequirementCandidatesInput(project_id=proj.id, review_run_id=run.id)
        )

        # empty evidence
        assert result.canonical_evidence == ()
        assert len(result.citation_catalog.bindings) == 0

        # no model call
        assert len(fake_gw.calls) == 0

        # insufficient result
        assert result.candidate_catalog.evidence_sufficient is False
        assert result.candidate_catalog.candidates == ()
        assert result.candidate_catalog.insufficient_evidence_reason is not None
        assert len(result.candidate_catalog.insufficient_evidence_reason.strip()) > 0

        # reason doesn't contain chunk text or UUIDs
        reason = result.candidate_catalog.insufficient_evidence_reason
        assert SAMPLE_CHUNK_TEXT_A1[:10] not in reason
        assert str(dv.id) not in reason
        assert str(proj.id) not in reason


class TestEvidenceWriteTransactionRollback:
    """真实 PostgreSQL 写事务失败时原子回滚——真实 EvidenceRepository.create_many
    执行后抛错，UoW rollback，数据库零 Evidence。"""

    def test_evidence_write_transaction_rollback(
        self,
        uow_factory: Callable[[], SqlAlchemyUnitOfWork],
        qdrant_client: QdrantClient,
        collection_name: str,
    ) -> None:
        from collections.abc import Sequence

        from reqpilot.infrastructure.database.repositories.evidence_repository import (
            SqlAlchemyEvidenceRepository,
        )

        chunk_index = QdrantChunkIndex(
            client=qdrant_client,
            collection_name=collection_name,
            vector_size=VECTOR_SIZE,
        )
        orchestrated = _build_orchestrated(chunk_index)
        fake_gw = _FakeModelGateway(result=_model_output(["E1"]))

        # setup data
        with uow_factory() as uow:
            proj = _create_project(uow, "proj-rollback")
            dv1 = _create_document_version(uow, proj.id, "doc-rb1")
            dv2 = _create_document_version(uow, proj.id, "doc-rb2")
        _ingest_chunks(chunk_index, dv1, SAMPLE_CHUNK_TEXT_A1)
        _ingest_chunks(chunk_index, dv2, SAMPLE_CHUNK_TEXT_A2)

        sources = [
            ReviewRunSource(
                project_id=proj.id,
                review_run_id=uuid4(),
                document_id=dv1.document_id,
                document_version_id=dv1.id,
                ordinal=0,
            ),
            ReviewRunSource(
                project_id=proj.id,
                review_run_id=uuid4(),
                document_id=dv2.document_id,
                document_version_id=dv2.id,
                ordinal=1,
            ),
        ]
        with uow_factory() as uow:
            run = _create_review_run(uow, proj.id, sources)

        class _EvidenceRepoRaiseAfterCreate:
            """包装真实 EvidenceRepository：create_many 调用真实实现后抛异常。"""

            def __init__(self, real: SqlAlchemyEvidenceRepository | None = None) -> None:
                self._real = real
                self.create_many_called = False
                self.inserted_batch_size = 0
                self.raised_after_real_create = False

            def create_many(self, evidence_list: Sequence[Evidence]) -> list[Evidence]:
                assert self._real is not None, "wrapper not wired to real repo"
                self.create_many_called = True
                # 先调用真实 repository（在同一 Session 中执行真实 INSERT）
                result = self._real.create_many(evidence_list)
                self.inserted_batch_size = len(result)
                # 然后抛异常触发回滚
                self.raised_after_real_create = True
                raise RuntimeError("simulated post-write failure")

        # UoW wrapper：包装真实 UoW，在 __enter__ 之后替换 evidence repo
        base_uow_factory = uow_factory
        wrapper = _EvidenceRepoRaiseAfterCreate(None)  # type: ignore[arg-type]
        _orig_enter = SqlAlchemyUnitOfWork.__enter__

        def _patched_enter(self_: SqlAlchemyUnitOfWork) -> SqlAlchemyUnitOfWork:
            result = _orig_enter(self_)
            # 替换 evidence repo 为会抛异常的 wrapper
            real_ev = self_.evidence  # __enter__ 后已可用
            wrapper._real = real_ev
            object.__setattr__(self_, "_evidence", wrapper)
            return result

        SqlAlchemyUnitOfWork.__enter__ = _patched_enter  # type: ignore[method-assign]
        try:
            prepare_svc = PrepareReviewEvidenceService(
                uow_factory=base_uow_factory,
                orchestrated_retrieval_service=orchestrated,
            )
            extract_svc = ExtractRequirementCandidatesService(
                prepare_review_evidence_service=prepare_svc,
                model_gateway=fake_gw,
            )

            # Execute — expected to raise (write UoW will fail on create_many)
            with pytest.raises(RuntimeError, match="simulated post-write failure"):
                extract_svc.execute(
                    ExtractRequirementCandidatesInput(project_id=proj.id, review_run_id=run.id)
                )
        finally:
            SqlAlchemyUnitOfWork.__enter__ = _orig_enter  # type: ignore[method-assign]

        # Verify the wrapper observed the real create_many before raising
        assert wrapper.create_many_called is True
        assert wrapper.inserted_batch_size >= 2
        assert wrapper.raised_after_real_create is True

        # Zero Evidence in database after rollback
        with uow_factory() as verify_uow:
            db_evidence = verify_uow.evidence.list_by_review_run(proj.id, run.id)
        assert len(db_evidence) == 0

        # ModelGateway not called
        assert len(fake_gw.calls) == 0

        # ReviewRun status unchanged
        with uow_factory() as verify_uow:
            rerun = verify_uow.review_runs.get_by_id(proj.id, run.id)
        assert rerun is not None
        assert rerun.status.value == "pending"

        # No Requirement created
        with uow_factory() as verify_uow:
            reqs = verify_uow.requirements.list_by_project(proj.id)
        assert len(reqs) == 0
