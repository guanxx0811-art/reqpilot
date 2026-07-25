"""DocumentVersionRepository 集成测试。"""

from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from reqpilot.domain.document_versions.entity import DocumentVersion
from reqpilot.domain.documents.entity import Document
from reqpilot.domain.enums import DocumentType, SourceKind
from reqpilot.domain.errors import ConflictError
from reqpilot.domain.projects.entity import Project
from reqpilot.infrastructure.database.repositories.document_repository import (
    SqlAlchemyDocumentRepository,
)
from reqpilot.infrastructure.database.repositories.document_version_repository import (
    SqlAlchemyDocumentVersionRepository,
)
from reqpilot.infrastructure.database.repositories.project_repository import (
    SqlAlchemyProjectRepository,
)


def _seed(db_session: object) -> tuple[Project, Document]:
    project_repo = SqlAlchemyProjectRepository(db_session)  # type: ignore[arg-type]
    doc_repo = SqlAlchemyDocumentRepository(db_session)  # type: ignore[arg-type]
    p = project_repo.create(Project(name="p"))
    d = doc_repo.create(Document(project_id=p.id, title="d"))
    return p, d


def _make_version(project_id: object, document_id: object, number: int) -> DocumentVersion:
    return DocumentVersion(
        project_id=project_id,  # type: ignore[arg-type]
        document_id=document_id,  # type: ignore[arg-type]
        document_type=DocumentType.PDF,
        source_kind=SourceKind.FILE,
        version_number=number,
        filename=f"a{number}.pdf",
    )


def test_max_version_number_starts_zero(db_session: object) -> None:
    p, d = _seed(db_session)
    repo = SqlAlchemyDocumentVersionRepository(db_session)  # type: ignore[arg-type]
    assert repo.max_version_number(p.id, d.id) == 0


def test_create_and_list_ordered(db_session: object) -> None:
    p, d = _seed(db_session)
    repo = SqlAlchemyDocumentVersionRepository(db_session)  # type: ignore[arg-type]
    v1 = repo.create(_make_version(p.id, d.id, 1))
    v2 = repo.create(_make_version(p.id, d.id, 2))
    versions = repo.list_by_document(p.id, d.id)
    assert [v.version_number for v in versions] == [1, 2]
    assert repo.max_version_number(p.id, d.id) == 2
    assert v1.version_number == 1
    assert v2.version_number == 2


def test_unique_version_number_conflict(db_session: object) -> None:
    p, d = _seed(db_session)
    repo = SqlAlchemyDocumentVersionRepository(db_session)  # type: ignore[arg-type]
    repo.create(_make_version(p.id, d.id, 1))
    with pytest.raises(ConflictError):
        repo.create(_make_version(p.id, d.id, 1))


def test_cross_project_version_rejected_by_composite_fk(db_session: object) -> None:
    project_repo = SqlAlchemyProjectRepository(db_session)  # type: ignore[arg-type]
    doc_repo = SqlAlchemyDocumentRepository(db_session)  # type: ignore[arg-type]
    repo = SqlAlchemyDocumentVersionRepository(db_session)  # type: ignore[arg-type]
    p1 = project_repo.create(Project(name="p1"))
    p2 = project_repo.create(Project(name="p2"))
    d1 = doc_repo.create(Document(project_id=p1.id, title="d1"))
    with pytest.raises((IntegrityError, ConflictError)):
        repo.create(
            DocumentVersion(
                project_id=p2.id,
                document_id=d1.id,
                document_type=DocumentType.PDF,
                source_kind=SourceKind.FILE,
                version_number=1,
                filename="a.pdf",
            )
        )


def test_get_by_id_scoped(db_session: object) -> None:
    p, d = _seed(db_session)
    repo = SqlAlchemyDocumentVersionRepository(db_session)  # type: ignore[arg-type]
    v = repo.create(_make_version(p.id, d.id, 1))
    assert repo.get_by_id(p.id, d.id, v.id) is not None
    assert repo.get_by_id(p.id, uuid4(), v.id) is None
