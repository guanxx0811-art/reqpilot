"""Phase 5 核心跨项目 FK 约束测试。"""

from __future__ import annotations

from collections.abc import Callable
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from reqpilot.domain.document_versions.entity import DocumentVersion
from reqpilot.domain.documents.entity import Document
from reqpilot.domain.enums import DocumentType, EvidenceRelation, SourceKind
from reqpilot.domain.projects.entity import Project
from reqpilot.infrastructure.database.models.evidence import EvidenceRecord
from reqpilot.infrastructure.database.models.requirement import RequirementRecord
from reqpilot.infrastructure.database.models.requirement_version import (
    RequirementVersionRecord,
)
from reqpilot.infrastructure.database.models.requirement_version_evidence import (
    RequirementVersionEvidenceRecord,
)
from reqpilot.infrastructure.database.models.review_run import ReviewRunRecord
from reqpilot.infrastructure.database.models.review_run_source import (
    ReviewRunSourceRecord,
)
from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork


def _seed_project(uow: SqlAlchemyUnitOfWork, name: str = "p") -> Project:
    p = Project(name=name)
    uow.projects.create(p)
    uow.commit()
    return p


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


def _constraint_name(exc: IntegrityError) -> str | None:
    diag = getattr(exc.orig, "diag", None)
    if diag is None:
        return None
    name = getattr(diag, "constraint_name", None)
    if isinstance(name, str):
        return name
    return None


class TestCrossProjectFK:
    def test_review_run_source_cross_project(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        """project A run + project B document version → FK 失败。"""
        with uow_factory() as uow:
            p_a = _seed_project(uow, "A")
            p_b = _seed_project(uow, "B")
            dv_b = _seed_doc_version(uow, p_b.id)
            run_a_id = uuid4()
            uow._session.add(ReviewRunRecord(id=run_a_id, project_id=p_a.id))
            uow._session.flush()
            uow._session.add(
                ReviewRunSourceRecord(
                    id=uuid4(),
                    project_id=p_a.id,
                    review_run_id=run_a_id,
                    document_id=dv_b.document_id,
                    document_version_id=dv_b.id,
                    ordinal=0,
                )
            )
            with pytest.raises(IntegrityError) as exc_info:
                uow._session.flush()
            assert _constraint_name(exc_info.value) == (
                "review_run_sources_project_document_version_fkey"
            )

    def test_requirement_cross_project_run(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        """project A requirement + project B run → FK 失败。"""
        with uow_factory() as uow:
            p_a = _seed_project(uow, "A")
            p_b = _seed_project(uow, "B")
            run_b_id = uuid4()
            uow._session.add(ReviewRunRecord(id=run_b_id, project_id=p_b.id))
            uow._session.flush()
            uow._session.add(
                RequirementRecord(
                    id=uuid4(),
                    project_id=p_a.id,
                    created_by_review_run_id=run_b_id,
                    origin_key="REQ-X",
                )
            )
            with pytest.raises(IntegrityError) as exc_info:
                uow._session.flush()
            assert _constraint_name(exc_info.value) == "requirements_created_by_review_run_fkey"

    def test_requirement_version_cross_project_run(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        """project A requirement + project B version → FK 失败。"""
        with uow_factory() as uow:
            p_a = _seed_project(uow, "A")
            p_b = _seed_project(uow, "B")
            run_b_id = uuid4()
            uow._session.add(ReviewRunRecord(id=run_b_id, project_id=p_b.id))
            uow._session.flush()
            req_id = uuid4()
            uow._session.add(RequirementRecord(id=req_id, project_id=p_a.id, origin_key="X"))
            uow._session.flush()
            uow._session.add(
                RequirementVersionRecord(
                    id=uuid4(),
                    project_id=p_a.id,
                    requirement_id=req_id,
                    review_run_id=run_b_id,
                    version_number=1,
                    title="T",
                    requirement_type="functional",
                    risk_level="medium",
                )
            )
            with pytest.raises(IntegrityError) as exc_info:
                uow._session.flush()
            assert _constraint_name(exc_info.value) == (
                "requirement_versions_project_review_run_fkey"
            )

    def test_evidence_cross_project_dv(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        """project A run + project B document version → FK 失败。"""
        with uow_factory() as uow:
            p_a = _seed_project(uow, "A")
            p_b = _seed_project(uow, "B")
            dv_b = _seed_doc_version(uow, p_b.id)
            run_a_id = uuid4()
            uow._session.add(ReviewRunRecord(id=run_a_id, project_id=p_a.id))
            uow._session.flush()
            uow._session.add(
                EvidenceRecord(
                    id=uuid4(),
                    project_id=p_a.id,
                    review_run_id=run_a_id,
                    document_id=dv_b.document_id,
                    document_version_id=dv_b.id,
                    chunk_id=uuid4(),
                    chunk_index=0,
                    text_snapshot="text",
                    reference_snapshot="ref",
                    source_type="pdf",
                )
            )
            with pytest.raises(IntegrityError) as exc_info:
                uow._session.flush()
            assert _constraint_name(exc_info.value) == "evidence_project_document_version_fkey"

    def test_rve_cross_project(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        """project A requirement version + project B Evidence → FK 失败。"""
        with uow_factory() as uow:
            p_a = _seed_project(uow, "A")
            p_b = _seed_project(uow, "B")
            dv_b = _seed_doc_version(uow, p_b.id)
            run_b_id = uuid4()
            uow._session.add(ReviewRunRecord(id=run_b_id, project_id=p_b.id))
            uow._session.flush()
            req_id = uuid4()
            uow._session.add(RequirementRecord(id=req_id, project_id=p_a.id, origin_key="X"))
            uow._session.flush()
            rv_id = uuid4()
            uow._session.add(
                RequirementVersionRecord(
                    id=rv_id,
                    project_id=p_a.id,
                    requirement_id=req_id,
                    version_number=1,
                    title="T",
                    requirement_type="functional",
                    risk_level="medium",
                )
            )
            uow._session.flush()
            ev_id = uuid4()
            uow._session.add(
                EvidenceRecord(
                    id=ev_id,
                    project_id=p_b.id,
                    review_run_id=run_b_id,
                    document_id=dv_b.document_id,
                    document_version_id=dv_b.id,
                    chunk_id=uuid4(),
                    chunk_index=0,
                    text_snapshot="text",
                    reference_snapshot="ref",
                    source_type="pdf",
                )
            )
            uow._session.flush()
            uow._session.add(
                RequirementVersionEvidenceRecord(
                    project_id=p_a.id,
                    requirement_version_id=rv_id,
                    evidence_id=ev_id,
                    relation=EvidenceRelation.SUPPORTS.value,
                )
            )
            with pytest.raises(IntegrityError) as exc_info:
                uow._session.flush()
            assert _constraint_name(exc_info.value) == "rve_project_evidence_fkey"

    def test_same_project_succeeds(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        """同项目合法关系全部成功。"""
        with uow_factory() as uow:
            p = _seed_project(uow, "A")
            dv = _seed_doc_version(uow, p.id)
            run_id = uuid4()
            uow._session.add(ReviewRunRecord(id=run_id, project_id=p.id))
            uow._session.flush()
            uow._session.add(
                ReviewRunSourceRecord(
                    id=uuid4(),
                    project_id=p.id,
                    review_run_id=run_id,
                    document_id=dv.document_id,
                    document_version_id=dv.id,
                    ordinal=0,
                )
            )
            uow._session.flush()
            req_id = uuid4()
            uow._session.add(
                RequirementRecord(
                    id=req_id,
                    project_id=p.id,
                    created_by_review_run_id=run_id,
                    origin_key="REQ-OK",
                )
            )
            uow._session.flush()
            rv_id = uuid4()
            uow._session.add(
                RequirementVersionRecord(
                    id=rv_id,
                    project_id=p.id,
                    requirement_id=req_id,
                    review_run_id=run_id,
                    version_number=1,
                    title="T",
                    requirement_type="functional",
                    risk_level="medium",
                )
            )
            uow._session.flush()
            ev_id = uuid4()
            uow._session.add(
                EvidenceRecord(
                    id=ev_id,
                    project_id=p.id,
                    review_run_id=run_id,
                    document_id=dv.document_id,
                    document_version_id=dv.id,
                    chunk_id=uuid4(),
                    chunk_index=0,
                    text_snapshot="text",
                    reference_snapshot="ref",
                    source_type="pdf",
                )
            )
            uow._session.flush()
            uow._session.add(
                RequirementVersionEvidenceRecord(
                    project_id=p.id,
                    requirement_version_id=rv_id,
                    evidence_id=ev_id,
                    relation=EvidenceRelation.SUPPORTS.value,
                )
            )
            # should not raise
            uow._session.flush()
