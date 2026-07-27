"""Phase 5 真并发测试——独立 physical connection + ThreadPoolExecutor。"""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from alembic.config import Config as AlembicConfig
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from reqpilot.domain.document_versions.entity import DocumentVersion
from reqpilot.domain.documents.entity import Document
from reqpilot.domain.enums import (
    DocumentType,
    EvidenceRelation,
    RequirementType,
    SourceKind,
)
from reqpilot.domain.errors import ConflictError
from reqpilot.domain.evidence.entity import Evidence, RequirementVersionEvidence
from reqpilot.domain.projects.entity import Project
from reqpilot.domain.requirements.entity import Requirement, RequirementVersion
from reqpilot.domain.reviews.entity import ReviewRun
from reqpilot.infrastructure.database.repositories.document_repository import (
    SqlAlchemyDocumentRepository,
)
from reqpilot.infrastructure.database.repositories.document_version_repository import (
    SqlAlchemyDocumentVersionRepository,
)
from reqpilot.infrastructure.database.repositories.evidence_repository import (
    SqlAlchemyEvidenceRepository,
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

_STALE = timedelta(minutes=5)


def _stale_before() -> datetime:
    return datetime.now(UTC) - _STALE


def _setup_db(isolated_database_url: str):
    cfg = AlembicConfig("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", isolated_database_url)
    command.upgrade(cfg, "head")
    engine = create_engine(isolated_database_url, future=True)
    return engine, sessionmaker(bind=engine, class_=Session, expire_on_commit=False, future=True)


class TestRealConcurrentClaim:
    def test_two_workers_claim_pending_only_one_succeeds(self, isolated_database_url: str) -> None:
        engine, factory = _setup_db(isolated_database_url)
        sess = factory()
        try:
            p = Project(name="p")
            SqlAlchemyProjectRepository(sess).create(p)
            sess.commit()
            pid = p.id

            run = ReviewRun.for_create(project_id=pid)
            SqlAlchemyReviewRunRepository(sess).create(run, [])
            sess.commit()
            rid = run.id
        finally:
            sess.close()

        barrier = threading.Barrier(2)
        results: list[str] = []
        errors: list[Exception] = []

        def _claim_worker(label: str) -> None:
            s = factory()
            try:
                token = uuid4()
                barrier.wait(timeout=5)
                repo = SqlAlchemyReviewRunRepository(s)
                claimed = repo.claim_for_execution(pid, rid, token, _stale_before())
                s.commit()
                results.append(f"{label}:{claimed.processing_token}")
            except Exception as exc:
                s.rollback()
                errors.append(exc)
            finally:
                s.close()

        with ThreadPoolExecutor(max_workers=2) as executor:
            f1 = executor.submit(_claim_worker, "A")
            f2 = executor.submit(_claim_worker, "B")
            f1.result(timeout=10)
            f2.result(timeout=10)

        assert len(results) == 1
        assert len(errors) == 1

        verify = factory()
        try:
            final = SqlAlchemyReviewRunRepository(verify).get_by_id(pid, rid)
            assert final is not None
            assert final.status.value == "running"
        finally:
            verify.close()
        engine.dispose()


class TestRealConcurrentAppendVersion:
    def test_two_workers_append_version_only_one_succeeds(self, isolated_database_url: str) -> None:
        engine, factory = _setup_db(isolated_database_url)
        sess = factory()
        try:
            p = Project(name="p")
            SqlAlchemyProjectRepository(sess).create(p)
            sess.commit()
            req = Requirement(project_id=p.id, origin_key="REQ-C")
            rv1 = RequirementVersion(
                project_id=p.id,
                requirement_id=req.id,
                version_number=1,
                title="V1",
                requirement_type=RequirementType.FUNCTIONAL,
            )
            SqlAlchemyRequirementRepository(sess).create_with_initial_version(req, rv1)
            sess.commit()
            pid, rid = p.id, req.id
        finally:
            sess.close()

        barrier = threading.Barrier(2)
        results: list[str] = []
        errors: list[Exception] = []

        def _append_worker(label: str) -> None:
            s = factory()
            try:
                rv = RequirementVersion(
                    project_id=pid,
                    requirement_id=rid,
                    version_number=2,
                    title=f"V2-{label}",
                    requirement_type=RequirementType.FUNCTIONAL,
                )
                barrier.wait(timeout=5)
                SqlAlchemyRequirementRepository(s).append_version(rv)
                s.commit()
                results.append(label)
            except ConflictError as e:
                s.rollback()
                errors.append(e)
            except Exception as e:
                s.rollback()
                errors.append(e)
            finally:
                s.close()

        with ThreadPoolExecutor(max_workers=2) as executor:
            f1 = executor.submit(_append_worker, "A")
            f2 = executor.submit(_append_worker, "B")
            f1.result(timeout=10)
            f2.result(timeout=10)

        assert len(results) == 1
        assert len(errors) == 1
        assert isinstance(errors[0], ConflictError)

        verify = factory()
        try:
            updated = SqlAlchemyRequirementRepository(verify).get_by_id(pid, rid)
            assert updated is not None
            assert updated.current_version == 2
            versions = SqlAlchemyRequirementRepository(verify).list_versions(pid, rid)
            assert len(versions) == 2
        finally:
            verify.close()
        engine.dispose()


class TestRealConcurrentEvidence:
    def test_two_workers_same_snapshot_both_succeed(self, isolated_database_url: str) -> None:
        engine, factory = _setup_db(isolated_database_url)
        sess = factory()
        try:
            p = Project(name="p")
            SqlAlchemyProjectRepository(sess).create(p)
            sess.commit()
            pid = p.id

            doc = Document(project_id=pid, title="d")
            SqlAlchemyDocumentRepository(sess).create(doc)
            sess.commit()
            dv = DocumentVersion(
                project_id=pid,
                document_id=doc.id,
                document_type=DocumentType.TXT,
                source_kind=SourceKind.FILE,
                version_number=1,
                filename="t.txt",
            )
            SqlAlchemyDocumentVersionRepository(sess).create(dv)
            sess.commit()

            run = ReviewRun.for_create(project_id=pid)
            SqlAlchemyReviewRunRepository(sess).create(run, [])
            sess.commit()
            rid = run.id
        finally:
            sess.close()

        cid = uuid4()

        def _make_ev() -> Evidence:
            return Evidence(
                project_id=pid,
                review_run_id=rid,
                document_id=doc.id,
                document_version_id=dv.id,
                chunk_id=cid,
                chunk_index=0,
                text_snapshot="same",
                reference_snapshot="ref",
                source_type="pdf",
            )

        barrier = threading.Barrier(2)
        results: list[str] = []

        def _worker() -> None:
            s = factory()
            try:
                ev = _make_ev()
                barrier.wait(timeout=5)
                created = SqlAlchemyEvidenceRepository(s).create_many([ev])
                s.commit()
                results.append(str(created[0].id))
            except Exception:
                s.rollback()
            finally:
                s.close()

        with ThreadPoolExecutor(max_workers=2) as executor:
            f1 = executor.submit(_worker)
            f2 = executor.submit(_worker)
            f1.result(timeout=10)
            f2.result(timeout=10)

        assert len(results) == 2
        assert results[0] == results[1]

        verify = factory()
        try:
            all_ev = SqlAlchemyEvidenceRepository(verify).list_by_review_run(pid, rid)
            matching = [e for e in all_ev if e.chunk_id == cid]
            assert len(matching) == 1
        finally:
            verify.close()
        engine.dispose()

    def test_two_workers_different_snapshot_one_fails(self, isolated_database_url: str) -> None:
        engine, factory = _setup_db(isolated_database_url)
        sess = factory()
        try:
            p = Project(name="p")
            SqlAlchemyProjectRepository(sess).create(p)
            sess.commit()
            pid = p.id

            doc = Document(project_id=pid, title="d")
            SqlAlchemyDocumentRepository(sess).create(doc)
            sess.commit()
            dv = DocumentVersion(
                project_id=pid,
                document_id=doc.id,
                document_type=DocumentType.TXT,
                source_kind=SourceKind.FILE,
                version_number=1,
                filename="t.txt",
            )
            SqlAlchemyDocumentVersionRepository(sess).create(dv)
            sess.commit()

            run = ReviewRun.for_create(project_id=pid)
            SqlAlchemyReviewRunRepository(sess).create(run, [])
            sess.commit()
            rid = run.id
        finally:
            sess.close()

        cid = uuid4()
        barrier = threading.Barrier(2)
        results: list[str] = []
        errors: list[Exception] = []

        def _worker(label: str) -> None:
            s = factory()
            try:
                ev = Evidence(
                    project_id=pid,
                    review_run_id=rid,
                    document_id=doc.id,
                    document_version_id=dv.id,
                    chunk_id=cid,
                    chunk_index=0,
                    text_snapshot=f"text_{label}",
                    reference_snapshot="ref",
                    source_type="pdf",
                )
                barrier.wait(timeout=5)
                created = SqlAlchemyEvidenceRepository(s).create_many([ev])
                s.commit()
                results.append(str(created[0].id))
            except ConflictError as e:
                s.rollback()
                errors.append(e)
            except Exception:
                s.rollback()
            finally:
                s.close()

        with ThreadPoolExecutor(max_workers=2) as executor:
            f1 = executor.submit(_worker, "A")
            f2 = executor.submit(_worker, "B")
            f1.result(timeout=10)
            f2.result(timeout=10)

        assert len(results) == 1
        assert len(errors) == 1
        assert isinstance(errors[0], ConflictError)

        verify = factory()
        try:
            all_ev = SqlAlchemyEvidenceRepository(verify).list_by_review_run(pid, rid)
            matching = [e for e in all_ev if e.chunk_id == cid]
            assert len(matching) == 1
        finally:
            verify.close()
        engine.dispose()


class TestRealConcurrentLink:
    def test_two_workers_same_relation_both_succeed(self, isolated_database_url: str) -> None:
        engine, factory = _setup_db(isolated_database_url)
        sess = factory()
        try:
            p = Project(name="p")
            SqlAlchemyProjectRepository(sess).create(p)
            sess.commit()
            pid = p.id

            doc = Document(project_id=pid, title="d")
            SqlAlchemyDocumentRepository(sess).create(doc)
            sess.commit()
            dv = DocumentVersion(
                project_id=pid,
                document_id=doc.id,
                document_type=DocumentType.TXT,
                source_kind=SourceKind.FILE,
                version_number=1,
                filename="t.txt",
            )
            SqlAlchemyDocumentVersionRepository(sess).create(dv)
            sess.commit()

            run = ReviewRun.for_create(project_id=pid)
            SqlAlchemyReviewRunRepository(sess).create(run, [])
            sess.commit()

            req = Requirement(project_id=pid, origin_key="LK-1")
            rv = RequirementVersion(
                project_id=pid,
                requirement_id=req.id,
                version_number=1,
                title="T",
                requirement_type=RequirementType.FUNCTIONAL,
            )
            SqlAlchemyRequirementRepository(sess).create_with_initial_version(req, rv)
            sess.commit()

            ev = Evidence(
                project_id=pid,
                review_run_id=run.id,
                document_id=doc.id,
                document_version_id=dv.id,
                chunk_id=uuid4(),
                chunk_index=0,
                text_snapshot="t",
                reference_snapshot="r",
                source_type="pdf",
            )
            SqlAlchemyEvidenceRepository(sess).create_many([ev])
            sess.commit()
            rvid, evid = rv.id, ev.id
        finally:
            sess.close()

        barrier = threading.Barrier(2)
        results: list[str] = []

        def _worker() -> None:
            s = factory()
            try:
                link = RequirementVersionEvidence(
                    project_id=pid,
                    requirement_version_id=rvid,
                    evidence_id=evid,
                    relation=EvidenceRelation.SUPPORTS,
                )
                barrier.wait(timeout=5)
                SqlAlchemyEvidenceRepository(s).link_to_requirement_version(pid, rvid, [link])
                s.commit()
                results.append("ok")
            except Exception:
                s.rollback()
            finally:
                s.close()

        with ThreadPoolExecutor(max_workers=2) as executor:
            f1 = executor.submit(_worker)
            f2 = executor.submit(_worker)
            f1.result(timeout=10)
            f2.result(timeout=10)

        assert len(results) == 2

        verify = factory()
        try:
            links = SqlAlchemyEvidenceRepository(verify).list_for_requirement_version(pid, rvid)
            assert len(links) == 1
        finally:
            verify.close()
        engine.dispose()

    def test_two_workers_different_relation_one_fails(self, isolated_database_url: str) -> None:
        engine, factory = _setup_db(isolated_database_url)
        sess = factory()
        try:
            p = Project(name="p")
            SqlAlchemyProjectRepository(sess).create(p)
            sess.commit()
            pid = p.id

            doc = Document(project_id=pid, title="d")
            SqlAlchemyDocumentRepository(sess).create(doc)
            sess.commit()
            dv = DocumentVersion(
                project_id=pid,
                document_id=doc.id,
                document_type=DocumentType.TXT,
                source_kind=SourceKind.FILE,
                version_number=1,
                filename="t.txt",
            )
            SqlAlchemyDocumentVersionRepository(sess).create(dv)
            sess.commit()

            run = ReviewRun.for_create(project_id=pid)
            SqlAlchemyReviewRunRepository(sess).create(run, [])
            sess.commit()

            req = Requirement(project_id=pid, origin_key="LK-2")
            rv = RequirementVersion(
                project_id=pid,
                requirement_id=req.id,
                version_number=1,
                title="T",
                requirement_type=RequirementType.FUNCTIONAL,
            )
            SqlAlchemyRequirementRepository(sess).create_with_initial_version(req, rv)
            sess.commit()

            ev = Evidence(
                project_id=pid,
                review_run_id=run.id,
                document_id=doc.id,
                document_version_id=dv.id,
                chunk_id=uuid4(),
                chunk_index=0,
                text_snapshot="t",
                reference_snapshot="r",
                source_type="pdf",
            )
            SqlAlchemyEvidenceRepository(sess).create_many([ev])
            sess.commit()
            rvid, evid = rv.id, ev.id
        finally:
            sess.close()

        barrier = threading.Barrier(2)
        results: list[str] = []
        errors: list[Exception] = []

        def _worker(relation: EvidenceRelation) -> None:
            s = factory()
            try:
                link = RequirementVersionEvidence(
                    project_id=pid,
                    requirement_version_id=rvid,
                    evidence_id=evid,
                    relation=relation,
                )
                barrier.wait(timeout=5)
                SqlAlchemyEvidenceRepository(s).link_to_requirement_version(pid, rvid, [link])
                s.commit()
                results.append("ok")
            except ConflictError as e:
                s.rollback()
                errors.append(e)
            except Exception:
                s.rollback()
            finally:
                s.close()

        with ThreadPoolExecutor(max_workers=2) as executor:
            f1 = executor.submit(_worker, EvidenceRelation.SUPPORTS)
            f2 = executor.submit(_worker, EvidenceRelation.REFUTES)
            f1.result(timeout=10)
            f2.result(timeout=10)

        assert len(results) == 1
        assert len(errors) == 1
        assert isinstance(errors[0], ConflictError)

        verify = factory()
        try:
            links = SqlAlchemyEvidenceRepository(verify).list_for_requirement_version(pid, rvid)
            assert len(links) == 1
        finally:
            verify.close()
        engine.dispose()
