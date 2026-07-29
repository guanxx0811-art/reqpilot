"""Project 路由。"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from apps.api.dependencies import get_project_service
from apps.api.schemas.project import (
    ProjectCreate,
    ProjectOverviewRead,
    ProjectRead,
    ProjectUpdate,
)
from reqpilot.application.services.project_service import ProjectService
from reqpilot.domain.errors import NotFoundError, ValidationError
from reqpilot.domain.sentinel import UNSET, Unset

router = APIRouter(prefix="/projects", tags=["projects"])


def _provided_str(fields: set[str], key: str, value: str | None) -> str | Unset:
    """非空字段 PATCH 语义：未提供返回 UNSET 保持原值；显式 null 拒绝。"""
    if key not in fields:
        return UNSET
    if value is None:
        raise HTTPException(status_code=422, detail=f"{key} 不能为 null")
    return value


def _provided_list(fields: set[str], key: str, value: list[str] | None) -> list[str] | Unset:
    """tags PATCH 语义：未提供返回 UNSET 保持原值；显式 null 拒绝。"""
    if key not in fields:
        return UNSET
    if value is None:
        raise HTTPException(status_code=422, detail=f"{key} 不能为 null")
    return value


# /overview 必须在 /{project_id} 之前声明，避免被路径参数捕获
@router.get("/overview", response_model=list[ProjectOverviewRead])
def list_project_overviews(
    service: Annotated[ProjectService, Depends(get_project_service)],
) -> list[ProjectOverviewRead]:
    overviews = service.list_project_overviews()
    return [
        ProjectOverviewRead(
            id=o.project.id,
            name=o.project.name,
            description=o.project.description,
            goal=o.project.goal,
            tags=o.project.tags,
            status=o.project.status.value,
            created_at=o.project.created_at,  # type: ignore[arg-type]
            updated_at=o.project.updated_at,  # type: ignore[arg-type]
            document_count=o.document_count,
            requirement_count=o.requirement_count,
            pending_review_count=o.pending_review_count,
            confirmed_requirement_count=o.confirmed_requirement_count,
        )
        for o in overviews
    ]


@router.post("", response_model=ProjectRead, status_code=201)
def create_project(
    payload: ProjectCreate,
    service: Annotated[ProjectService, Depends(get_project_service)],
) -> ProjectRead:
    try:
        project = service.create_project(
            name=payload.name,
            description=payload.description,
            goal=payload.goal,
            tags=payload.tags,
            status=payload.status,
        )
    except (ValidationError, ValueError) as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    return ProjectRead.model_validate(project)


@router.get("", response_model=list[ProjectRead])
def list_projects(
    service: Annotated[ProjectService, Depends(get_project_service)],
) -> list[ProjectRead]:
    projects = service.list_projects()
    return [ProjectRead.model_validate(p) for p in projects]


@router.get("/{project_id}", response_model=ProjectRead)
def get_project(
    project_id: UUID,
    service: Annotated[ProjectService, Depends(get_project_service)],
) -> ProjectRead:
    try:
        project = service.get_project(project_id)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return ProjectRead.model_validate(project)


@router.patch("/{project_id}", response_model=ProjectRead)
def update_project(
    project_id: UUID,
    payload: ProjectUpdate,
    service: Annotated[ProjectService, Depends(get_project_service)],
) -> ProjectRead:
    fields = payload.model_fields_set
    try:
        project = service.update_project(
            project_id,
            name=_provided_str(fields, "name", payload.name),
            description=payload.description if "description" in fields else UNSET,
            goal=payload.goal if "goal" in fields else UNSET,
            tags=_provided_list(fields, "tags", payload.tags),
            status=_provided_str(fields, "status", payload.status),
        )
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except (ValidationError, ValueError) as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    return ProjectRead.model_validate(project)


@router.delete("/{project_id}", status_code=204)
def delete_project(
    project_id: UUID,
    service: Annotated[ProjectService, Depends(get_project_service)],
) -> None:
    try:
        service.delete_project(project_id)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
