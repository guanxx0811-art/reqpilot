"""DocumentService。"""

from __future__ import annotations

from uuid import UUID, uuid4

from reqpilot.domain.documents.entity import Document
from reqpilot.domain.documents.repository import DocumentRepository
from reqpilot.domain.enums import DocumentStatus
from reqpilot.domain.errors import NotFoundError
from reqpilot.domain.projects.entity import Project
from reqpilot.domain.projects.repository import ProjectRepository
from reqpilot.domain.sentinel import UNSET, Unset


class DocumentService:
    def __init__(
        self,
        document_repo: DocumentRepository,
        project_repo: ProjectRepository,
    ) -> None:
        self._doc_repo = document_repo
        self._project_repo = project_repo

    def _require_project(self, project_id: UUID) -> Project:
        """确认 Project 存在且未软删除；否则统一抛 NotFoundError。"""
        project = self._project_repo.get_by_id(project_id)
        if project is None or project.is_deleted:
            raise NotFoundError(f"Project {project_id} 不存在")
        return project

    def create_document(
        self,
        *,
        project_id: UUID,
        title: str,
        description: str | None = None,
    ) -> Document:
        self._require_project(project_id)
        document = Document(
            id=uuid4(),
            project_id=project_id,
            title=title,
            description=description,
        )
        return self._doc_repo.create(document)

    def get_document(self, project_id: UUID, document_id: UUID) -> Document:
        self._require_project(project_id)
        document = self._doc_repo.get_by_id(project_id, document_id)
        if document is None or document.is_deleted:
            raise NotFoundError(f"Document {document_id} 不存在")
        return document

    def list_documents(self, project_id: UUID) -> list[Document]:
        self._require_project(project_id)
        return list(self._doc_repo.list_by_project(project_id))

    def update_document(
        self,
        project_id: UUID,
        document_id: UUID,
        *,
        title: str | Unset = UNSET,
        description: str | None | Unset = UNSET,
        status: str | Unset = UNSET,
    ) -> Document:
        self._require_project(project_id)
        document = self._doc_repo.get_by_id(project_id, document_id)
        if document is None or document.is_deleted:
            raise NotFoundError(f"Document {document_id} 不存在")
        status_enum = DocumentStatus(status) if not isinstance(status, Unset) else UNSET
        document.update(title=title, description=description, status=status_enum)
        updated = self._doc_repo.update(project_id, document)
        if updated is None:
            raise NotFoundError(f"Document {document_id} 不存在")
        return updated

    def delete_document(self, project_id: UUID, document_id: UUID) -> None:
        self._require_project(project_id)
        deleted = self._doc_repo.soft_delete(project_id, document_id)
        if not deleted:
            raise NotFoundError(f"Document {document_id} 不存在")
