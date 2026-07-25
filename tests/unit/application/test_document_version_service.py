"""DocumentVersionService 单元测试：使用内存 Fake Repository，不连接数据库。"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime
from uuid import UUID, uuid4

import pytest

from reqpilot.application.services.document_version_service import DocumentVersionService
from reqpilot.domain.document_versions.entity import DocumentVersion
from reqpilot.domain.documents.entity import Document
from reqpilot.domain.enums import DocumentType, SourceKind
from reqpilot.domain.errors import NotFoundError
from reqpilot.domain.projects.entity import Project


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
        return [d for d in self._data.values() if d.project_id == project_id and not d.is_deleted]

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


class FakeDocumentVersionRepository:
    def __init__(self) -> None:
        self._data: dict[tuple[UUID, UUID, UUID], DocumentVersion] = {}

    def create(self, version: DocumentVersion) -> DocumentVersion:
        self._data[(version.project_id, version.document_id, version.id)] = version
        return version

    def get_by_id(
        self, project_id: UUID, document_id: UUID, version_id: UUID
    ) -> DocumentVersion | None:
        return self._data.get((project_id, document_id, version_id))

    def list_by_document(self, project_id: UUID, document_id: UUID) -> Sequence[DocumentVersion]:
        return [
            v for (pid, did, _), v in self._data.items() if pid == project_id and did == document_id
        ]

    def max_version_number(self, project_id: UUID, document_id: UUID) -> int:
        nums = [
            v.version_number
            for (pid, did, _), v in self._data.items()
            if pid == project_id and did == document_id
        ]
        return max(nums) if nums else 0


def _make_service() -> tuple[
    DocumentVersionService,
    FakeProjectRepository,
    FakeDocumentRepository,
    FakeDocumentVersionRepository,
]:
    project_repo = FakeProjectRepository()
    document_repo = FakeDocumentRepository()
    version_repo = FakeDocumentVersionRepository()
    service = DocumentVersionService(version_repo, document_repo, project_repo)
    return service, project_repo, document_repo, version_repo


def _seed_project_and_document(
    service: DocumentVersionService,
    project_repo: FakeProjectRepository,
    document_repo: FakeDocumentRepository,
) -> tuple[Project, Document]:
    project = project_repo.create(Project(name="p"))
    document = document_repo.create(Document(project_id=project.id, title="t"))
    return project, document


def test_create_version_on_soft_deleted_project_raises() -> None:
    service, project_repo, document_repo, _ = _make_service()
    project, document = _seed_project_and_document(service, project_repo, document_repo)
    project_repo.soft_delete(project.id)
    with pytest.raises(NotFoundError):
        service.create_version(
            project_id=project.id,
            document_id=document.id,
            document_type=DocumentType.PASTED,
            source_kind=SourceKind.PASTED_TEXT,
        )


def test_create_version_on_soft_deleted_document_raises() -> None:
    service, project_repo, document_repo, _ = _make_service()
    project, document = _seed_project_and_document(service, project_repo, document_repo)
    document_repo.soft_delete(project.id, document.id)
    with pytest.raises(NotFoundError):
        service.create_version(
            project_id=project.id,
            document_id=document.id,
            document_type=DocumentType.PASTED,
            source_kind=SourceKind.PASTED_TEXT,
        )


def test_create_version_increments_number() -> None:
    service, project_repo, document_repo, _ = _make_service()
    project, document = _seed_project_and_document(service, project_repo, document_repo)
    v1 = service.create_version(
        project_id=project.id,
        document_id=document.id,
        document_type=DocumentType.PASTED,
        source_kind=SourceKind.PASTED_TEXT,
    )
    v2 = service.create_version(
        project_id=project.id,
        document_id=document.id,
        document_type=DocumentType.PASTED,
        source_kind=SourceKind.PASTED_TEXT,
    )
    assert v1.version_number == 1
    assert v2.version_number == 2


def test_get_version_on_soft_deleted_project_raises() -> None:
    service, project_repo, document_repo, _ = _make_service()
    project, document = _seed_project_and_document(service, project_repo, document_repo)
    version = service.create_version(
        project_id=project.id,
        document_id=document.id,
        document_type=DocumentType.PASTED,
        source_kind=SourceKind.PASTED_TEXT,
    )
    project_repo.soft_delete(project.id)
    with pytest.raises(NotFoundError):
        service.get_version(project.id, document.id, version.id)


def test_list_versions_on_soft_deleted_document_raises() -> None:
    service, project_repo, document_repo, _ = _make_service()
    project, document = _seed_project_and_document(service, project_repo, document_repo)
    document_repo.soft_delete(project.id, document.id)
    with pytest.raises(NotFoundError):
        service.list_versions(project.id, document.id)


def test_create_version_missing_document_raises() -> None:
    service, project_repo, _document_repo, _ = _make_service()
    project = project_repo.create(Project(name="p"))
    with pytest.raises(NotFoundError):
        service.create_version(
            project_id=project.id,
            document_id=uuid4(),
            document_type=DocumentType.PASTED,
            source_kind=SourceKind.PASTED_TEXT,
        )


def test_create_version_file_kind_with_date() -> None:
    service, project_repo, document_repo, _ = _make_service()
    project, document = _seed_project_and_document(service, project_repo, document_repo)
    version = service.create_version(
        project_id=project.id,
        document_id=document.id,
        document_type=DocumentType.PDF,
        source_kind=SourceKind.FILE,
        filename="spec.pdf",
        document_date=date(2024, 1, 2),
    )
    assert version.version_number == 1
    assert version.filename == "spec.pdf"
    assert version.document_date == date(2024, 1, 2)
