"""Brainstorm API Router——Phase 10B1-A 会话、消息和 SkillRun 端点。"""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from apps.api.dependencies import (
    get_brainstorm_session_service,
    get_skill_run_service,
    get_uow_factory,
)
from apps.api.schemas.brainstorm import (
    BrainstormMessageCreate,
    BrainstormMessageRead,
    BrainstormSessionBindProject,
    BrainstormSessionCreate,
    BrainstormSessionRead,
    BrainstormSessionUpdate,
    SkillRunRead,
    SkillRunStart,
)
from reqpilot.application.services.brainstorm_session_service import (
    BrainstormSessionService,
)
from reqpilot.application.services.skill_run_service import SkillRunService
from reqpilot.domain.brainstorm.entity import BrainstormSession, SkillRun
from reqpilot.domain.enums import BrainstormMessageRole
from reqpilot.domain.errors import (
    NotFoundError,
    RequestIdPayloadConflictError,
    SessionAlreadyBoundError,
    SessionNotFoundError,
    SkillRunAlreadyActiveError,
    SkillRunNotCancellableError,
    SkillRunNotFoundError,
)

router = APIRouter(prefix="/brainstorm", tags=["brainstorm"])

# ── Session ──


@router.post("/sessions", response_model=BrainstormSessionRead, status_code=201)
def create_session(
    body: BrainstormSessionCreate,
    service: Annotated[BrainstormSessionService, Depends(get_brainstorm_session_service)],
) -> BrainstormSessionRead:
    try:
        session = service.create_session(project_id=body.project_id, title=body.title)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return _session_to_read(session)


@router.get("/sessions", response_model=list[BrainstormSessionRead])
def list_sessions(
    project_id: Annotated[UUID | None, Query()] = None,
    service: Annotated[BrainstormSessionService, Depends(get_brainstorm_session_service)] = None,  # type: ignore[assignment]
) -> list[BrainstormSessionRead]:
    sessions = service.list_sessions(project_id=project_id)
    return [_session_to_read(s) for s in sessions]


@router.get("/sessions/{session_id}", response_model=BrainstormSessionRead)
def get_session(
    session_id: UUID,
    project_id: Annotated[UUID | None, Query()] = None,
    service: Annotated[BrainstormSessionService, Depends(get_brainstorm_session_service)] = None,  # type: ignore[assignment]
) -> BrainstormSessionRead:
    try:
        session = service.get_session(session_id, project_id=project_id)
    except SessionNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return _session_to_read(session)


@router.patch("/sessions/{session_id}", response_model=BrainstormSessionRead)
def update_session(
    session_id: UUID,
    body: BrainstormSessionUpdate,
    service: Annotated[BrainstormSessionService, Depends(get_brainstorm_session_service)] = None,  # type: ignore[assignment]
) -> BrainstormSessionRead:
    try:
        session = service.update_title(session_id, body.title)
    except SessionNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return _session_to_read(session)


@router.post("/sessions/{session_id}/bind-project", response_model=BrainstormSessionRead)
def bind_project(
    session_id: UUID,
    body: BrainstormSessionBindProject,
    service: Annotated[BrainstormSessionService, Depends(get_brainstorm_session_service)] = None,  # type: ignore[assignment]
) -> BrainstormSessionRead:
    try:
        session = service.bind_project(session_id, body.project_id)
    except SessionNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except SessionAlreadyBoundError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return _session_to_read(session)


@router.post("/sessions/{session_id}/archive", response_model=BrainstormSessionRead)
def archive_session(
    session_id: UUID,
    service: Annotated[BrainstormSessionService, Depends(get_brainstorm_session_service)] = None,  # type: ignore[assignment]
) -> BrainstormSessionRead:
    try:
        session = service.archive_session(session_id)
    except SessionNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    return _session_to_read(session)


@router.post("/sessions/{session_id}/restore", response_model=BrainstormSessionRead)
def restore_session(
    session_id: UUID,
    service: Annotated[BrainstormSessionService, Depends(get_brainstorm_session_service)] = None,  # type: ignore[assignment]
) -> BrainstormSessionRead:
    try:
        session = service.restore_session(session_id)
    except SessionNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    return _session_to_read(session)


@router.delete("/sessions/{session_id}", status_code=204)
def delete_session(
    session_id: UUID,
    service: Annotated[BrainstormSessionService, Depends(get_brainstorm_session_service)] = None,  # type: ignore[assignment]
) -> None:
    try:
        service.delete_session(session_id)
    except SessionNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


# ── Message ──


@router.post(
    "/sessions/{session_id}/messages",
    response_model=BrainstormMessageRead,
    status_code=201,
)
def create_message(
    session_id: UUID,
    body: BrainstormMessageCreate,
    service: Annotated[BrainstormSessionService, Depends(get_brainstorm_session_service)] = None,  # type: ignore[assignment]
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> BrainstormMessageRead:
    try:
        # 验证 session 存在
        _session = service.get_session(session_id)
    except SessionNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e

    from hashlib import sha256
    from json import dumps

    from reqpilot.domain.brainstorm.entity import BrainstormMessage

    with uow_factory() as uow:
        seq = uow.brainstorm_sessions.get_next_sequence(session_id)
        fp_raw = dumps({"role": body.role, "content": body.content}, sort_keys=True)
        fp = sha256(fp_raw.encode()).hexdigest()[:64]

        # 映射 role 字符串到枚举
        role_map = {
            "user": BrainstormMessageRole.USER,
            "assistant": BrainstormMessageRole.ASSISTANT,
            "system": BrainstormMessageRole.SYSTEM,
        }
        role = role_map.get(body.role, BrainstormMessageRole.USER)

        msg = BrainstormMessage(
            session_id=session_id,
            role=role,
            content=body.content,
            sequence=seq,
            request_id=body.request_id,
            payload_fingerprint=fp,
        )
        try:
            created = uow.brainstorm_messages.create(msg)
            uow.commit()
        except RequestIdPayloadConflictError as e:
            raise HTTPException(status_code=409, detail=str(e)) from e

    return BrainstormMessageRead(
        id=created.id,
        session_id=created.session_id,
        role=created.role.value,
        content=created.content,
        sequence=created.sequence,
        request_id=created.request_id,
        created_at=created.created_at,
    )


@router.get(
    "/sessions/{session_id}/messages",
    response_model=list[BrainstormMessageRead],
)
def list_messages(
    session_id: UUID,
    service: Annotated[BrainstormSessionService, Depends(get_brainstorm_session_service)] = None,  # type: ignore[assignment]
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> list[BrainstormMessageRead]:
    # 验证 session 存在
    try:
        service.get_session(session_id)
    except SessionNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e

    with uow_factory() as uow:
        messages = uow.brainstorm_messages.list_by_session(session_id)
    return [
        BrainstormMessageRead(
            id=m.id,
            session_id=m.session_id,
            role=m.role.value,
            content=m.content,
            sequence=m.sequence,
            request_id=m.request_id,
            created_at=m.created_at,
        )
        for m in messages
    ]


# ── SkillRun ──


@router.post(
    "/sessions/{session_id}/skill-runs",
    response_model=SkillRunRead,
    status_code=201,
)
def start_skill_run(
    session_id: UUID,
    body: SkillRunStart,
    service: Annotated[SkillRunService, Depends(get_skill_run_service)] = None,  # type: ignore[assignment]
) -> SkillRunRead:
    from reqpilot.ai.skills.brainstorm_schemas import RequirementBrainstormInput

    input_payload = RequirementBrainstormInput(
        session_id=session_id,
        session_mode="exploratory",
        current_user_message=str(body.input_payload),
        skill_version="1.0.0",
        prompt_version="1.0.0",
        generation_intent_id=body.generation_intent_id,
    )

    try:
        run = service.start_run(
            session_id=session_id,
            skill_name=body.skill_name,
            skill_version=body.skill_version,
            prompt_version=body.prompt_version,
            request_id=body.request_id,
            generation_intent_id=body.generation_intent_id,
            input_payload=input_payload,
        )
    except SessionNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except SkillRunAlreadyActiveError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except RequestIdPayloadConflictError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    return _run_to_read(run)


@router.get(
    "/sessions/{session_id}/skill-runs/{run_id}",
    response_model=SkillRunRead,
)
def get_skill_run(
    session_id: UUID,
    run_id: UUID,
    service: Annotated[SkillRunService, Depends(get_skill_run_service)] = None,  # type: ignore[assignment]
) -> SkillRunRead:
    try:
        run = service.get_run(run_id)
    except SkillRunNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return _run_to_read(run)


@router.post(
    "/sessions/{session_id}/skill-runs/{run_id}/cancel",
    response_model=SkillRunRead,
)
def cancel_skill_run(
    session_id: UUID,
    run_id: UUID,
    service: Annotated[SkillRunService, Depends(get_skill_run_service)] = None,  # type: ignore[assignment]
) -> SkillRunRead:
    try:
        run = service.cancel_run(run_id)
    except SkillRunNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except SkillRunNotCancellableError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    return _run_to_read(run)


# ── helpers ──


def _session_to_read(session: BrainstormSession) -> BrainstormSessionRead:
    return BrainstormSessionRead(
        id=session.id,
        project_id=session.project_id,
        mode=session.mode.value,
        status=session.status.value,
        title=session.title,
        created_at=session.created_at,  # type: ignore[arg-type]
        updated_at=session.updated_at,  # type: ignore[arg-type]
    )


def _run_to_read(run: SkillRun) -> SkillRunRead:
    return SkillRunRead(
        id=run.id,
        session_id=run.session_id,
        skill_name=run.skill_name,
        skill_version=run.skill_version,
        status=run.status.value,
        result_status=run.result_status.value,
        model_provider=run.model_provider,
        model_name=run.model_name,
        input_tokens=run.input_tokens,
        output_tokens=run.output_tokens,
        latency_ms=run.latency_ms,
        error_type=run.error_type,
        retry_count=run.retry_count,
        started_at=run.started_at,
        completed_at=run.completed_at,
        created_at=run.created_at,  # type: ignore[arg-type]
    )
