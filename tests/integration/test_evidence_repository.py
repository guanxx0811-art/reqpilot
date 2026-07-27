"""Evidence Repository 集成测试。"""

from __future__ import annotations

from collections.abc import Callable
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session, sessionmaker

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
from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork


def _seed_doc_version(uow: SqlAlchemyUnitOfWork, project_id) -> DocumentVersion:
    doc = Document(project_id=project_id, title="test-doc")
    uow.documents.create(doc)
    uow.commit()
    dv = DocumentVersion(
        project_id=project_id,
        document_id=doc.id,
        document_type=DocumentType.TXT,
        source_kind=SourceKind.FILE,
        version_number=1,
        filename="test.txt",
    )
    uow.document_versions.create(dv)
    uow.commit()
    return dv


def _make_evidence(
    project_id, review_run_id, dv, chunk_id=None, chunk_index=0, text="ev text", **kw
) -> Evidence:
    return Evidence(
        project_id=project_id,
        review_run_id=review_run_id,
        document_id=dv.document_id,
        document_version_id=dv.id,
        chunk_id=chunk_id or uuid4(),
        chunk_index=chunk_index,
        text_snapshot=text,
        reference_snapshot=kw.get("reference_snapshot", "ref"),
        source_type=kw.get("source_type", "pdf"),
        page_number=kw.get("page_number"),
        slide_number=kw.get("slide_number"),
        sheet_name=kw.get("sheet_name"),
        cell_range=kw.get("cell_range"),
        heading_path=kw.get("heading_path", ()),
    )


class TestEvidenceCreate:
    def test_create_many(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        with uow_factory() as uow:
            p = Project(name="p")
            uow.projects.create(p)
            uow.commit()
            dv = _seed_doc_version(uow, p.id)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()

            cid = uuid4()
            ev1 = _make_evidence(p.id, run.id, dv, chunk_id=cid, chunk_index=0, text="text A")
            ev2 = _make_evidence(p.id, run.id, dv, chunk_index=1, text="text B")
            result = uow.evidence.create_many([ev1, ev2])
            uow.commit()
            assert len(result) == 2

    def test_duplicate_idempotent(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        with uow_factory() as uow:
            p = Project(name="p")
            uow.projects.create(p)
            uow.commit()
            dv = _seed_doc_version(uow, p.id)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            cid = uuid4()
            ev1 = _make_evidence(p.id, run.id, dv, chunk_id=cid, chunk_index=0, text="same")
            uow.evidence.create_many([ev1])
            uow.commit()
            ev2 = _make_evidence(p.id, run.id, dv, chunk_id=cid, chunk_index=0, text="same")
            result = uow.evidence.create_many([ev2])
            uow.commit()
            assert len(result) == 1

    def test_duplicate_conflicting_raises(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = Project(name="p")
            uow.projects.create(p)
            uow.commit()
            dv = _seed_doc_version(uow, p.id)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            cid = uuid4()
            ev1 = _make_evidence(p.id, run.id, dv, chunk_id=cid, text="text A")
            uow.evidence.create_many([ev1])
            uow.commit()
            ev2 = _make_evidence(p.id, run.id, dv, chunk_id=cid, text="text B diff")
            with pytest.raises(ConflictError):
                uow.evidence.create_many([ev2])

    def test_list_by_review_run_sorted(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = Project(name="p")
            uow.projects.create(p)
            uow.commit()
            dv = _seed_doc_version(uow, p.id)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            ev2 = _make_evidence(p.id, run.id, dv, chunk_index=0, text="C")
            ev1 = _make_evidence(p.id, run.id, dv, chunk_index=1, text="A")
            ev3 = _make_evidence(p.id, run.id, dv, chunk_index=1, text="B")
            uow.evidence.create_many([ev1, ev2, ev3])
            uow.commit()
            result = uow.evidence.list_by_review_run(p.id, run.id)
            assert len(result) == 3
            assert result[0].chunk_index == 0
            assert result[1].chunk_index == 1
            assert result[2].chunk_index == 1

    # ---- 完整快照比较 ——

    def test_source_type_diff_raises(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        with uow_factory() as uow:
            p = Project(name="p")
            uow.projects.create(p)
            uow.commit()
            dv = _seed_doc_version(uow, p.id)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            cid = uuid4()
            ev1 = _make_evidence(p.id, run.id, dv, chunk_id=cid, source_type="pdf")
            uow.evidence.create_many([ev1])
            uow.commit()
            ev2 = _make_evidence(p.id, run.id, dv, chunk_id=cid, source_type="docx")
            with pytest.raises(ConflictError):
                uow.evidence.create_many([ev2])

    def test_page_number_diff_raises(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        with uow_factory() as uow:
            p = Project(name="p")
            uow.projects.create(p)
            uow.commit()
            dv = _seed_doc_version(uow, p.id)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            cid = uuid4()
            ev1 = _make_evidence(p.id, run.id, dv, chunk_id=cid, page_number=1)
            uow.evidence.create_many([ev1])
            uow.commit()
            ev2 = _make_evidence(p.id, run.id, dv, chunk_id=cid, page_number=2)
            with pytest.raises(ConflictError):
                uow.evidence.create_many([ev2])

    def test_heading_path_diff_raises(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = Project(name="p")
            uow.projects.create(p)
            uow.commit()
            dv = _seed_doc_version(uow, p.id)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            cid = uuid4()
            ev1 = _make_evidence(p.id, run.id, dv, chunk_id=cid, heading_path=("A",))
            uow.evidence.create_many([ev1])
            uow.commit()
            ev2 = _make_evidence(p.id, run.id, dv, chunk_id=cid, heading_path=("B",))
            with pytest.raises(ConflictError):
                uow.evidence.create_many([ev2])

    # ---- 并发安全 ——

    def test_concurrent_same_snapshot(self, db_connection, db_session) -> None:
        """两个独立 Session 并发创建相同 snapshot：两者都成功，只有一行。"""
        from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork

        factory1 = sessionmaker(
            bind=db_connection,
            class_=Session,
            future=True,
            join_transaction_mode="create_savepoint",
        )
        factory2 = sessionmaker(
            bind=db_connection,
            class_=Session,
            future=True,
            join_transaction_mode="create_savepoint",
        )

        with SqlAlchemyUnitOfWork(factory1) as uow:
            p = Project(name="p")
            uow.projects.create(p)
            uow.commit()
            dv = _seed_doc_version(uow, p.id)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            pid, rid, _dvid = p.id, run.id, dv.id

        cid = uuid4()
        ev_same = _make_evidence(pid, rid, dv, chunk_id=cid, chunk_index=0, text="same")

        uow1 = SqlAlchemyUnitOfWork(factory1)
        uow2 = SqlAlchemyUnitOfWork(factory2)
        with uow1, uow2:
            uow1.evidence.create_many([ev_same])
            uow1.commit()
            uow2.evidence.create_many([ev_same])
            uow2.commit()

        factory3 = sessionmaker(
            bind=db_connection,
            class_=Session,
            future=True,
            join_transaction_mode="create_savepoint",
        )
        with SqlAlchemyUnitOfWork(factory3) as verify:
            all_ev = verify.evidence.list_by_review_run(pid, rid)
            matching = [e for e in all_ev if e.chunk_id == cid]
            assert len(matching) == 1

    def test_concurrent_different_snapshot(self, db_connection, db_session) -> None:
        """两个独立 Session 并发创建不同 snapshot：一个成功，另一个 ConflictError。"""
        factory1 = sessionmaker(
            bind=db_connection,
            class_=Session,
            future=True,
            join_transaction_mode="create_savepoint",
        )
        factory2 = sessionmaker(
            bind=db_connection,
            class_=Session,
            future=True,
            join_transaction_mode="create_savepoint",
        )

        with SqlAlchemyUnitOfWork(factory1) as uow:
            p = Project(name="p")
            uow.projects.create(p)
            uow.commit()
            dv = _seed_doc_version(uow, p.id)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            pid, rid = p.id, run.id

        cid = uuid4()
        ev_a = _make_evidence(pid, rid, dv, chunk_id=cid, chunk_index=0, text="text A")
        ev_b = _make_evidence(pid, rid, dv, chunk_id=cid, chunk_index=0, text="text B")

        uow1 = SqlAlchemyUnitOfWork(factory1)
        uow2 = SqlAlchemyUnitOfWork(factory2)
        error_raised = False
        with uow1, uow2:
            uow1.evidence.create_many([ev_a])
            uow1.commit()
            try:
                uow2.evidence.create_many([ev_b])
                uow2.commit()
            except ConflictError:
                error_raised = True

        assert error_raised
        factory3 = sessionmaker(
            bind=db_connection,
            class_=Session,
            future=True,
            join_transaction_mode="create_savepoint",
        )
        with SqlAlchemyUnitOfWork(factory3) as verify:
            all_ev = verify.evidence.list_by_review_run(pid, rid)
            matching = [e for e in all_ev if e.chunk_id == cid]
            assert len(matching) == 1


class TestEvidenceLink:
    def test_link_and_list(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        with uow_factory() as uow:
            p = Project(name="p")
            uow.projects.create(p)
            uow.commit()
            dv = _seed_doc_version(uow, p.id)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            req = Requirement(project_id=p.id, origin_key="REQ-L-1")
            rv = RequirementVersion(
                project_id=p.id,
                requirement_id=req.id,
                version_number=1,
                title="T",
                requirement_type=RequirementType.FUNCTIONAL,
            )
            uow.requirements.create_with_initial_version(req, rv)
            uow.commit()
            ev = _make_evidence(p.id, run.id, dv)
            uow.evidence.create_many([ev])
            uow.commit()
            link = RequirementVersionEvidence(
                project_id=p.id,
                requirement_version_id=rv.id,
                evidence_id=ev.id,
                relation=EvidenceRelation.SUPPORTS,
            )
            uow.evidence.link_to_requirement_version(p.id, rv.id, [link])
            uow.commit()
            result = uow.evidence.list_for_requirement_version(p.id, rv.id)
            assert len(result) == 1
            _, rel = result[0]
            assert rel is EvidenceRelation.SUPPORTS

    def test_link_idempotent(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        with uow_factory() as uow:
            p = Project(name="p")
            uow.projects.create(p)
            uow.commit()
            dv = _seed_doc_version(uow, p.id)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            req = Requirement(project_id=p.id, origin_key="REQ-L-2")
            rv = RequirementVersion(
                project_id=p.id,
                requirement_id=req.id,
                version_number=1,
                title="T",
                requirement_type=RequirementType.FUNCTIONAL,
            )
            uow.requirements.create_with_initial_version(req, rv)
            uow.commit()
            ev = _make_evidence(p.id, run.id, dv)
            uow.evidence.create_many([ev])
            uow.commit()
            link = RequirementVersionEvidence(
                project_id=p.id,
                requirement_version_id=rv.id,
                evidence_id=ev.id,
                relation=EvidenceRelation.SUPPORTS,
            )
            uow.evidence.link_to_requirement_version(p.id, rv.id, [link])
            uow.commit()
            uow.evidence.link_to_requirement_version(p.id, rv.id, [link])
            uow.commit()
            result = uow.evidence.list_for_requirement_version(p.id, rv.id)
            assert len(result) == 1

    def test_conflicting_relation_raises(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = Project(name="p")
            uow.projects.create(p)
            uow.commit()
            dv = _seed_doc_version(uow, p.id)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            req = Requirement(project_id=p.id, origin_key="REQ-L-3")
            rv = RequirementVersion(
                project_id=p.id,
                requirement_id=req.id,
                version_number=1,
                title="T",
                requirement_type=RequirementType.FUNCTIONAL,
            )
            uow.requirements.create_with_initial_version(req, rv)
            uow.commit()
            ev = _make_evidence(p.id, run.id, dv)
            uow.evidence.create_many([ev])
            uow.commit()
            link1 = RequirementVersionEvidence(
                project_id=p.id,
                requirement_version_id=rv.id,
                evidence_id=ev.id,
                relation=EvidenceRelation.SUPPORTS,
            )
            uow.evidence.link_to_requirement_version(p.id, rv.id, [link1])
            uow.commit()
            link2 = RequirementVersionEvidence(
                project_id=p.id,
                requirement_version_id=rv.id,
                evidence_id=ev.id,
                relation=EvidenceRelation.REFUTES,
            )
            with pytest.raises(ConflictError, match="relation 冲突"):
                uow.evidence.link_to_requirement_version(p.id, rv.id, [link2])

    def test_link_project_id_mismatch(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = Project(name="p")
            uow.projects.create(p)
            uow.commit()
            dv = _seed_doc_version(uow, p.id)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            req = Requirement(project_id=p.id, origin_key="REQ-L-4")
            rv = RequirementVersion(
                project_id=p.id,
                requirement_id=req.id,
                version_number=1,
                title="T",
                requirement_type=RequirementType.FUNCTIONAL,
            )
            uow.requirements.create_with_initial_version(req, rv)
            uow.commit()
            ev = _make_evidence(p.id, run.id, dv)
            uow.evidence.create_many([ev])
            uow.commit()
            link = RequirementVersionEvidence(
                project_id=uuid4(),  # 不一致
                requirement_version_id=rv.id,
                evidence_id=ev.id,
                relation=EvidenceRelation.SUPPORTS,
            )
            with pytest.raises(ValueError, match="project_id.*不一致"):
                uow.evidence.link_to_requirement_version(p.id, rv.id, [link])

    def test_link_version_id_mismatch(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = Project(name="p")
            uow.projects.create(p)
            uow.commit()
            dv = _seed_doc_version(uow, p.id)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            req = Requirement(project_id=p.id, origin_key="REQ-L-5")
            rv = RequirementVersion(
                project_id=p.id,
                requirement_id=req.id,
                version_number=1,
                title="T",
                requirement_type=RequirementType.FUNCTIONAL,
            )
            uow.requirements.create_with_initial_version(req, rv)
            uow.commit()
            ev = _make_evidence(p.id, run.id, dv)
            uow.evidence.create_many([ev])
            uow.commit()
            link = RequirementVersionEvidence(
                project_id=p.id,
                requirement_version_id=uuid4(),  # 不一致
                evidence_id=ev.id,
                relation=EvidenceRelation.SUPPORTS,
            )
            with pytest.raises(ValueError, match="requirement_version_id.*不一致"):
                uow.evidence.link_to_requirement_version(p.id, rv.id, [link])

    def test_list_sort_order_stable(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        with uow_factory() as uow:
            p = Project(name="p")
            uow.projects.create(p)
            uow.commit()
            dv = _seed_doc_version(uow, p.id)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            req = Requirement(project_id=p.id, origin_key="REQ-L-6")
            rv = RequirementVersion(
                project_id=p.id,
                requirement_id=req.id,
                version_number=1,
                title="T",
                requirement_type=RequirementType.FUNCTIONAL,
            )
            uow.requirements.create_with_initial_version(req, rv)
            uow.commit()
            ev1 = _make_evidence(p.id, run.id, dv, chunk_index=2, text="C")
            ev2 = _make_evidence(p.id, run.id, dv, chunk_index=0, text="A")
            ev3 = _make_evidence(p.id, run.id, dv, chunk_index=0, text="B")
            uow.evidence.create_many([ev1, ev2, ev3])
            uow.commit()
            links = [
                RequirementVersionEvidence(
                    project_id=p.id,
                    requirement_version_id=rv.id,
                    evidence_id=e.id,
                    relation=EvidenceRelation.SUPPORTS,
                )
                for e in [ev1, ev2, ev3]
            ]
            uow.evidence.link_to_requirement_version(p.id, rv.id, links)
            uow.commit()
            result = uow.evidence.list_for_requirement_version(p.id, rv.id)
            assert len(result) == 3
            # 按 chunk_index ASC, id ASC
            assert result[0][0].chunk_index == 0
            assert result[1][0].chunk_index == 0
            assert result[2][0].chunk_index == 2
