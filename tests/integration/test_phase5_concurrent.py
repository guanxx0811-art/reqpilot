"""Phase 5 真并发测试——独立 physical connection + pg_backend_pid + 严格异常。

每个 worker 在 barrier 前 checkout PostgreSQL connection 并记录 pg_backend_pid()。
任何未预期的异常直接使测试失败，不被静默吞掉。
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4

from alembic.config import Config as AlembicConfig
from sqlalchemy import create_engine, text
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
from reqpilot.domain.errors import ConflictError, IllegalStateTransitionError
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

Outcome = Literal["success", "illegal_transition", "conflict"]


@dataclass(frozen=True, slots=True)
class WorkerResult:
    worker: str
    backend_pid: int
    outcome: Outcome
    persisted_id: UUID | None = None
    token: UUID | None = None


# ---- helpers ----


def _stale_before() -> datetime:
    return datetime.now(UTC) - _STALE


def _setup_db(isolated_database_url: str):
    cfg = AlembicConfig("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", isolated_database_url)
    command.upgrade(cfg, "head")
    engine = create_engine(isolated_database_url, future=True)
    return engine, sessionmaker(bind=engine, class_=Session, expire_on_commit=False, future=True)


def _get_backend_pid(session: Session) -> int:
    return session.execute(text("SELECT pg_backend_pid()")).scalar_one()


def _run_two_workers(
    factory: Callable[[], Session],
    worker_fn: Callable[[str, threading.Barrier], WorkerResult],
) -> tuple[WorkerResult, WorkerResult]:
    barrier = threading.Barrier(2)
    with ThreadPoolExecutor(max_workers=2) as executor:
        f_a = executor.submit(worker_fn, "A", barrier)
        f_b = executor.submit(worker_fn, "B", barrier)
        r_a = f_a.result(timeout=10)
        r_b = f_b.result(timeout=10)
    assert r_a.backend_pid != r_b.backend_pid, (
        "两个 worker 应使用不同 PostgreSQL backend connection"
    )
    return r_a, r_b


def _seed_project(sess: Session) -> UUID:
    p = Project(name="p")
    SqlAlchemyProjectRepository(sess).create(p)
    sess.commit()
    return p.id


def _seed_document_version(sess: Session, project_id: UUID) -> DocumentVersion:
    doc = Document(project_id=project_id, title="d")
    SqlAlchemyDocumentRepository(sess).create(doc)
    sess.commit()
    dv = DocumentVersion(
        project_id=project_id,
        document_id=doc.id,
        document_type=DocumentType.TXT,
        source_kind=SourceKind.FILE,
        version_number=1,
        filename="t.txt",
    )
    SqlAlchemyDocumentVersionRepository(sess).create(dv)
    sess.commit()
    return dv


def _seed_review_run(sess: Session, project_id: UUID) -> UUID:
    run = ReviewRun.for_create(project_id=project_id)
    SqlAlchemyReviewRunRepository(sess).create(run, [])
    sess.commit()
    return run.id


# ---- tests ----


class TestRealConcurrentClaim:
    def test_two_workers_claim_only_one_succeeds(self, isolated_database_url: str) -> None:
        engine, factory = _setup_db(isolated_database_url)
        s = factory()
        try:
            pid = _seed_project(s)
            rid = _seed_review_run(s, pid)
        finally:
            s.close()

        tokens: dict[str, UUID] = {"A": uuid4(), "B": uuid4()}

        def _worker(label: str, barrier: threading.Barrier) -> WorkerResult:
            s = factory()
            try:
                backend_pid = _get_backend_pid(s)
                token = tokens[label]
                barrier.wait(timeout=5)
                repo = SqlAlchemyReviewRunRepository(s)
                claimed = repo.claim_for_execution(pid, rid, token, _stale_before())
                s.commit()
                return WorkerResult(
                    worker=label,
                    backend_pid=backend_pid,
                    outcome="success",
                    token=claimed.processing_token,
                )
            except IllegalStateTransitionError:
                s.rollback()
                return WorkerResult(
                    worker=label,
                    backend_pid=backend_pid,
                    outcome="illegal_transition",
                )
            except BaseException:
                s.rollback()
                raise
            finally:
                s.close()

        r_a, r_b = _run_two_workers(factory, _worker)

        assert {r_a.outcome, r_b.outcome} == {"success", "illegal_transition"}
        winner = r_a if r_a.outcome == "success" else r_b
        loser = r_b if r_a.outcome == "success" else r_a
        assert winner.token is not None
        assert loser.token is None

        v = factory()
        try:
            final = SqlAlchemyReviewRunRepository(v).get_by_id(pid, rid)
            assert final is not None
            assert final.status.value == "running"
            assert final.processing_token == winner.token
        finally:
            v.close()
        engine.dispose()


class TestRealConcurrentAppendVersion:
    def test_two_workers_append_only_one_succeeds(self, isolated_database_url: str) -> None:
        engine, factory = _setup_db(isolated_database_url)
        s = factory()
        try:
            pid = _seed_project(s)
            req = Requirement(project_id=pid, origin_key="REQ-C")
            rv1 = RequirementVersion(
                project_id=pid,
                requirement_id=req.id,
                version_number=1,
                title="V1",
                requirement_type=RequirementType.FUNCTIONAL,
            )
            SqlAlchemyRequirementRepository(s).create_with_initial_version(req, rv1)
            s.commit()
            rid = req.id
        finally:
            s.close()

        def _worker(label: str, barrier: threading.Barrier) -> WorkerResult:
            s = factory()
            try:
                backend_pid = _get_backend_pid(s)
                barrier.wait(timeout=5)
                rv = RequirementVersion(
                    project_id=pid,
                    requirement_id=rid,
                    version_number=2,
                    title=f"V2-{label}",
                    requirement_type=RequirementType.FUNCTIONAL,
                )
                appended = SqlAlchemyRequirementRepository(s).append_version(rv)
                s.commit()
                return WorkerResult(
                    worker=label,
                    backend_pid=backend_pid,
                    outcome="success",
                    persisted_id=appended.id,
                )
            except ConflictError:
                s.rollback()
                return WorkerResult(
                    worker=label,
                    backend_pid=backend_pid,
                    outcome="conflict",
                )
            except BaseException:
                s.rollback()
                raise
            finally:
                s.close()

        r_a, r_b = _run_two_workers(factory, _worker)

        assert {r_a.outcome, r_b.outcome} == {"success", "conflict"}
        winner = r_a if r_a.outcome == "success" else r_b
        assert winner.persisted_id is not None

        v = factory()
        try:
            updated = SqlAlchemyRequirementRepository(v).get_by_id(pid, rid)
            assert updated is not None
            assert updated.current_version == 2
            versions = SqlAlchemyRequirementRepository(v).list_versions(pid, rid)
            assert len(versions) == 2
            # winner.persisted_id 指向真实存在的 version
            assert any(ver.id == winner.persisted_id for ver in versions)
        finally:
            v.close()
        engine.dispose()


class TestRealConcurrentEvidence:
    def test_two_workers_same_snapshot_both_succeed(self, isolated_database_url: str) -> None:
        engine, factory = _setup_db(isolated_database_url)
        s = factory()
        try:
            pid = _seed_project(s)
            dv = _seed_document_version(s, pid)
            rid = _seed_review_run(s, pid)
        finally:
            s.close()

        cid = uuid4()

        def _make_ev() -> Evidence:
            return Evidence(
                project_id=pid,
                review_run_id=rid,
                document_id=dv.document_id,
                document_version_id=dv.id,
                chunk_id=cid,
                chunk_index=0,
                text_snapshot="same",
                reference_snapshot="ref",
                source_type="pdf",
            )

        def _worker(label: str, barrier: threading.Barrier) -> WorkerResult:
            s = factory()
            try:
                backend_pid = _get_backend_pid(s)
                barrier.wait(timeout=5)
                ev = _make_ev()
                created = SqlAlchemyEvidenceRepository(s).create_many([ev])
                s.commit()
                return WorkerResult(
                    worker=label,
                    backend_pid=backend_pid,
                    outcome="success",
                    persisted_id=created[0].id,
                )
            except BaseException:
                s.rollback()
                raise
            finally:
                s.close()

        r_a, r_b = _run_two_workers(factory, _worker)

        assert r_a.outcome == "success"
        assert r_b.outcome == "success"
        assert r_a.persisted_id == r_b.persisted_id

        v = factory()
        try:
            all_ev = SqlAlchemyEvidenceRepository(v).list_by_review_run(pid, rid)
            matching = [e for e in all_ev if e.chunk_id == cid]
            assert len(matching) == 1
        finally:
            v.close()
        engine.dispose()

    def test_two_workers_different_snapshot_one_fails(self, isolated_database_url: str) -> None:
        engine, factory = _setup_db(isolated_database_url)
        s = factory()
        try:
            pid = _seed_project(s)
            dv = _seed_document_version(s, pid)
            rid = _seed_review_run(s, pid)
        finally:
            s.close()
        cid = uuid4()

        def _worker(label: str, barrier: threading.Barrier) -> WorkerResult:
            s = factory()
            try:
                backend_pid = _get_backend_pid(s)
                ev = Evidence(
                    project_id=pid,
                    review_run_id=rid,
                    document_id=dv.document_id,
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
                return WorkerResult(
                    worker=label,
                    backend_pid=backend_pid,
                    outcome="success",
                    persisted_id=created[0].id,
                )
            except ConflictError:
                s.rollback()
                return WorkerResult(
                    worker=label,
                    backend_pid=backend_pid,
                    outcome="conflict",
                )
            except BaseException:
                s.rollback()
                raise
            finally:
                s.close()

        r_a, r_b = _run_two_workers(factory, _worker)

        assert {r_a.outcome, r_b.outcome} == {"success", "conflict"}
        winner = r_a if r_a.outcome == "success" else r_b
        assert winner.persisted_id is not None

        v = factory()
        try:
            all_ev = SqlAlchemyEvidenceRepository(v).list_by_review_run(pid, rid)
            matching = [e for e in all_ev if e.chunk_id == cid]
            assert len(matching) == 1
        finally:
            v.close()
        engine.dispose()


class TestRealConcurrentLink:
    def test_two_workers_same_relation_both_succeed(self, isolated_database_url: str) -> None:
        engine, factory = _setup_db(isolated_database_url)
        s = factory()
        try:
            pid = _seed_project(s)
            dv = _seed_document_version(s, pid)
            rid = _seed_review_run(s, pid)

            req = Requirement(project_id=pid, origin_key="LK-1")
            rv = RequirementVersion(
                project_id=pid,
                requirement_id=req.id,
                version_number=1,
                title="T",
                requirement_type=RequirementType.FUNCTIONAL,
            )
            SqlAlchemyRequirementRepository(s).create_with_initial_version(req, rv)
            s.commit()

            ev = Evidence(
                project_id=pid,
                review_run_id=rid,
                document_id=dv.document_id,
                document_version_id=dv.id,
                chunk_id=uuid4(),
                chunk_index=0,
                text_snapshot="t",
                reference_snapshot="r",
                source_type="pdf",
            )
            SqlAlchemyEvidenceRepository(s).create_many([ev])
            s.commit()
            rvid, evid = rv.id, ev.id
        finally:
            s.close()

        def _worker(label: str, barrier: threading.Barrier) -> WorkerResult:
            s = factory()
            try:
                backend_pid = _get_backend_pid(s)
                link = RequirementVersionEvidence(
                    project_id=pid,
                    requirement_version_id=rvid,
                    evidence_id=evid,
                    relation=EvidenceRelation.SUPPORTS,
                )
                barrier.wait(timeout=5)
                SqlAlchemyEvidenceRepository(s).link_to_requirement_version(pid, rvid, [link])
                s.commit()
                return WorkerResult(
                    worker=label,
                    backend_pid=backend_pid,
                    outcome="success",
                )
            except BaseException:
                s.rollback()
                raise
            finally:
                s.close()

        r_a, r_b = _run_two_workers(factory, _worker)

        assert r_a.outcome == "success"
        assert r_b.outcome == "success"

        v = factory()
        try:
            links = SqlAlchemyEvidenceRepository(v).list_for_requirement_version(pid, rvid)
            assert len(links) == 1
        finally:
            v.close()
        engine.dispose()

    def test_two_workers_different_relation_one_fails(self, isolated_database_url: str) -> None:
        engine, factory = _setup_db(isolated_database_url)
        s = factory()
        try:
            pid = _seed_project(s)
            dv = _seed_document_version(s, pid)
            rid = _seed_review_run(s, pid)

            req = Requirement(project_id=pid, origin_key="LK-2")
            rv = RequirementVersion(
                project_id=pid,
                requirement_id=req.id,
                version_number=1,
                title="T",
                requirement_type=RequirementType.FUNCTIONAL,
            )
            SqlAlchemyRequirementRepository(s).create_with_initial_version(req, rv)
            s.commit()

            ev = Evidence(
                project_id=pid,
                review_run_id=rid,
                document_id=dv.document_id,
                document_version_id=dv.id,
                chunk_id=uuid4(),
                chunk_index=0,
                text_snapshot="t",
                reference_snapshot="r",
                source_type="pdf",
            )
            SqlAlchemyEvidenceRepository(s).create_many([ev])
            s.commit()
            rvid, evid = rv.id, ev.id
        finally:
            s.close()

        def _worker(label: str, barrier: threading.Barrier, rel: EvidenceRelation) -> WorkerResult:
            s = factory()
            try:
                backend_pid = _get_backend_pid(s)
                link = RequirementVersionEvidence(
                    project_id=pid,
                    requirement_version_id=rvid,
                    evidence_id=evid,
                    relation=rel,
                )
                barrier.wait(timeout=5)
                SqlAlchemyEvidenceRepository(s).link_to_requirement_version(pid, rvid, [link])
                s.commit()
                return WorkerResult(
                    worker=label,
                    backend_pid=backend_pid,
                    outcome="success",
                )
            except ConflictError:
                s.rollback()
                return WorkerResult(
                    worker=label,
                    backend_pid=backend_pid,
                    outcome="conflict",
                )
            except BaseException:
                s.rollback()
                raise
            finally:
                s.close()

        barrier = threading.Barrier(2)
        with ThreadPoolExecutor(max_workers=2) as executor:
            f_a = executor.submit(_worker, "A", barrier, EvidenceRelation.SUPPORTS)
            f_b = executor.submit(_worker, "B", barrier, EvidenceRelation.REFUTES)
            r_a = f_a.result(timeout=10)
            r_b = f_b.result(timeout=10)
        assert r_a.backend_pid != r_b.backend_pid

        assert {r_a.outcome, r_b.outcome} == {"success", "conflict"}

        v = factory()
        try:
            links = SqlAlchemyEvidenceRepository(v).list_for_requirement_version(pid, rvid)
            assert len(links) == 1
            _, rel = links[0]
            winner = r_a if r_a.outcome == "success" else r_b
            if winner.outcome == "success":
                expected = (
                    EvidenceRelation.SUPPORTS if winner.worker == "A" else EvidenceRelation.REFUTES
                )
                assert rel == expected
        finally:
            v.close()
        engine.dispose()
