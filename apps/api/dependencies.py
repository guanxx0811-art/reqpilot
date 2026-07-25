"""FastAPI 依赖注入。"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from reqpilot.application.services.document_service import DocumentService
from reqpilot.application.services.document_version_service import DocumentVersionService
from reqpilot.application.services.project_service import ProjectService
from reqpilot.domain.document_versions.repository import DocumentVersionRepository
from reqpilot.domain.documents.repository import DocumentRepository
from reqpilot.domain.projects.repository import ProjectRepository
from reqpilot.infrastructure.database.repositories.document_repository import (
    SqlAlchemyDocumentRepository,
)
from reqpilot.infrastructure.database.repositories.document_version_repository import (
    SqlAlchemyDocumentVersionRepository,
)
from reqpilot.infrastructure.database.repositories.project_repository import (
    SqlAlchemyProjectRepository,
)
from reqpilot.infrastructure.database.session import get_db

SessionDep = Annotated[Session, Depends(get_db)]


def get_project_repository(session: SessionDep) -> ProjectRepository:
    return SqlAlchemyProjectRepository(session)


def get_document_repository(session: SessionDep) -> DocumentRepository:
    return SqlAlchemyDocumentRepository(session)


def get_document_version_repository(session: SessionDep) -> DocumentVersionRepository:
    return SqlAlchemyDocumentVersionRepository(session)


def get_project_service(
    project_repo: Annotated[ProjectRepository, Depends(get_project_repository)],
) -> ProjectService:
    return ProjectService(project_repo)


def get_document_service(
    document_repo: Annotated[DocumentRepository, Depends(get_document_repository)],
    project_repo: Annotated[ProjectRepository, Depends(get_project_repository)],
) -> DocumentService:
    return DocumentService(document_repo, project_repo)


def get_document_version_service(
    version_repo: Annotated[DocumentVersionRepository, Depends(get_document_version_repository)],
    document_repo: Annotated[DocumentRepository, Depends(get_document_repository)],
    project_repo: Annotated[ProjectRepository, Depends(get_project_repository)],
) -> DocumentVersionService:
    return DocumentVersionService(version_repo, document_repo, project_repo)
