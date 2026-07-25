"""DocumentVersion 路由。"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from apps.api.dependencies import get_document_version_service
from apps.api.schemas.document_version import DocumentVersionCreate, DocumentVersionRead
from reqpilot.application.services.document_version_service import DocumentVersionService
from reqpilot.domain.enums import DocumentType, SourceKind
from reqpilot.domain.errors import ConflictError, NotFoundError, ValidationError

router = APIRouter(
    prefix="/projects/{project_id}/documents/{document_id}/versions",
    tags=["document_versions"],
)


@router.post("", response_model=DocumentVersionRead, status_code=201)
def create_version(
    project_id: UUID,
    document_id: UUID,
    payload: DocumentVersionCreate,
    service: Annotated[DocumentVersionService, Depends(get_document_version_service)],
) -> DocumentVersionRead:
    try:
        version = service.create_version(
            project_id=project_id,
            document_id=document_id,
            document_type=DocumentType(payload.document_type),
            source_kind=SourceKind(payload.source_kind),
            filename=payload.filename,
            document_date=payload.document_date,
        )
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ConflictError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except (ValidationError, ValueError) as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    return DocumentVersionRead.model_validate(version)


@router.get("", response_model=list[DocumentVersionRead])
def list_versions(
    project_id: UUID,
    document_id: UUID,
    service: Annotated[DocumentVersionService, Depends(get_document_version_service)],
) -> list[DocumentVersionRead]:
    try:
        versions = service.list_versions(project_id, document_id)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return [DocumentVersionRead.model_validate(v) for v in versions]


@router.get("/{version_id}", response_model=DocumentVersionRead)
def get_version(
    project_id: UUID,
    document_id: UUID,
    version_id: UUID,
    service: Annotated[DocumentVersionService, Depends(get_document_version_service)],
) -> DocumentVersionRead:
    try:
        version = service.get_version(project_id, document_id, version_id)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return DocumentVersionRead.model_validate(version)
