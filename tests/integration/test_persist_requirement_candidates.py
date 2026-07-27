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
    PersistRequirementCandidatesService,
    _make_origin_key,
)
from reqpilot.domain.document_versions.entity import DocumentVersion
from reqpilot.domain.documents.entity import Document
from reqpilot.domain.enums import DocumentType, EvidenceRelation, SourceKind
from reqpilot.domain.errors import ConflictError, NotFoundError
from reqpilot.domain.evidence.entity import Evidence
from reqpilot.domain.projects.entity import Project
from reqpilot.domain.reviews.entity import ReviewRun, ReviewRunSource
from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork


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
