"""数据库 CHECK 与外键约束测试。"""

from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from reqpilot.infrastructure.database.models.document import DocumentRecord
from reqpilot.infrastructure.database.models.document_version import DocumentVersionRecord
from reqpilot.infrastructure.database.models.project import ProjectRecord


def _seed_project_document(session: Session) -> tuple[ProjectRecord, DocumentRecord]:
    p = ProjectRecord(id=uuid4(), name="p")
    session.add(p)
    session.flush()
    d = DocumentRecord(id=uuid4(), project_id=p.id, title="d")
    session.add(d)
    session.flush()
    return p, d


def test_project_status_check(db_session: Session) -> None:
    with pytest.raises(IntegrityError):
        db_session.add(ProjectRecord(id=uuid4(), name="p", status="invalid"))
        db_session.flush()


def test_document_status_check(db_session: Session) -> None:
    p = ProjectRecord(id=uuid4(), name="p")
    db_session.add(p)
    db_session.flush()
    with pytest.raises(IntegrityError):
        db_session.add(DocumentRecord(id=uuid4(), project_id=p.id, title="d", status="invalid"))
        db_session.flush()


def test_version_number_check(db_session: Session) -> None:
    _, d = _seed_project_document(db_session)
    with pytest.raises(IntegrityError):
        db_session.add(
            DocumentVersionRecord(
                id=uuid4(),
                project_id=d.project_id,
                document_id=d.id,
                version_number=0,
                document_type="pdf",
                source_kind="file",
                filename="a.pdf",
            )
        )
        db_session.flush()


def test_source_kind_file_requires_filename_check(db_session: Session) -> None:
    _, d = _seed_project_document(db_session)
    with pytest.raises(IntegrityError):
        db_session.add(
            DocumentVersionRecord(
                id=uuid4(),
                project_id=d.project_id,
                document_id=d.id,
                version_number=1,
                document_type="pdf",
                source_kind="file",
                filename=None,
            )
        )
        db_session.flush()


def test_source_kind_pasted_text_requires_pasted_type_check(db_session: Session) -> None:
    _, d = _seed_project_document(db_session)
    with pytest.raises(IntegrityError):
        db_session.add(
            DocumentVersionRecord(
                id=uuid4(),
                project_id=d.project_id,
                document_id=d.id,
                version_number=1,
                document_type="pdf",
                source_kind="pasted_text",
            )
        )
        db_session.flush()


def test_unique_document_version(db_session: Session) -> None:
    p, d = _seed_project_document(db_session)
    db_session.add(
        DocumentVersionRecord(
            id=uuid4(),
            project_id=p.id,
            document_id=d.id,
            version_number=1,
            document_type="pdf",
            source_kind="file",
            filename="a.pdf",
        )
    )
    db_session.flush()
    with pytest.raises(IntegrityError):
        db_session.add(
            DocumentVersionRecord(
                id=uuid4(),
                project_id=p.id,
                document_id=d.id,
                version_number=1,
                document_type="pdf",
                source_kind="file",
                filename="b.pdf",
            )
        )
        db_session.flush()
