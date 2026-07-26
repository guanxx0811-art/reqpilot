"""Document 路由。"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException

from apps.api.dependencies import get_document_deletion_service, get_document_service
from apps.api.schemas.document import DocumentCreate, DocumentRead, DocumentUpdate
from apps.api.tasks import delete_document_index_task
from reqpilot.application.services.document_deletion_service import DocumentDeletionService
from reqpilot.application.services.document_service import DocumentService
from reqpilot.domain.errors import NotFoundError, ValidationError
from reqpilot.domain.sentinel import UNSET, Unset

router = APIRouter(prefix="/projects/{project_id}/documents", tags=["documents"])


def _provided_str(fields: set[str], key: str, value: str | None) -> str | Unset:
    """非空字段 PATCH 语义：未提供返回 UNSET 保持原值；显式 null 拒绝。"""
    if key not in fields:
        return UNSET
    if value is None:
        raise HTTPException(status_code=422, detail=f"{key} 不能为 null")
    return value


@router.post("", response_model=DocumentRead, status_code=201)
def create_document(
    project_id: UUID,
    payload: DocumentCreate,
    service: Annotated[DocumentService, Depends(get_document_service)],
) -> DocumentRead:
    try:
        document = service.create_document(
            project_id=project_id, title=payload.title, description=payload.description
        )
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except (ValidationError, ValueError) as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    return DocumentRead.model_validate(document)


@router.get("", response_model=list[DocumentRead])
def list_documents(
    project_id: UUID,
    service: Annotated[DocumentService, Depends(get_document_service)],
) -> list[DocumentRead]:
    try:
        documents = service.list_documents(project_id)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return [DocumentRead.model_validate(d) for d in documents]


@router.get("/{document_id}", response_model=DocumentRead)
def get_document(
    project_id: UUID,
    document_id: UUID,
    service: Annotated[DocumentService, Depends(get_document_service)],
) -> DocumentRead:
    try:
        document = service.get_document(project_id, document_id)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return DocumentRead.model_validate(document)


@router.patch("/{document_id}", response_model=DocumentRead)
def update_document(
    project_id: UUID,
    document_id: UUID,
    payload: DocumentUpdate,
    service: Annotated[DocumentService, Depends(get_document_service)],
) -> DocumentRead:
    fields = payload.model_fields_set
    try:
        document = service.update_document(
            project_id,
            document_id,
            title=_provided_str(fields, "title", payload.title),
            description=payload.description if "description" in fields else UNSET,
            status=_provided_str(fields, "status", payload.status),
        )
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except (ValidationError, ValueError) as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    return DocumentRead.model_validate(document)


@router.delete("/{document_id}", status_code=204)
def delete_document(
    project_id: UUID,
    document_id: UUID,
    service: Annotated[DocumentDeletionService, Depends(get_document_deletion_service)],
    background_tasks: BackgroundTasks,
) -> None:
    try:
        service.delete_document(project_id, document_id)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    background_tasks.add_task(delete_document_index_task, project_id, document_id)
