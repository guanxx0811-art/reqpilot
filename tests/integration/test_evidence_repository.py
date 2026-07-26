"""Evidence Repository 集成测试。"""

from __future__ import annotations

from collections.abc import Callable
from uuid import uuid4

import pytest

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
    project_id, review_run_id, dv, chunk_id=None, chunk_index=0, text="evidence text"
) -> Evidence:
    return Evidence(
        project_id=project_id,
        review_run_id=review_run_id,
        document_id=dv.document_id,
        document_version_id=dv.id,
        chunk_id=chunk_id or uuid4(),
        chunk_index=chunk_index,
        text_snapshot=text,
        reference_snapshot="ref",
        source_type="pdf",
    )


class TestEvidenceCreate:
    def test_create_many(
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
            ev1 = _make_evidence(
                p.id, run.id, dv, chunk_id=cid, chunk_index=0, text="text A"
            )
            ev2 = _make_evidence(p.id, run.id, dv, chunk_index=1, text="text B")
            result = uow.evidence.create_many([ev1, ev2])
            uow.commit()
            assert len(result) == 2

    def test_duplicate_idempotent(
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
            ev1 = _make_evidence(
                p.id, run.id, dv, chunk_id=cid, chunk_index=0, text="same text"
            )
            uow.evidence.create_many([ev1])
            uow.commit()

            ev2 = _make_evidence(
                p.id, run.id, dv, chunk_id=cid, chunk_index=0, text="same text"
            )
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
            ev1 = _make_evidence(
                p.id, run.id, dv, chunk_id=cid, chunk_index=0, text="text A"
            )
            uow.evidence.create_many([ev1])
            uow.commit()

            ev2 = _make_evidence(
                p.id, run.id, dv, chunk_id=cid, chunk_index=0, text="text B diff"
            )
            with pytest.raises(ConflictError):
                uow.evidence.create_many([ev2])

    def test_list_by_review_run(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = Project(name="p")
            uow.projects.create(p)
            uow.commit()
            dv = _seed_doc_version(uow, p.id)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()

            ev1 = _make_evidence(p.id, run.id, dv, chunk_index=2, text="text C")
            ev2 = _make_evidence(p.id, run.id, dv, chunk_index=0, text="text A")
            ev3 = _make_evidence(p.id, run.id, dv, chunk_index=1, text="text B")
            uow.evidence.create_many([ev1, ev2, ev3])
            uow.commit()

            result = uow.evidence.list_by_review_run(p.id, run.id)
            assert len(result) == 3
            assert result[0].chunk_index == 0
            assert result[1].chunk_index == 1
            assert result[2].chunk_index == 2


class TestEvidenceLink:
    def test_link_and_list(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = Project(name="p")
            uow.projects.create(p)
            uow.commit()
            dv = _seed_doc_version(uow, p.id)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            req = Requirement(project_id=p.id, origin_key="REQ-LINK-1")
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

    def test_link_idempotent(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = Project(name="p")
            uow.projects.create(p)
            uow.commit()
            dv = _seed_doc_version(uow, p.id)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            req = Requirement(project_id=p.id, origin_key="REQ-LINK-2")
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
            req = Requirement(project_id=p.id, origin_key="REQ-LINK-3")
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
