"""DocumentService 单元测试：使用内存 Fake Repository，不连接数据库。"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID, uuid4

import pytest

from reqpilot.application.services.document_service import DocumentService
from reqpilot.domain.documents.entity import Document
from reqpilot.domain.errors import NotFoundError
from reqpilot.domain.projects.entity import Project
from reqpilot.domain.sentinel import UNSET


class FakeProjectRepository:
    def __init__(self) -> None:
        self._data: dict[UUID, Project] = {}

    def create(self, project: Project) -> Project:
        self._data[project.id] = project
        return project

    def get_by_id(self, project_id: UUID) -> Project | None:
        return self._data.get(project_id)

    def list(self, limit: int = 50, offset: int = 0) -> Sequence[Project]:
        return list(self._data.values())[offset : offset + limit]

    def update(self, project: Project) -> Project | None:
        if project.id not in self._data:
            return None
        self._data[project.id] = project
        return project

    def soft_delete(self, project_id: UUID) -> bool:
        project = self._data.get(project_id)
        if project is None:
            return False
        project.deleted_at = datetime(2024, 1, 1)
        return True


class FakeDocumentRepository:
    def __init__(self) -> None:
        self._data: dict[tuple[UUID, UUID], Document] = {}

    def create(self, document: Document) -> Document:
        self._data[(document.project_id, document.id)] = document
        return document

    def get_by_id(self, project_id: UUID, document_id: UUID) -> Document | None:
        document = self._data.get((project_id, document_id))
        if document is None or document.is_deleted:
            return None
        return document

    def get_for_update(self, project_id: UUID, document_id: UUID) -> Document | None:
        document = self._data.get((project_id, document_id))
        if document is None or document.is_deleted:
            return None
        return document

    def list_by_project(
        self, project_id: UUID, limit: int = 50, offset: int = 0
    ) -> Sequence[Document]:
        items = [d for d in self._data.values() if d.project_id == project_id and not d.is_deleted]
        return items[offset : offset + limit]

    def update(self, project_id: UUID, document: Document) -> Document | None:
        key = (project_id, document.id)
        existing = self._data.get(key)
        if existing is None or existing.is_deleted:
            return None
        self._data[key] = document
        return document

    def soft_delete(self, project_id: UUID, document_id: UUID) -> bool:
        key = (project_id, document_id)
        document = self._data.get(key)
        if document is None or document.is_deleted:
            return False
        document.deleted_at = datetime(2024, 1, 1)
        return True


def _make_service() -> tuple[DocumentService, FakeProjectRepository, FakeDocumentRepository]:
    project_repo = FakeProjectRepository()
    document_repo = FakeDocumentRepository()
    service = DocumentService(document_repo, project_repo)
    return service, project_repo, document_repo


def test_create_document_requires_existing_project() -> None:
    service, _project_repo, _document_repo = _make_service()
    with pytest.raises(NotFoundError):
        service.create_document(project_id=uuid4(), title="t")


def test_create_document_on_soft_deleted_project_raises() -> None:
    service, project_repo, _document_repo = _make_service()
    project = project_repo.create(Project(name="p"))
    project_repo.soft_delete(project.id)
    with pytest.raises(NotFoundError):
        service.create_document(project_id=project.id, title="t")


def test_get_document_on_soft_deleted_project_raises() -> None:
    service, project_repo, document_repo = _make_service()
    project = project_repo.create(Project(name="p"))
    document = service.create_document(project_id=project.id, title="t")
    project_repo.soft_delete(project.id)
    with pytest.raises(NotFoundError):
        service.get_document(project.id, document.id)


def test_list_documents_on_soft_deleted_project_raises() -> None:
    service, project_repo, _document_repo = _make_service()
    project = project_repo.create(Project(name="p"))
    project_repo.soft_delete(project.id)
    with pytest.raises(NotFoundError):
        service.list_documents(project.id)


def test_update_document_on_soft_deleted_project_raises() -> None:
    service, project_repo, document_repo = _make_service()
    project = project_repo.create(Project(name="p"))
    document = service.create_document(project_id=project.id, title="t")
    project_repo.soft_delete(project.id)
    with pytest.raises(NotFoundError):
        service.update_document(project.id, document.id, title="new")


def test_delete_document_on_soft_deleted_project_raises() -> None:
    service, project_repo, document_repo = _make_service()
    project = project_repo.create(Project(name="p"))
    document = service.create_document(project_id=project.id, title="t")
    project_repo.soft_delete(project.id)
    with pytest.raises(NotFoundError):
        service.delete_document(project.id, document.id)


def test_update_document_title_and_description() -> None:
    service, project_repo, _document_repo = _make_service()
    project = project_repo.create(Project(name="p"))
    document = service.create_document(project_id=project.id, title="t", description="desc")
    updated = service.update_document(
        project.id, document.id, title="  new  ", description="  nd  "
    )
    assert updated.title == "new"
    assert updated.description == "nd"


def test_update_document_description_null_clears() -> None:
    service, project_repo, _document_repo = _make_service()
    project = project_repo.create(Project(name="p"))
    document = service.create_document(project_id=project.id, title="t", description="desc")
    updated = service.update_document(project.id, document.id, description=None)
    assert updated.description is None


def test_update_document_description_omitted_keeps_value() -> None:
    service, project_repo, _document_repo = _make_service()
    project = project_repo.create(Project(name="p"))
    document = service.create_document(project_id=project.id, title="t", description="desc")
    updated = service.update_document(project.id, document.id, title="new")
    assert updated.description == "desc"


def test_update_document_all_omitted_keeps_values() -> None:
    service, project_repo, _document_repo = _make_service()
    project = project_repo.create(Project(name="p"))
    document = service.create_document(project_id=project.id, title="t", description="desc")
    updated = service.update_document(
        project.id, document.id, title=UNSET, description=UNSET, status=UNSET
    )
    assert updated.title == "t"
    assert updated.description == "desc"
    assert updated.status.value == "active"


def test_get_document_cross_project_raises() -> None:
    service, project_repo, document_repo = _make_service()
    project = project_repo.create(Project(name="p"))
    document = service.create_document(project_id=project.id, title="t")
    with pytest.raises(NotFoundError):
        service.get_document(uuid4(), document.id)


def test_delete_document_already_deleted_raises() -> None:
    service, project_repo, _document_repo = _make_service()
    project = project_repo.create(Project(name="p"))
    document = service.create_document(project_id=project.id, title="t")
    service.delete_document(project.id, document.id)
    with pytest.raises(NotFoundError):
        service.delete_document(project.id, document.id)
