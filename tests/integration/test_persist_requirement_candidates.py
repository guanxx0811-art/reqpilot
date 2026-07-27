"""P5-B3d PersistRequirementCandidatesService 集成测试——真实 PostgreSQL。"""

from __future__ import annotations

from collections.abc import Callable
from uuid import UUID, uuid4

import pytest
from alembic.config import Config as AlembicConfig
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from reqpilot.application.ai.candidate_mapping import (
    CandidateHandle,
    HandledRequirementCandidate,
    RequirementCandidateCatalog,
)
from reqpilot.application.ai.citation_mapping import (
    CitationCatalog,
    CitationHandle,
)
from reqpilot.application.ai.schemas import RequirementType, RiskLevel
from reqpilot.application.review.extract_requirement_candidates_service import (
    ExtractionResult,
)
from reqpilot.application.review.persist_requirement_candidates_service import (
    PersistenceResult,
    PersistRequirementCandidatesService,
    _make_origin_key,
)
from reqpilot.domain.document_versions.entity import DocumentVersion
from reqpilot.domain.documents.entity import Document
from reqpilot.domain.enums import DocumentType, EvidenceRelation, SourceKind
from datetime import UTC, datetime, timedelta

from reqpilot.domain.errors import ConflictError, NotFoundError, StaleProcessingConflictError
from reqpilot.domain.evidence.entity import Evidence
from reqpilot.domain.projects.entity import Project
from reqpilot.domain.reviews.entity import ReviewRun, ReviewRunSource
from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork

_STALE = timedelta(minutes=5)


def _stale_before() -> datetime:
    return datetime.now(UTC) - _STALE


@pytest.fixture
def _pg_session_factory(isolated_database_url: str):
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
def uow_factory(_pg_session_factory) -> Callable[[], SqlAlchemyUnitOfWork]:
    return lambda: SqlAlchemyUnitOfWork(_pg_session_factory)


def _make_evidence(pid: UUID, rid: UUID) -> Evidence:
    return Evidence(
        project_id=pid,
        review_run_id=rid,
        document_id=uuid4(),
        document_version_id=uuid4(),
        chunk_id=uuid4(),
        chunk_index=0,
        text_snapshot="evidence text",
        reference_snapshot="doc.pdf · page:1",
        source_type="pdf",
    )


def _make_candidate(
    *,
    handle_str: str = "R1",
    title: str = "用户登录",
    confidence: float | None = 0.9,
    evidence_ids: tuple[UUID, ...] = (),
    handles: tuple[CitationHandle, ...] | None = None,
) -> HandledRequirementCandidate:
    if handles is None:
        handles = tuple(CitationHandle(f"E{i + 1}") for i in range(len(evidence_ids)))
    return HandledRequirementCandidate(
        handle=CandidateHandle(handle_str),
        title=title,
        requirement_type=RequirementType.FUNCTIONAL,
        risk_level=RiskLevel.MEDIUM,
        confidence=confidence,
        citation_handles=handles,
        resolved_evidence_ids=evidence_ids,
    )


class TestPersist:
    def test_create_and_reuse(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        """真实 PG：创建 Requirement + Version + links，重试复用。"""
        rid = uuid4()
        with uow_factory() as uow:
            p = Project(name="p-test")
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
            run = ReviewRun(project_id=p.id, id=rid)
            uow.review_runs.create(run, [src])
            ev = Evidence(
                project_id=p.id,
                review_run_id=rid,
                document_id=doc.id,
                document_version_id=dv.id,
                chunk_id=uuid4(),
                chunk_index=0,
                text_snapshot="evidence",
                reference_snapshot="doc.pdf · page:1",
                source_type="pdf",
            )
            uow.evidence.create_many([ev])
            uow.commit()
            pid = p.id

        candidate = _make_candidate(evidence_ids=(ev.id,))
        catalog = RequirementCandidateCatalog(
            candidates=(candidate,),
            project_id=pid,
            review_run_id=rid,
            evidence_sufficient=True,
        )
        citation = CitationCatalog.from_evidence_list([ev], pid, rid)
        extraction = ExtractionResult(
            candidate_catalog=catalog,
            citation_catalog=citation,
            canonical_evidence=(ev,),
            degradations=(),
            selected_document_version_ids=(),
        )
        svc = PersistRequirementCandidatesService(uow_factory=uow_factory)

        r1 = svc.execute(extraction)
        assert len(r1.bindings) == 1
        assert r1.bindings[0].created is True

        r2 = svc.execute(extraction)
        assert r2.bindings[0].created is False
        assert r2.bindings[0].requirement_id == r1.bindings[0].requirement_id

        with uow_factory() as uow:
            rv = uow.requirements.get_current_version(pid, r1.bindings[0].requirement_id)
            assert rv is not None
            assert rv.version_number == 1
            links = uow.evidence.list_for_requirement_version(pid, rv.id)
            assert len(links) == 1
            assert links[0][1] == EvidenceRelation.SUPPORTS
            # ReviewRun status unchanged
            run2 = uow.review_runs.get_by_id(pid, rid)
            assert run2 is not None
            assert run2.status.value == "pending"

    def test_confidence_diff_conflict(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        rid = uuid4()
        with uow_factory() as uow:
            p = Project(name="p-test2")
            uow.projects.create(p)
            doc = Document(project_id=p.id, title="d2")
            uow.documents.create(doc)
            dv = DocumentVersion(
                project_id=p.id,
                document_id=doc.id,
                document_type=DocumentType.TXT,
                source_kind=SourceKind.FILE,
                version_number=1,
                filename="f2.txt",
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
            ev = Evidence(
                project_id=p.id,
                review_run_id=rid,
                document_id=doc.id,
                document_version_id=dv.id,
                chunk_id=uuid4(),
                chunk_index=0,
                text_snapshot="evidence",
                reference_snapshot="ref",
                source_type="pdf",
            )
            uow.evidence.create_many([ev])
            uow.commit()
            pid = p.id

        c1 = _make_candidate(evidence_ids=(ev.id,), confidence=0.9)
        catalog1 = RequirementCandidateCatalog(
            candidates=(c1,), project_id=pid, review_run_id=rid, evidence_sufficient=True
        )
        citation = CitationCatalog.from_evidence_list([ev], pid, rid)
        svc = PersistRequirementCandidatesService(uow_factory=uow_factory)
        svc.execute(
            ExtractionResult(
                candidate_catalog=catalog1,
                citation_catalog=citation,
                canonical_evidence=(ev,),
                degradations=(),
                selected_document_version_ids=(),
            )
        )

        c2 = _make_candidate(evidence_ids=(ev.id,), confidence=0.5)
        catalog2 = RequirementCandidateCatalog(
            candidates=(c2,), project_id=pid, review_run_id=rid, evidence_sufficient=True
        )
        with pytest.raises(ConflictError):
            svc.execute(
                ExtractionResult(
                    candidate_catalog=catalog2,
                    citation_catalog=citation,
                    canonical_evidence=(ev,),
                    degradations=(),
                    selected_document_version_ids=(),
                )
            )

    def test_different_run_different_requirement(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        rid1, rid2 = uuid4(), uuid4()
        with uow_factory() as uow:
            p = Project(name="p-multi")
            uow.projects.create(p)
            doc = Document(project_id=p.id, title="dm")
            uow.documents.create(doc)
            dv = DocumentVersion(
                project_id=p.id,
                document_id=doc.id,
                document_type=DocumentType.TXT,
                source_kind=SourceKind.FILE,
                version_number=1,
                filename="fm.txt",
            )
            uow.document_versions.create(dv)
            # Create ReviewRun FIRST (Evidence FK depends on it)
            src1 = ReviewRunSource(
                project_id=p.id,
                review_run_id=rid1,
                document_id=doc.id,
                document_version_id=dv.id,
                ordinal=0,
            )
            src2 = ReviewRunSource(
                project_id=p.id,
                review_run_id=rid2,
                document_id=doc.id,
                document_version_id=dv.id,
                ordinal=0,
            )
            uow.review_runs.create(ReviewRun(project_id=p.id, id=rid1), [src1])
            uow.review_runs.create(ReviewRun(project_id=p.id, id=rid2), [src2])
            ev1 = Evidence(
                project_id=p.id,
                review_run_id=rid1,
                document_id=doc.id,
                document_version_id=dv.id,
                chunk_id=uuid4(),
                chunk_index=0,
                text_snapshot="e1",
                reference_snapshot="r1",
                source_type="pdf",
            )
            ev2 = Evidence(
                project_id=p.id,
                review_run_id=rid2,
                document_id=doc.id,
                document_version_id=dv.id,
                chunk_id=uuid4(),
                chunk_index=0,
                text_snapshot="e2",
                reference_snapshot="r2",
                source_type="pdf",
            )
            uow.evidence.create_many([ev1, ev2])
            uow.commit()
            pid = p.id

        c1 = _make_candidate(evidence_ids=(ev1.id,))
        c2 = _make_candidate(evidence_ids=(ev2.id,), title="用户登录")
        svc = PersistRequirementCandidatesService(uow_factory=uow_factory)
        cat1 = RequirementCandidateCatalog(
            candidates=(c1,), project_id=pid, review_run_id=rid1, evidence_sufficient=True
        )
        cit1 = CitationCatalog.from_evidence_list([ev1], pid, rid1)
        r1 = svc.execute(
            ExtractionResult(
                candidate_catalog=cat1,
                citation_catalog=cit1,
                canonical_evidence=(ev1,),
                degradations=(),
                selected_document_version_ids=(),
            )
        )

        cat2 = RequirementCandidateCatalog(
            candidates=(c2,), project_id=pid, review_run_id=rid2, evidence_sufficient=True
        )
        cit2 = CitationCatalog.from_evidence_list([ev2], pid, rid2)
        r2 = svc.execute(
            ExtractionResult(
                candidate_catalog=cat2,
                citation_catalog=cit2,
                canonical_evidence=(ev2,),
                degradations=(),
                selected_document_version_ids=(),
            )
        )

        assert r1.bindings[0].requirement_id != r2.bindings[0].requirement_id
        assert _make_origin_key(c1) == _make_origin_key(c2)

    def test_forged_text_snapshot_conflict(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        """传入的 canonical Evidence text_snapshot 与数据库不一致 → ConflictError。"""
        rid = uuid4()
        with uow_factory() as uow:
            p = Project(name="p-forge")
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
            ev = Evidence(
                project_id=p.id,
                review_run_id=rid,
                document_id=doc.id,
                document_version_id=dv.id,
                chunk_id=uuid4(),
                chunk_index=0,
                text_snapshot="real",
                reference_snapshot="ref",
                source_type="pdf",
            )
            uow.evidence.create_many([ev])
            uow.commit()
            pid = p.id

        forged = Evidence(
            id=ev.id,
            project_id=pid,
            review_run_id=rid,
            document_id=ev.document_id,
            document_version_id=ev.document_version_id,
            chunk_id=ev.chunk_id,
            chunk_index=ev.chunk_index,
            text_snapshot="forged",
            reference_snapshot=ev.reference_snapshot,
            source_type=ev.source_type,
        )
        c = _make_candidate(evidence_ids=(ev.id,))
        catalog = RequirementCandidateCatalog(
            candidates=(c,), project_id=pid, review_run_id=rid, evidence_sufficient=True
        )
        citation = CitationCatalog.from_evidence_list([ev], pid, rid)
        svc = PersistRequirementCandidatesService(uow_factory=uow_factory)
        with pytest.raises(ConflictError):
            svc.execute(
                ExtractionResult(
                    candidate_catalog=catalog,
                    citation_catalog=citation,
                    canonical_evidence=(forged,),
                    degradations=(),
                    selected_document_version_ids=(),
                )
            )

    def test_review_run_not_found(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        """ReviewRun 不存在 → NotFoundError。"""
        pid, rid = uuid4(), uuid4()
        ev = _make_evidence(pid, rid)
        c = _make_candidate(evidence_ids=(ev.id,))
        catalog = RequirementCandidateCatalog(
            candidates=(c,), project_id=pid, review_run_id=rid, evidence_sufficient=True
        )
        citation = CitationCatalog.from_evidence_list([ev], pid, rid)
        svc = PersistRequirementCandidatesService(uow_factory=uow_factory)
        with pytest.raises(NotFoundError):
            svc.execute(
                ExtractionResult(
                    candidate_catalog=catalog,
                    citation_catalog=citation,
                    canonical_evidence=(ev,),
                    degradations=(),
                    selected_document_version_ids=(),
                )
            )

    def test_batch_conflict_rolls_back_new_aggregate(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        """R2 与已有 aggregate snapshot 冲突 → R1 的新 aggregate 也回滚。"""
        rid = uuid4()
        with uow_factory() as uow:
            p = Project(name="p-batch")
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
            ev = Evidence(
                project_id=p.id,
                review_run_id=rid,
                document_id=doc.id,
                document_version_id=dv.id,
                chunk_id=uuid4(),
                chunk_index=0,
                text_snapshot="evidence",
                reference_snapshot="ref",
                source_type="pdf",
            )
            uow.evidence.create_many([ev])
            uow.commit()
            pid = p.id

        # Pre-persist R2 with confidence=0.9 (single catalog needs R1)
        c2_existing = _make_candidate(
            handle_str="R1",
            title="需求B",
            confidence=0.9,
            evidence_ids=(ev.id,),
        )
        s = PersistRequirementCandidatesService(uow_factory=uow_factory)
        cat_existing = RequirementCandidateCatalog(
            candidates=(c2_existing,),
            project_id=pid,
            review_run_id=rid,
            evidence_sufficient=True,
        )
        cit = CitationCatalog.from_evidence_list([ev], pid, rid)
        r_existing = s.execute(
            ExtractionResult(
                candidate_catalog=cat_existing,
                citation_catalog=cit,
                canonical_evidence=(ev,),
                degradations=(),
                selected_document_version_ids=(),
            )
        )
        existing_req_id = r_existing.bindings[0].requirement_id
        existing_ver_id = r_existing.bindings[0].requirement_version_id

        with uow_factory() as uow:
            existing_links_before = len(
                uow.evidence.list_for_requirement_version(pid, existing_ver_id)
            )

        # Batch: R1 (new) first, R2 (conflict) second
        c1_new = _make_candidate(
            handle_str="R1",
            title="需求A",
            confidence=0.8,
            evidence_ids=(ev.id,),
        )
        c2_conflict = _make_candidate(
            handle_str="R2",
            title="需求B",
            confidence=0.5,
            evidence_ids=(ev.id,),
        )
        cat_batch = RequirementCandidateCatalog(
            candidates=(c1_new, c2_conflict),
            project_id=pid,
            review_run_id=rid,
            evidence_sufficient=True,
        )
        with pytest.raises(ConflictError):
            s.execute(
                ExtractionResult(
                    candidate_catalog=cat_batch,
                    citation_catalog=cit,
                    canonical_evidence=(ev,),
                    degradations=(),
                    selected_document_version_ids=(),
                )
            )

        # R1 has no residual
        r1_origin_key = _make_origin_key(c1_new)
        with uow_factory() as uow:
            r1_req = uow.requirements.find_by_origin_key(pid, rid, r1_origin_key)
            assert r1_req is None

        # R2 intact
        with uow_factory() as uow:
            r2_req = uow.requirements.get_by_id(pid, existing_req_id)
            assert r2_req is not None
            assert r2_req.current_version == 1
            r2_ver = uow.requirements.get_current_version(pid, existing_req_id)
            assert r2_ver is not None
            assert r2_ver.version_number == 1
            r2_links = uow.evidence.list_for_requirement_version(pid, existing_ver_id)
            assert len(r2_links) == existing_links_before

        with uow_factory() as uow:
            run = uow.review_runs.get_by_id(pid, rid)
            assert run is not None
            assert run.status.value == "pending"

    def test_link_write_failure_rolls_back_requirement_and_version(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        """真实 link_to_requirement_version 调用后抛异常 → 整个 aggregate 回滚。"""
        rid = uuid4()
        with uow_factory() as uow:
            p = Project(name="p-linkfail")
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
            ev = Evidence(
                project_id=p.id,
                review_run_id=rid,
                document_id=doc.id,
                document_version_id=dv.id,
                chunk_id=uuid4(),
                chunk_index=0,
                text_snapshot="evidence",
                reference_snapshot="ref",
                source_type="pdf",
            )
            uow.evidence.create_many([ev])
            uow.commit()
            pid = p.id

        candidate = _make_candidate(evidence_ids=(ev.id,))
        catalog = RequirementCandidateCatalog(
            candidates=(candidate,),
            project_id=pid,
            review_run_id=rid,
            evidence_sufficient=True,
        )
        citation = CitationCatalog.from_evidence_list([ev], pid, rid)

        class _LinkFailWrapper:
            """Wraps real EV repo: real link, then raises. Delegates other methods."""

            def __init__(self):
                self._real = None
                self.real_link_called = False
                self.linked_batch_size = 0
                self.raised_after_real_link = False

            def _wire(self, real):
                self._real = real

            def create_many(self, *a, **kw):
                return self._real.create_many(*a, **kw)

            def get_by_id(self, *a, **kw):
                return self._real.get_by_id(*a, **kw)

            def list_by_review_run(self, *a, **kw):
                return self._real.list_by_review_run(*a, **kw)

            def list_for_requirement_version(self, *a, **kw):
                return self._real.list_for_requirement_version(*a, **kw)

            def link_to_requirement_version(self, pid, rvid, links):
                self._real.link_to_requirement_version(pid, rvid, links)
                self.real_link_called = True
                self.linked_batch_size = len(list(links))
                self.raised_after_real_link = True
                raise RuntimeError("simulated link-write failure")

        base_factory = uow_factory
        _orig_enter = SqlAlchemyUnitOfWork.__enter__
        wrapper = _LinkFailWrapper()

        def _patched_enter(self_):
            result = _orig_enter(self_)
            wrapper._wire(self_.evidence)
            object.__setattr__(self_, "_evidence", wrapper)
            return result

        SqlAlchemyUnitOfWork.__enter__ = _patched_enter
        try:
            svc = PersistRequirementCandidatesService(uow_factory=base_factory)
            extraction = ExtractionResult(
                candidate_catalog=catalog,
                citation_catalog=citation,
                canonical_evidence=(ev,),
                degradations=(),
                selected_document_version_ids=(),
            )
            with pytest.raises(RuntimeError, match="simulated link-write failure"):
                svc.execute(extraction)
        finally:
            SqlAlchemyUnitOfWork.__enter__ = _orig_enter

        assert wrapper.real_link_called is True
        assert wrapper.linked_batch_size >= 1
        assert wrapper.raised_after_real_link is True

        origin_key = _make_origin_key(candidate)
        with uow_factory() as uow:
            req = uow.requirements.find_by_origin_key(pid, rid, origin_key)
            assert req is None

        with uow_factory() as uow:
            run = uow.review_runs.get_by_id(pid, rid)
            assert run is not None
            assert run.status.value == "pending"

    def test_concurrent_same_batch_loser_retries_winner(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        """两个独立 Session 并发执行同一 batch：winner 成功，loser retry 复用。"""
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        from reqpilot.infrastructure.database.repositories.requirement_repository import (
            SqlAlchemyRequirementRepository,
        )

        rid = uuid4()
        with uow_factory() as uow:
            p = Project(name="p-concur")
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
            ev = Evidence(
                project_id=p.id,
                review_run_id=rid,
                document_id=doc.id,
                document_version_id=dv.id,
                chunk_id=uuid4(),
                chunk_index=0,
                text_snapshot="evidence",
                reference_snapshot="ref",
                source_type="pdf",
            )
            uow.evidence.create_many([ev])
            uow.commit()
            pid = p.id

        candidate = _make_candidate(evidence_ids=(ev.id,))
        catalog = RequirementCandidateCatalog(
            candidates=(candidate,),
            project_id=pid,
            review_run_id=rid,
            evidence_sufficient=True,
        )
        citation = CitationCatalog.from_evidence_list([ev], pid, rid)
        extraction = ExtractionResult(
            candidate_catalog=catalog,
            citation_catalog=citation,
            canonical_evidence=(ev,),
            degradations=(),
            selected_document_version_ids=(),
        )

        barrier = Barrier(2, timeout=10)
        results: list[object] = []

        def _worker():
            svc = PersistRequirementCandidatesService(uow_factory=uow_factory)
            try:
                r = svc.execute(extraction)
                results.append(r)
            except ConflictError:
                results.append(ConflictError("conflict"))
            except Exception as exc:
                results.append(exc)

        _orig_create = SqlAlchemyRequirementRepository.create_with_initial_version

        def _synced_create(self_, req, rv):
            barrier.wait()
            return _orig_create(self_, req, rv)

        SqlAlchemyRequirementRepository.create_with_initial_version = _synced_create
        try:
            with ThreadPoolExecutor(max_workers=2) as executor:
                f1 = executor.submit(_worker)
                f2 = executor.submit(_worker)
                f1.result(timeout=30)
                f2.result(timeout=30)
        finally:
            SqlAlchemyRequirementRepository.create_with_initial_version = _orig_create

        assert len(results) == 2
        winners = [r for r in results if isinstance(r, PersistenceResult)]
        losers = [r for r in results if isinstance(r, ConflictError)]
        t0 = type(results[0]).__name__
        t1 = type(results[1]).__name__
        assert len(winners) == 1, f"Expected 1 winner, got {len(winners)}: {t0}, {t1}"
        assert len(losers) == 1

        winner = winners[0]
        assert len(winner.bindings) == 1
        assert winner.bindings[0].created is True
        winner_req_id = winner.bindings[0].requirement_id
        winner_ver_id = winner.bindings[0].requirement_version_id

        # loser retry
        svc_retry = PersistRequirementCandidatesService(uow_factory=uow_factory)
        retry_result = svc_retry.execute(extraction)
        assert len(retry_result.bindings) == 1
        assert retry_result.bindings[0].created is False
        assert retry_result.bindings[0].requirement_id == winner_req_id
        assert retry_result.bindings[0].requirement_version_id == winner_ver_id

        # Final state: exactly 1 aggregate
        with uow_factory() as uow:
            req = uow.requirements.get_by_id(pid, winner_req_id)
            assert req is not None
            assert req.current_version == 1
            versions = uow.requirements.list_versions(pid, winner_req_id)
            assert len(versions) == 1
            assert versions[0].version_number == 1
            links = uow.evidence.list_for_requirement_version(pid, winner_ver_id)
            assert len(links) == 1

        with uow_factory() as uow:
            run = uow.review_runs.get_by_id(pid, rid)
            assert run is not None
            assert run.status.value == "pending"


# ------------------------------------------------------------------ #
# P5-B3e: execute_claimed fencing
# ------------------------------------------------------------------ #


class TestExecuteClaimed:
    def test_execute_claimed_fence_called_in_same_uow(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        """fence 与 persistence 使用同一 UoW 事务。"""
        rid = uuid4()
        with uow_factory() as uow:
            p = Project(name="p-fence-tx")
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
            run = ReviewRun(project_id=p.id, id=rid)
            uow.review_runs.create(run, [src])
            ev = Evidence(
                project_id=p.id,
                review_run_id=rid,
                document_id=doc.id,
                document_version_id=dv.id,
                chunk_id=uuid4(),
                chunk_index=0,
                text_snapshot="evidence",
                reference_snapshot="ref",
                source_type="pdf",
            )
            uow.evidence.create_many([ev])
            uow.commit()
            pid = p.id

        token = uuid4()
        with uow_factory() as uow:
            uow.review_runs.claim_for_execution(pid, rid, token, _stale_before())
            uow.commit()

        candidate = _make_candidate(evidence_ids=(ev.id,))
        catalog = RequirementCandidateCatalog(
            candidates=(candidate,),
            project_id=pid,
            review_run_id=rid,
            evidence_sufficient=True,
        )
        citation = CitationCatalog.from_evidence_list([ev], pid, rid)
        extraction = ExtractionResult(
            candidate_catalog=catalog,
            citation_catalog=citation,
            canonical_evidence=(ev,),
            degradations=(),
            selected_document_version_ids=(),
        )
        svc = PersistRequirementCandidatesService(uow_factory=uow_factory)
        result = svc.execute_claimed(extraction, token)
        assert len(result.bindings) == 1
        assert result.bindings[0].created is True

    def test_execute_claimed_stale_token_no_requirement_written(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        """fence 失败时零 Requirement/Version/link 写入。"""
        rid = uuid4()
        with uow_factory() as uow:
            p = Project(name="p-fence-stale")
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
            ev = Evidence(
                project_id=p.id,
                review_run_id=rid,
                document_id=doc.id,
                document_version_id=dv.id,
                chunk_id=uuid4(),
                chunk_index=0,
                text_snapshot="evidence",
                reference_snapshot="ref",
                source_type="pdf",
            )
            uow.evidence.create_many([ev])
            uow.commit()
            pid = p.id

        token = uuid4()
        with uow_factory() as uow:
            uow.review_runs.claim_for_execution(pid, rid, token, _stale_before())
            uow.commit()

        # 手动让 processing_started_at 变成 stale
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

        # stale takeover
        new_token = uuid4()
        with uow_factory() as uow:
            uow.review_runs.claim_for_execution(pid, rid, new_token, _stale_before())
            uow.commit()

        candidate = _make_candidate(evidence_ids=(ev.id,))
        catalog = RequirementCandidateCatalog(
            candidates=(candidate,),
            project_id=pid,
            review_run_id=rid,
            evidence_sufficient=True,
        )
        citation = CitationCatalog.from_evidence_list([ev], pid, rid)
        extraction = ExtractionResult(
            candidate_catalog=catalog,
            citation_catalog=citation,
            canonical_evidence=(ev,),
            degradations=(),
            selected_document_version_ids=(),
        )
        svc = PersistRequirementCandidatesService(uow_factory=uow_factory)
        with pytest.raises(StaleProcessingConflictError):
            svc.execute_claimed(extraction, token)

        # 无 Requirement/Version/link 写入
        with uow_factory() as uow:
            reqs = uow.requirements.list_by_project(pid)
            assert len(reqs) == 0

    def test_old_execute_still_works(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        """旧 execute 向后兼容。"""
        rid = uuid4()
        with uow_factory() as uow:
            p = Project(name="p-old-exec")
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
            ev = Evidence(
                project_id=p.id,
                review_run_id=rid,
                document_id=doc.id,
                document_version_id=dv.id,
                chunk_id=uuid4(),
                chunk_index=0,
                text_snapshot="evidence",
                reference_snapshot="ref",
                source_type="pdf",
            )
            uow.evidence.create_many([ev])
            uow.commit()
            pid = p.id

        candidate = _make_candidate(evidence_ids=(ev.id,))
        catalog = RequirementCandidateCatalog(
            candidates=(candidate,),
            project_id=pid,
            review_run_id=rid,
            evidence_sufficient=True,
        )
        citation = CitationCatalog.from_evidence_list([ev], pid, rid)
        extraction = ExtractionResult(
            candidate_catalog=catalog,
            citation_catalog=citation,
            canonical_evidence=(ev,),
            degradations=(),
            selected_document_version_ids=(),
        )
        svc = PersistRequirementCandidatesService(uow_factory=uow_factory)
        result = svc.execute(extraction)
        assert len(result.bindings) == 1
