"""DocumentVersionService。"""

from __future__ import annotations

from datetime import date
from uuid import UUID, uuid4

from reqpilot.domain.document_versions.entity import DocumentVersion
from reqpilot.domain.document_versions.repository import DocumentVersionRepository
from reqpilot.domain.documents.repository import DocumentRepository
from reqpilot.domain.enums import DocumentType, SourceKind
from reqpilot.domain.errors import NotFoundError
from reqpilot.domain.projects.repository import ProjectRepository


class DocumentVersionService:
    def __init__(
        self,
        version_repo: DocumentVersionRepository,
        document_repo: DocumentRepository,
        project_repo: ProjectRepository,
    ) -> None:
        self._version_repo = version_repo
        self._doc_repo = document_repo
        self._project_repo = project_repo

    def _require_project(self, project_id: UUID) -> None:
        """确认 Project 存在且未软删除；否则统一抛 NotFoundError。"""
        project = self._project_repo.get_by_id(project_id)
        if project is None or project.is_deleted:
            raise NotFoundError(f"Project {project_id} 不存在")

    def _require_document(self, project_id: UUID, document_id: UUID) -> None:
        """确认 Document 存在且未软删除；否则统一抛 NotFoundError。"""
        document = self._doc_repo.get_by_id(project_id, document_id)
        if document is None or document.is_deleted:
            raise NotFoundError(f"Document {document_id} 不存在")

    def create_version(
        self,
        *,
        project_id: UUID,
        document_id: UUID,
        document_type: DocumentType,
        source_kind: SourceKind,
        filename: str | None = None,
        document_date: date | None = None,
    ) -> DocumentVersion:
        self._require_project(project_id)
        document = self._doc_repo.get_for_update(project_id, document_id)
        if document is None or document.is_deleted:
            raise NotFoundError(f"Document {document_id} 不存在")
        max_version = self._version_repo.max_version_number(project_id, document_id)
        version = DocumentVersion(
            id=uuid4(),
            project_id=project_id,
            document_id=document_id,
            document_type=document_type,
            source_kind=source_kind,
            version_number=max_version + 1,
            filename=filename,
            document_date=document_date,
        )
        return self._version_repo.create(version)

    def get_version(self, project_id: UUID, document_id: UUID, version_id: UUID) -> DocumentVersion:
        self._require_project(project_id)
        self._require_document(project_id, document_id)
        version = self._version_repo.get_by_id(project_id, document_id, version_id)
        if version is None:
            raise NotFoundError(f"Version {version_id} 不存在")
        return version

    def list_versions(self, project_id: UUID, document_id: UUID) -> list[DocumentVersion]:
        self._require_project(project_id)
        self._require_document(project_id, document_id)
        return list(self._version_repo.list_by_document(project_id, document_id))
