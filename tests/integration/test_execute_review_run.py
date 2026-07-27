"""P5-B3e ExecuteReviewRunService 集成测试——真实 PostgreSQL。

使用 fake/确定性的 B3c model gateway；不调用外部模型。
"""

from __future__ import annotations

import hashlib
import threading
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

    def test_stale_takeover_old_worker_entry_renew_rejected(
        self,
        uow_factory: Callable[[], SqlAlchemyUnitOfWork],
        qdrant_client: QdrantClient,
        collection_name: str,
    ) -> None:
        """stale takeover 且新 worker 已完成后，旧 worker 入口 renew 被拒绝。

        此测试覆盖入口 renew 层防护——旧 worker 甚至不能进入 B3c/B3d。
        真实 B3d fence 场景见 TestStaleWorkerFenceAtPersistence。
        """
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


# ------------------------------------------------------------------ #
# P5-B3e 补证：stale worker 真实 fence
# ------------------------------------------------------------------ #


class _BlockingExtractService:
    """可控阻塞的 extraction stub。

    进入 B3c 时设置 entered Event，然后阻塞等待 release Event。
    最终返回预配置的 ExtractionResult。
    """

    def __init__(self, entered, release, result):
        self._entered = entered
        self._release = release
        self._result = result
        self.execute_calls = 0

    def execute(self, input):
        self.execute_calls += 1
        self._entered.set()
        self._release.wait(timeout=30)
        return self._result


class TestStaleWorkerFenceAtPersistence:
    def test_stale_takeover_after_entry_renew_is_fenced_before_persistence(
        self,
        uow_factory: Callable[[], SqlAlchemyUnitOfWork],
        qdrant_client: QdrantClient,
        collection_name: str,
    ) -> None:
        """Worker A 通过入口 renew 后在 B3c 阻塞；Worker B stale takeover；
        Worker A 必须在 P5-B3d transaction fence 处失败——零 Requirement 写入。
        """
        chunk_index = QdrantChunkIndex(
            client=qdrant_client,
            collection_name=collection_name,
            vector_size=VECTOR_SIZE,
        )
        orchestrated = _build_orchestrated(chunk_index)
        fake_gw = _FakeModelGateway(result=_model_output(["E1"]))
        svc_a = _build_coordinator(uow_factory, orchestrated, fake_gw)

        rid = uuid4()
        with uow_factory() as uow:
            p = Project(name="p-fence-real")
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
        lease_a = svc_a.claim(ExecuteReviewRunInput(project_id=pid, review_run_id=rid))

        # Worker B result——可识别的不同 candidate
        worker_b_result = RequirementExtractionOutput(
            candidates=[
                RequirementCandidateSchema(
                    title="Worker B 需求",
                    requirement_type=RequirementType.FUNCTIONAL,
                    citation_ids=["E1"],
                )
            ],
            evidence_sufficient=True,
        )

        # 构造 blocking extraction：Worker A 被阻塞在 B3c
        extraction_entered = threading.Event()
        release_extraction = threading.Event()
        blocking_extract = _BlockingExtractService(
            extraction_entered,
            release_extraction,
            _make_extraction_result_static(pid, rid),
        )

        # 构造 Worker A coordinator——使用 blocking extraction + 真实 B3d
        persist_svc = PersistRequirementCandidatesService(uow_factory=uow_factory)
        coordinator_a = ExecuteReviewRunService(
            uow_factory=uow_factory,
            extract_service=blocking_extract,
            persist_service=persist_svc,
            stale_timeout=_STALE,
        )

        # Worker A 在独立线程启动
        worker_a_error: list[Exception | None] = [None]

        def _worker_a():
            try:
                coordinator_a.execute_claimed(lease_a)
            except Exception as exc:
                worker_a_error[0] = exc

        thread_a = threading.Thread(target=_worker_a)
        thread_a.start()

        # 等待 Worker A 通过入口 renew 并进入 B3c
        assert extraction_entered.wait(timeout=15)

        # 将 processing_started_at 置为 stale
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

        # Worker B stale takeover——只 claim，不执行
        svc_b = _build_coordinator(
            uow_factory, orchestrated, _FakeModelGateway(result=worker_b_result)
        )
        lease_b = svc_b.claim(ExecuteReviewRunInput(project_id=pid, review_run_id=rid))

        # 不先让 Worker B 完成——Worker B 等待

        # 释放 Worker A extraction
        release_extraction.set()
        thread_a.join(timeout=15)

        # Worker A 必须在 P5-B3d transaction fence 失败
        assert worker_a_error[0] is not None
        assert isinstance(worker_a_error[0], StaleProcessingConflictError)

        # Worker A 不调用 fail_execution
        with uow_factory() as uow:
            run = uow.review_runs.get_by_id(pid, rid)
            assert run is not None
            assert run.status == ReviewRunStatus.RUNNING
            assert run.processing_token == lease_b.processing_token

        # Worker A 零 Requirement/Version/link
        with uow_factory() as uow:
            reqs = uow.requirements.list_by_project(pid)
            assert len(reqs) == 0

        # Worker B 执行成功
        result_b = svc_b.execute_claimed(lease_b)
        assert result_b.resulting_status == ReviewRunStatus.AWAITING_REVIEW

        # 最终验证
        with uow_factory() as uow:
            run = uow.review_runs.get_by_id(pid, rid)
            assert run.status == ReviewRunStatus.AWAITING_REVIEW
            assert run.processing_token is None
            assert run.processing_started_at is None

            reqs = uow.requirements.list_by_project(pid)
            assert len(reqs) == 1
            req = reqs[0]
            ver = uow.requirements.get_current_version(pid, req.id)
            assert ver is not None
            assert ver.title == "Worker B 需求"
            assert ver.version_number == 1
            links = uow.evidence.list_for_requirement_version(pid, ver.id)
            assert len(links) >= 1


# ------------------------------------------------------------------ #
# P5-B3e 补证：unknown commit outcome recovery
# ------------------------------------------------------------------ #


class _FinalizeRaiseAfterCommitUoW:
    """finalization UoW wrapper——真实 commit 后抛 RuntimeError。"""

    def __init__(self, real_uow):
        self._real = real_uow
        self.committed = False

    @property
    def review_runs(self):
        return self._real.review_runs

    def __enter__(self):
        self._real.__enter__()
        return self

    def __exit__(self, *args):
        return self._real.__exit__(*args)

    def commit(self):
        self._real.commit()
        self.committed = True
        raise RuntimeError("simulated post-commit network error")


class _SelectiveFinalizeRaiseFactory:
    """只对 finalization UoW 注入 post-commit raise 的工厂。

    通过计数器识别 ensure_awaiting_review 的 UoW（最后两次：entry renew + finalize）。
    """

    def __init__(self, base_factory):
        self._base = base_factory
        self._call_count = 0
        self._inject_on_call = -1

    def set_inject(self, call_index):
        self._inject_on_call = call_index

    def __call__(self):
        self._call_count += 1
        uow = self._base()
        if self._call_count == self._inject_on_call:
            return _FinalizeRaiseAfterCommitUoW(uow)
        return uow


class TestUnknownCommitOutcome:
    def test_finalization_commit_success_then_exception_recovers_without_rerun(
        self,
        uow_factory: Callable[[], SqlAlchemyUnitOfWork],
        qdrant_client: QdrantClient,
        collection_name: str,
    ) -> None:
        """finalization commit 成功但客户端收到异常——recovery 仅调 finalize_to_awaiting_review。"""
        chunk_index = QdrantChunkIndex(
            client=qdrant_client,
            collection_name=collection_name,
            vector_size=VECTOR_SIZE,
        )
        orchestrated = _build_orchestrated(chunk_index)
        fake_gw = _FakeModelGateway(result=_model_output(["E1"]))

        rid = uuid4()
        with uow_factory() as uow:
            p = Project(name="p-unknown")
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

        # 构造 coordinator——B3c/B3d 使用正常 uow，finalization UoW 注入 post-commit raise
        # claim(1) → entry renew(2) → ensure(3)（B3c 和 B3d 使用独立的 prepare/persist uow_factory）
        selective_factory = _SelectiveFinalizeRaiseFactory(uow_factory)
        selective_factory.set_inject(3)

        prepare_svc = PrepareReviewEvidenceService(
            uow_factory=uow_factory,  # B3c 使用正常 uow——访问 Qdrant
            orchestrated_retrieval_service=orchestrated,
        )
        extract_svc = ExtractRequirementCandidatesService(
            prepare_review_evidence_service=prepare_svc,
            model_gateway=fake_gw,
        )
        persist_svc = PersistRequirementCandidatesService(uow_factory=uow_factory)
        svc = ExecuteReviewRunService(
            uow_factory=selective_factory,
            extract_service=extract_svc,
            persist_service=persist_svc,
            stale_timeout=_STALE,
        )

        # 记录 extraction/persistence 调用次数——直接跟踪 extract service
        extract_calls = [0]

        class _CountingExtract:
            def __init__(self, real):
                self._real = real

            def execute(self, input):
                extract_calls[0] += 1
                return self._real.execute(input)

        counting_extract = _CountingExtract(extract_svc)
        svc_counting = ExecuteReviewRunService(
            uow_factory=selective_factory,
            extract_service=counting_extract,
            persist_service=persist_svc,
            stale_timeout=_STALE,
        )

        lease = svc_counting.claim(ExecuteReviewRunInput(project_id=pid, review_run_id=rid))

        # 调用 execute_claimed——finalization commit 后抛 RuntimeError
        with pytest.raises(RuntimeError, match="post-commit"):
            svc_counting.execute_claimed(lease)

        # 验证 ReviewRun 实际已是 AWAITING_REVIEW——commit 已成功
        with uow_factory() as uow:
            run = uow.review_runs.get_by_id(pid, rid)
            assert run.status == ReviewRunStatus.AWAITING_REVIEW
            assert run.processing_token is None
            assert run.processing_started_at is None

        # 验证 Requirement 已存在
        with uow_factory() as uow:
            reqs_before = uow.requirements.list_by_project(pid)
            assert len(reqs_before) == 1
            ver_before = uow.requirements.get_current_version(pid, reqs_before[0].id)
            assert ver_before is not None
            links_before = uow.evidence.list_for_requirement_version(pid, ver_before.id)
            assert len(links_before) >= 1

        # 恢复——仅调用 finalize_to_awaiting_review
        extract_before = extract_calls[0]
        result = svc.finalize_to_awaiting_review(lease)
        assert result == ReviewRunStatus.AWAITING_REVIEW

        # 确认 extraction/persistence 未重新调用
        assert extract_calls[0] == extract_before

        # 确认 aggregate 无变化——无 version 2
        with uow_factory() as uow:
            reqs_after = uow.requirements.list_by_project(pid)
            assert len(reqs_after) == 1
            ver_after = uow.requirements.get_current_version(pid, reqs_after[0].id)
            assert ver_after is not None
            assert ver_after.version_number == 1
            links_after = uow.evidence.list_for_requirement_version(pid, ver_after.id)
            assert len(links_after) == len(links_before)


def _make_extraction_result_static(pid, rid):
    """构造确定性 ExtractionResult——用于 blocking extract 返回。"""
    from reqpilot.application.ai.candidate_mapping import (
        CandidateHandle,
        HandledRequirementCandidate,
        RequirementCandidateCatalog,
    )
    from reqpilot.application.ai.citation_mapping import CitationCatalog
    from reqpilot.application.ai.schemas import RiskLevel
    from reqpilot.application.review.extract_requirement_candidates_service import (
        ExtractionResult,
    )
    from reqpilot.domain.evidence.entity import Evidence

    ev = Evidence(
        project_id=pid,
        review_run_id=rid,
        document_id=uuid4(),
        document_version_id=uuid4(),
        chunk_id=uuid4(),
        chunk_index=0,
        text_snapshot="ev text",
        reference_snapshot="ref",
        source_type="pdf",
    )
    catalog = CitationCatalog.from_evidence_list([ev], pid, rid)
    candidate = HandledRequirementCandidate(
        handle=CandidateHandle("R1"),
        title="Worker A 需求",
        requirement_type=RequirementType.FUNCTIONAL,
        risk_level=RiskLevel.MEDIUM,
        citation_handles=(catalog.bindings[0].handle,),
        resolved_evidence_ids=(ev.id,),
    )
    cand_catalog = RequirementCandidateCatalog(
        candidates=(candidate,),
        project_id=pid,
        review_run_id=rid,
        evidence_sufficient=True,
    )
    return ExtractionResult(
        candidate_catalog=cand_catalog,
        citation_catalog=catalog,
        canonical_evidence=(ev,),
        degradations=(),
        selected_document_version_ids=(uuid4(),),
    )
