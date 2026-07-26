"""摄入 API：上传、粘贴文本、retry_index。"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, UploadFile

from apps.api.dependencies import (
    get_document_version_service,
    get_ingestion_api_service,
)
from apps.api.schemas.ingestion import IngestionVersionRead, PasteCreate
from apps.api.tasks import process_version_task, retry_index_task
from reqpilot.application.services.document_version_service import DocumentVersionService
from reqpilot.application.services.ingestion_api_service import IngestionApiService
from reqpilot.domain.errors import NotFoundError, StorageError, ValidationError
from reqpilot.infrastructure.config import get_settings

router = APIRouter(
    prefix="/projects/{project_id}/documents/{document_id}/versions",
    tags=["ingestion"],
)

_CHUNK = 64 * 1024


async def _read_with_limit(file: UploadFile, max_size: int) -> bytes:
    chunks: list[bytes] = []
    total = 0
    try:
        while True:
            chunk = await file.read(_CHUNK)
            if not chunk:
                break
            total += len(chunk)
            if total > max_size:
                raise HTTPException(status_code=413, detail="文件超过最大上传限制")
            chunks.append(chunk)
        return b"".join(chunks)
    finally:
        await file.close()


@router.post("/upload", response_model=IngestionVersionRead, status_code=202)
async def upload_version(
    project_id: UUID,
    document_id: UUID,
    file: UploadFile,
    service: Annotated[IngestionApiService, Depends(get_ingestion_api_service)],
    background_tasks: BackgroundTasks,
) -> IngestionVersionRead:
    settings = get_settings()
    data = await _read_with_limit(file, settings.max_upload_size)
    try:
        version = service.create_file_version(
            project_id=project_id,
            document_id=document_id,
            filename=file.filename or "upload",
            data=data,
        )
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except (ValidationError, ValueError) as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except StorageError:
        raise HTTPException(status_code=500, detail="storage_write_failed") from None
    background_tasks.add_task(process_version_task, version.id)
    return IngestionVersionRead.model_validate(version)


@router.post("/paste", response_model=IngestionVersionRead, status_code=202)
def paste_version(
    project_id: UUID,
    document_id: UUID,
    payload: PasteCreate,
    service: Annotated[IngestionApiService, Depends(get_ingestion_api_service)],
    background_tasks: BackgroundTasks,
) -> IngestionVersionRead:
    settings = get_settings()
    if len(payload.text.encode("utf-8")) > settings.max_upload_size:
        raise HTTPException(status_code=413, detail="文本超过最大字节数")
    try:
        version = service.create_pasted_version(
            project_id=project_id, document_id=document_id, text=payload.text
        )
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except (ValidationError, ValueError) as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except StorageError:
        raise HTTPException(status_code=500, detail="storage_write_failed") from None
    background_tasks.add_task(process_version_task, version.id)
    return IngestionVersionRead.model_validate(version)


@router.post(
    "/{version_id}/retry-index",
    response_model=IngestionVersionRead,
    status_code=202,
)
def retry_index(
    project_id: UUID,
    document_id: UUID,
    version_id: UUID,
    service: Annotated[DocumentVersionService, Depends(get_document_version_service)],
    background_tasks: BackgroundTasks,
) -> IngestionVersionRead:
    try:
        version = service.get_version(project_id, document_id, version_id)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    background_tasks.add_task(retry_index_task, version_id)
    return IngestionVersionRead.model_validate(version)
