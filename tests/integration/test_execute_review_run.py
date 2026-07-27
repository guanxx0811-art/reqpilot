"""P5-B3e ExecuteReviewRunService 集成测试——真实 PostgreSQL。

使用 fake/确定性的 B3c model gateway；不调用外部模型。
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from uuid import uuid4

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
from reqpilot.application.retrieval.evidence_selector import EvidenceSelector
from reqpilot.application.retrieval.orchestrated_retrieval_service import (
    OrchestratedRetrievalService,
)
from reqpilot.application.retrieval.query_rewriter import QueryRewriter
from reqpilot.application.retrieval.rerank_service import RerankService
from reqpilot.application.retrieval.retrieval_service import RetrievalService
from reqpilot.application.review.execute_review_run_service import (
    ExecuteReviewRunInput,
    ExecuteReviewRunService,
    ReviewExecutionLease,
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
from reqpilot.domain.document_versions.entity import DocumentVersion
from reqpilot.domain.documents.entity import Document
from reqpilot.domain.enums import DocumentType, ReviewRunStatus, SourceKind
from reqpilot.domain.errors import (
    IllegalStateTransitionError,
    ModelTransientError,
    StaleProcessingConflictError,
)
from reqpilot.domain.projects.entity import Project
from reqpilot.domain.reviews.entity import ReviewRun, ReviewRunSource
from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from reqpilot.infrastructure.retrieval.lexical_sparse_encoder import LexicalSparseEncoder
from reqpilot.infrastructure.vector.qdrant_chunk_index import QdrantChunkIndex

QDRANT_URL = "http://localhost:6333"
VECTOR_SIZE = 4
RRF_K = 60
_STALE = timedelta(minutes=5)

SAMPLE_TEXT = "系统必须支持用户通过邮箱和密码进行登录。登录失败三次后锁定账户30分钟。"


def _stale_before() -> datetime:
    return datetime.now(UTC) - _STALE


# ------------------------------------------------------------------ #
# Deterministic fake embedding
# ------------------------------------------------------------------ #


class _DetEmbed:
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
# Fake model/rewriter/reranker
# ------------------------------------------------------------------ #


class _NoopRewriter:
    def rewrite_query(self, text: str) -> str:
        return text


class _PassthroughReranker:
    def rerank(self, query: str, documents: list[str]) -> list:
        from reqpilot.domain.retrieval.model_types import RerankScore

        return [RerankScore(index=i, relevance_score=1.0) for i in range(len(documents))]


class _FakeModelGateway:
    """Fake ModelGateway——返回 RequirementExtractionOutput。"""

    def __init__(self, result=None, error=None):
        self._result = result
        self._error = error
        self.calls: list[dict] = []

    def generate_structured(self, *, role, messages, output_schema, context):
        self.calls.append({"role": role, "context": context})
        if self._error:
            raise self._error
        if self._result is not None:
            return self._result
        raise RuntimeError("FakeModelGateway 未配置 result")


def _model_output(citation_ids=None) -> RequirementExtractionOutput:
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
# Build services
# ------------------------------------------------------------------ #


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
    model_gateway,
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
        stale_timeout=_STALE,
    )


# ------------------------------------------------------------------ #
# Test data helpers
# ------------------------------------------------------------------ #


def _ingest_chunks(chunk_index: QdrantChunkIndex, dv: DocumentVersion, text: str) -> None:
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
    chunk_index.upsert_chunks(chunks=[_ChunkAdapter(chunk_data)], vectors=[dense_vec])
    chunk_index.upsert_sparse_vectors(chunk_ids=[chunk_id], vectors=[sparse_vec])


class _ChunkAdapter:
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
# Tests
# ------------------------------------------------------------------ #


class TestClaimExecuteFinalize:
    def test_claim_execute_finalize_awaiting(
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
        svc = _build_coordinator(uow_factory, orchestrated, fake_gw)

        rid = uuid4()
        with uow_factory() as uow:
            p = Project(name="p-norm")
            uow.projects.create(p)
            doc = Document(project_id=p.id, title="d")
            uow.documents.create(doc)
            dv = DocumentVersion(
                project_id=p.id,
                document_id=doc.id,
                document_type=DocumentType.TXT,
                source_kind=SourceKind.FILE,
                version_number=1,
                filename="f.txt",
            )
            uow.document_versions.create(dv)
            src = ReviewRunSource(
                project_id=p.id,
                review_run_id=rid,
                document_id=doc.id,
                document_version_id=dv.id,
                ordinal=0,
            )
            review_run = ReviewRun(project_id=p.id, id=rid, review_goal="分析需求")
            uow.review_runs.create(review_run, [src])
            uow.commit()
            pid = p.id

        _ingest_chunks(chunk_index, dv, SAMPLE_TEXT)

        lease = svc.claim(ExecuteReviewRunInput(project_id=pid, review_run_id=rid))
        result = svc.execute_claimed(lease)

        assert result.resulting_status == ReviewRunStatus.AWAITING_REVIEW
        assert len(result.extraction_result.canonical_evidence) > 0
        assert len(result.persistence_result.bindings) >= 1

        with uow_factory() as uow:
            run = uow.review_runs.get_by_id(pid, rid)
            assert run is not None
            assert run.status == ReviewRunStatus.AWAITING_REVIEW
            assert run.processing_token is None
            assert run.processing_started_at is None

    def test_insufficient_returns_awaiting_empty(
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
        svc = _build_coordinator(uow_factory, orchestrated, fake_gw)

        rid = uuid4()
        with uow_factory() as uow:
            p = Project(name="p-insuff")
            uow.projects.create(p)
            doc = Document(project_id=p.id, title="d")
            uow.documents.create(doc)
            dv = DocumentVersion(
                project_id=p.id,
                document_id=doc.id,
                document_type=DocumentType.TXT,
                source_kind=SourceKind.FILE,
                version_number=1,
                filename="f.txt",
            )
            uow.document_versions.create(dv)
            src = ReviewRunSource(
                project_id=p.id,
                review_run_id=rid,
                document_id=doc.id,
                document_version_id=dv.id,
                ordinal=0,
            )
            uow.review_runs.create(ReviewRun(project_id=p.id, id=rid), [src])
            uow.commit()
            pid = p.id

        # No chunks ingested — retrieval will be empty

        lease = svc.claim(ExecuteReviewRunInput(project_id=pid, review_run_id=rid))
        result = svc.execute_claimed(lease)

        assert result.resulting_status == ReviewRunStatus.AWAITING_REVIEW
        assert result.extraction_result.canonical_evidence == ()
        assert result.persistence_result.bindings == ()

    def test_evidence_and_requirement_counts(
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
        svc = _build_coordinator(uow_factory, orchestrated, fake_gw)

        rid = uuid4()
        with uow_factory() as uow:
            p = Project(name="p-counts")
            uow.projects.create(p)
            doc = Document(project_id=p.id, title="d")
            uow.documents.create(doc)
            dv = DocumentVersion(
                project_id=p.id,
                document_id=doc.id,
                document_type=DocumentType.TXT,
                source_kind=SourceKind.FILE,
                version_number=1,
                filename="f.txt",
            )
            uow.document_versions.create(dv)
            src = ReviewRunSource(
                project_id=p.id,
                review_run_id=rid,
                document_id=doc.id,
                document_version_id=dv.id,
                ordinal=0,
            )
            uow.review_runs.create(ReviewRun(project_id=p.id, id=rid), [src])
            uow.commit()
            pid = p.id

        _ingest_chunks(chunk_index, dv, SAMPLE_TEXT)

        lease = svc.claim(ExecuteReviewRunInput(project_id=pid, review_run_id=rid))
        result = svc.execute_claimed(lease)

        ev_count = len(result.extraction_result.canonical_evidence)
        assert ev_count > 0
        assert len(result.persistence_result.bindings) == 1

        with uow_factory() as uow:
            db_ev = uow.evidence.list_by_review_run(pid, rid)
            assert len(db_ev) == ev_count
            reqs = uow.requirements.list_by_project(pid)
            assert len(reqs) == 1


class TestRecoveryAndIdempotency:
    def test_finalization_retry_idempotent(
        self,
        uow_factory: Callable[[], SqlAlchemyUnitOfWork],
        qdrant_client: QdrantClient,
        collection_name: str,
    ) -> None:
        """normal flow succeed → finalize_to_awaiting_review idempotent。"""
        chunk_index = QdrantChunkIndex(
            client=qdrant_client,
            collection_name=collection_name,
            vector_size=VECTOR_SIZE,
        )
        orchestrated = _build_orchestrated(chunk_index)
        fake_gw = _FakeModelGateway(result=_model_output(["E1"]))
        svc = _build_coordinator(uow_factory, orchestrated, fake_gw)

        rid = uuid4()
        with uow_factory() as uow:
            p = Project(name="p-recover")
            uow.projects.create(p)
            doc = Document(project_id=p.id, title="d")
            uow.documents.create(doc)
            dv = DocumentVersion(
                project_id=p.id,
                document_id=doc.id,
                document_type=DocumentType.TXT,
                source_kind=SourceKind.FILE,
                version_number=1,
                filename="f.txt",
            )
            uow.document_versions.create(dv)
            src = ReviewRunSource(
                project_id=p.id,
                review_run_id=rid,
                document_id=doc.id,
                document_version_id=dv.id,
                ordinal=0,
            )
            uow.review_runs.create(ReviewRun(project_id=p.id, id=rid), [src])
            uow.commit()
            pid = p.id

        _ingest_chunks(chunk_index, dv, SAMPLE_TEXT)

        lease = svc.claim(ExecuteReviewRunInput(project_id=pid, review_run_id=rid))
        svc.execute_claimed(lease)

        # retry finalize → should be idempotent
        result = svc.finalize_to_awaiting_review(lease)
        assert result == ReviewRunStatus.AWAITING_REVIEW

        with uow_factory() as uow:
            run = uow.review_runs.get_by_id(pid, rid)
            assert run is not None
            assert run.status == ReviewRunStatus.AWAITING_REVIEW

    def test_model_failure_evidence_preserved_failed_reclaim(
        self,
        uow_factory: Callable[[], SqlAlchemyUnitOfWork],
        qdrant_client: QdrantClient,
        collection_name: str,
    ) -> None:
        """Evidence 已提交后 model 失败 → fail_execution → FAILED → reclaim 复用 Evidence。"""
        chunk_index = QdrantChunkIndex(
            client=qdrant_client,
            collection_name=collection_name,
            vector_size=VECTOR_SIZE,
        )
        orchestrated = _build_orchestrated(chunk_index)
        failing_gw = _FakeModelGateway(error=ModelTransientError("transient"))
        svc = _build_coordinator(uow_factory, orchestrated, failing_gw)

        rid = uuid4()
        with uow_factory() as uow:
            p = Project(name="p-mod-fail")
            uow.projects.create(p)
            doc = Document(project_id=p.id, title="d")
            uow.documents.create(doc)
            dv = DocumentVersion(
                project_id=p.id,
                document_id=doc.id,
                document_type=DocumentType.TXT,
                source_kind=SourceKind.FILE,
                version_number=1,
                filename="f.txt",
            )
            uow.document_versions.create(dv)
            src = ReviewRunSource(
                project_id=p.id,
                review_run_id=rid,
                document_id=doc.id,
                document_version_id=dv.id,
                ordinal=0,
            )
            uow.review_runs.create(ReviewRun(project_id=p.id, id=rid), [src])
            uow.commit()
            pid = p.id

        _ingest_chunks(chunk_index, dv, SAMPLE_TEXT)

        lease1 = svc.claim(ExecuteReviewRunInput(project_id=pid, review_run_id=rid))
        with pytest.raises(ModelTransientError):
            svc.execute_claimed(lease1)

        # Verify FAILED
        with uow_factory() as uow:
            run = uow.review_runs.get_by_id(pid, rid)
            assert run is not None
            assert run.status == ReviewRunStatus.FAILED
            old_ev = uow.evidence.list_by_review_run(pid, rid)
            assert len(old_ev) > 0
            old_ev_count = len(old_ev)

        # Reclaim and retry with success
        success_gw = _FakeModelGateway(result=_model_output(["E1"]))
        success_svc = _build_coordinator(uow_factory, orchestrated, success_gw)
        lease2 = success_svc.claim(ExecuteReviewRunInput(project_id=pid, review_run_id=rid))
        result2 = success_svc.execute_claimed(lease2)

        assert result2.resulting_status == ReviewRunStatus.AWAITING_REVIEW

        # Evidence reused, not duplicated
        with uow_factory() as uow:
            new_ev = uow.evidence.list_by_review_run(pid, rid)
            assert len(new_ev) == old_ev_count

    def test_stale_takeover_old_worker_no_persistence(
        self,
        uow_factory: Callable[[], SqlAlchemyUnitOfWork],
        qdrant_client: QdrantClient,
        collection_name: str,
    ) -> None:
        """stale takeover 后旧 worker B3d fence 失败——零 Requirement 写入。"""
        chunk_index = QdrantChunkIndex(
            client=qdrant_client,
            collection_name=collection_name,
            vector_size=VECTOR_SIZE,
        )
        orchestrated = _build_orchestrated(chunk_index)
        fake_gw = _FakeModelGateway(result=_model_output(["E1"]))
        svc = _build_coordinator(uow_factory, orchestrated, fake_gw)

        rid = uuid4()
        with uow_factory() as uow:
            p = Project(name="p-stale")
            uow.projects.create(p)
            doc = Document(project_id=p.id, title="d")
            uow.documents.create(doc)
            dv = DocumentVersion(
                project_id=p.id,
                document_id=doc.id,
                document_type=DocumentType.TXT,
                source_kind=SourceKind.FILE,
                version_number=1,
                filename="f.txt",
            )
            uow.document_versions.create(dv)
            src = ReviewRunSource(
                project_id=p.id,
                review_run_id=rid,
                document_id=doc.id,
                document_version_id=dv.id,
                ordinal=0,
            )
            uow.review_runs.create(ReviewRun(project_id=p.id, id=rid), [src])
            uow.commit()
            pid = p.id

        _ingest_chunks(chunk_index, dv, SAMPLE_TEXT)

        # Worker A claims
        lease_a = svc.claim(ExecuteReviewRunInput(project_id=pid, review_run_id=rid))

        # Simulate stale takeover — Worker B claims
        from sqlalchemy import update

        from reqpilot.infrastructure.database.models.review_run import ReviewRunRecord

        with uow_factory() as uow:
            uow._session.execute(
                update(ReviewRunRecord)
                .where(ReviewRunRecord.id == rid)
                .values(processing_started_at=datetime.now(UTC) - timedelta(minutes=10))
            )
            uow._session.flush()
            uow.commit()

        # Worker B stale takeover
        lease_b = svc.claim(ExecuteReviewRunInput(project_id=pid, review_run_id=rid))

        # Worker B succeeds
        svc.execute_claimed(lease_b)

        # Worker A tries execute_claimed — must fail at entry renew
        # Status is AWAITING_REVIEW (B already completed) → IllegalStateTransitionError
        with pytest.raises((StaleProcessingConflictError, IllegalStateTransitionError)):
            svc.execute_claimed(lease_a)

    def test_no_compensation_delete(
        self,
        uow_factory: Callable[[], SqlAlchemyUnitOfWork],
        qdrant_client: QdrantClient,
        collection_name: str,
    ) -> None:
        """正常流程完成后无补偿删除。"""
        chunk_index = QdrantChunkIndex(
            client=qdrant_client,
            collection_name=collection_name,
            vector_size=VECTOR_SIZE,
        )
        orchestrated = _build_orchestrated(chunk_index)
        fake_gw = _FakeModelGateway(result=_model_output(["E1"]))
        svc = _build_coordinator(uow_factory, orchestrated, fake_gw)

        rid = uuid4()
        with uow_factory() as uow:
            p = Project(name="p-no-comp")
            uow.projects.create(p)
            doc = Document(project_id=p.id, title="d")
            uow.documents.create(doc)
            dv = DocumentVersion(
                project_id=p.id,
                document_id=doc.id,
                document_type=DocumentType.TXT,
                source_kind=SourceKind.FILE,
                version_number=1,
                filename="f.txt",
            )
            uow.document_versions.create(dv)
            src = ReviewRunSource(
                project_id=p.id,
                review_run_id=rid,
                document_id=doc.id,
                document_version_id=dv.id,
                ordinal=0,
            )
            uow.review_runs.create(ReviewRun(project_id=p.id, id=rid), [src])
            uow.commit()
            pid = p.id

        _ingest_chunks(chunk_index, dv, SAMPLE_TEXT)

        lease = svc.claim(ExecuteReviewRunInput(project_id=pid, review_run_id=rid))
        result = svc.execute_claimed(lease)

        # Evidence and Requirements all intact
        with uow_factory() as uow:
            db_ev = uow.evidence.list_by_review_run(pid, rid)
            assert len(db_ev) == len(result.extraction_result.canonical_evidence)
            reqs = uow.requirements.list_by_project(pid)
            assert len(reqs) > 0
            for binding in result.persistence_result.bindings:
                rv = uow.requirements.get_current_version(pid, binding.requirement_id)
                assert rv is not None
                links = uow.evidence.list_for_requirement_version(pid, rv.id)
                assert len(links) > 0


# ------------------------------------------------------------------ #
# Concurrency
# ------------------------------------------------------------------ #


class TestConcurrentClaim:
    def test_two_claims_one_winner(
        self,
        uow_factory: Callable[[], SqlAlchemyUnitOfWork],
        qdrant_client: QdrantClient,
        collection_name: str,
    ) -> None:
        """两个独立 Session 并发 claim，仅一个成功。"""
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        chunk_index = QdrantChunkIndex(
            client=qdrant_client,
            collection_name=collection_name,
            vector_size=VECTOR_SIZE,
        )
        orchestrated = _build_orchestrated(chunk_index)
        fake_gw = _FakeModelGateway(result=_model_output(["E1"]))
        svc = _build_coordinator(uow_factory, orchestrated, fake_gw)

        rid = uuid4()
        with uow_factory() as uow:
            p = Project(name="p-concur-claim")
            uow.projects.create(p)
            doc = Document(project_id=p.id, title="d")
            uow.documents.create(doc)
            dv = DocumentVersion(
                project_id=p.id,
                document_id=doc.id,
                document_type=DocumentType.TXT,
                source_kind=SourceKind.FILE,
                version_number=1,
                filename="f.txt",
            )
            uow.document_versions.create(dv)
            src = ReviewRunSource(
                project_id=p.id,
                review_run_id=rid,
                document_id=doc.id,
                document_version_id=dv.id,
                ordinal=0,
            )
            uow.review_runs.create(ReviewRun(project_id=p.id, id=rid), [src])
            uow.commit()
            pid = p.id

        results: list[object] = []
        barrier = Barrier(2)

        def _worker():
            try:
                lease = svc.claim(ExecuteReviewRunInput(project_id=pid, review_run_id=rid))
                barrier.wait()
                results.append(lease)
            except IllegalStateTransitionError:
                barrier.wait()
                results.append(IllegalStateTransitionError("conflict"))

        with ThreadPoolExecutor(max_workers=2) as executor:
            f1 = executor.submit(_worker)
            f2 = executor.submit(_worker)
            f1.result(timeout=30)
            f2.result(timeout=30)

        assert len(results) == 2
        leases = [r for r in results if isinstance(r, ReviewExecutionLease)]
        assert len(leases) == 1

        with uow_factory() as uow:
            run = uow.review_runs.get_by_id(pid, rid)
            assert run is not None
            assert run.status == ReviewRunStatus.RUNNING
            assert run.processing_token == leases[0].processing_token
