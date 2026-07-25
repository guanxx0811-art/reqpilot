"""DocumentRepository 集成测试。"""

from __future__ import annotations

from reqpilot.domain.documents.entity import Document
from reqpilot.domain.projects.entity import Project
from reqpilot.infrastructure.database.repositories.document_repository import (
    SqlAlchemyDocumentRepository,
)
from reqpilot.infrastructure.database.repositories.project_repository import (
    SqlAlchemyProjectRepository,
)


def test_create_and_get(db_session: object) -> None:
    project_repo = SqlAlchemyProjectRepository(db_session)  # type: ignore[arg-type]
    doc_repo = SqlAlchemyDocumentRepository(db_session)  # type: ignore[arg-type]
    project = project_repo.create(Project(name="p"))
    document = doc_repo.create(Document(project_id=project.id, title="d"))
    fetched = doc_repo.get_by_id(project.id, document.id)
    assert fetched is not None
    assert fetched.title == "d"


def test_project_id_isolation(db_session: object) -> None:
    project_repo = SqlAlchemyProjectRepository(db_session)  # type: ignore[arg-type]
    doc_repo = SqlAlchemyDocumentRepository(db_session)  # type: ignore[arg-type]
    p1 = project_repo.create(Project(name="p1"))
    p2 = project_repo.create(Project(name="p2"))
    doc_repo.create(Document(project_id=p1.id, title="d1"))
    assert len(doc_repo.list_by_project(p1.id)) == 1
    assert len(doc_repo.list_by_project(p2.id)) == 0
    document = doc_repo.create(Document(project_id=p1.id, title="d2"))
    assert doc_repo.get_by_id(p2.id, document.id) is None


def test_soft_delete_excludes(db_session: object) -> None:
    project_repo = SqlAlchemyProjectRepository(db_session)  # type: ignore[arg-type]
    doc_repo = SqlAlchemyDocumentRepository(db_session)  # type: ignore[arg-type]
    p = project_repo.create(Project(name="p"))
    d = doc_repo.create(Document(project_id=p.id, title="d"))
    assert doc_repo.soft_delete(p.id, d.id) is True
    assert doc_repo.get_by_id(p.id, d.id) is None
    assert len(doc_repo.list_by_project(p.id)) == 0
