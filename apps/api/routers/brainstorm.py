"""Brainstorm API Router——Phase 10B1-A 会话、消息和 SkillRun 端点。"""

from __future__ import annotations

from typing import Annotated, Any, cast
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
    BrainstormTurnRequest,
    BrainstormTurnResponse,
    ConclusionConfirmRequest,
    ConclusionEditRequest,
    ConclusionItemRead,
    ConclusionResolveClarificationRequest,
    ConclusionRevisionRead,
    ContextAddRequest,
    ContextSelectionRead,
    SkillRunRead,
    SkillRunStart,
    StructuredRetryRequest,
)
from reqpilot.application.services.brainstorm_session_service import (
    BrainstormSessionService,
)
from reqpilot.application.services.skill_run_service import SkillRunService
from reqpilot.domain.brainstorm.entity import (
    BrainstormMessage,
    BrainstormSession,
    SkillRun,
)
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


# ── Phase 10B1-B：Brainstorm Turn、结构化结论、上下文 ──


@router.post(
    "/sessions/{session_id}/brainstorm-turn",
    response_model=BrainstormTurnResponse,
    status_code=201,
)
def execute_brainstorm_turn(
    session_id: UUID,
    body: BrainstormTurnRequest,
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> BrainstormTurnResponse:
    from apps.api.dependencies import get_context_service as _ctx
    from reqpilot.ai.skills.brainstorm_schemas import (
        ConclusionDeltaItem,
        RequirementBrainstormOutput,
        StructuredDelta,
    )
    from reqpilot.ai.skills.executor import SkillExecutor
    from reqpilot.ai.skills.registry import create_default_registry
    from reqpilot.application.services.brainstorm_turn_service import (
        BrainstormTurnService,
    )
    from reqpilot.domain.enums import (
        ConclusionCategory,
        ConclusionDeltaAction,
        ConclusionItemStatus,
    )
    from tests.fakes.model_gateway import FakeModelGateway

    registry = create_default_registry()
    fake_output = RequirementBrainstormOutput(
        assistant_reply="这是一个 fake 回复，用于测试头脑风暴 turn 编排。",
        structured_delta=StructuredDelta(
            actions=[
                ConclusionDeltaItem(
                    action=ConclusionDeltaAction.ADD,
                    category=ConclusionCategory.USER_ROLE,
                    content="测试用户角色",
                    status=ConclusionItemStatus.AI_SUGGESTED,
                ),
                ConclusionDeltaItem(
                    action=ConclusionDeltaAction.ADD,
                    category=ConclusionCategory.USER_GOAL,
                    content="测试用户目标",
                    status=ConclusionItemStatus.AI_SUGGESTED,
                ),
            ],
            source_refs=[],
            assumptions=[],
            readiness="partial",
        ),
        readiness="partial",
        assumptions=[],
        warnings=[],
        model_provider="fake",
        model_name="stub",
    )
    gateway = FakeModelGateway(result=fake_output)
    executor = SkillExecutor(registry, gateway)
    context_service = _ctx(uow_factory)
    svc = BrainstormTurnService(uow_factory, executor, context_service)
    from reqpilot.domain.errors import (
        SessionArchivedError,
        SessionNotFoundError,
        SkillRunAlreadyActiveError,
        StaleSkillResultError,
        StructuredOutputInvalidError,
        TemporarySessionContextForbiddenError,
    )

    try:
        result = svc.execute_turn(
            session_id=session_id,
            user_content=body.content,
            request_id=body.request_id,
            generation_intent_id=body.generation_intent_id,
            turn_context_additions=body.turn_context_additions
            if body.turn_context_additions
            else None,
            turn_context_exclusions=body.turn_context_exclusions
            if body.turn_context_exclusions
            else None,
        )
    except SessionNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except SessionArchivedError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except TemporarySessionContextForbiddenError as e:
        raise HTTPException(status_code=403, detail=str(e)) from e
    except SkillRunAlreadyActiveError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except StaleSkillResultError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except StructuredOutputInvalidError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e

    user_msg = cast(BrainstormMessage, result["user_message"])
    assistant_msg = cast("BrainstormMessage | None", result["assistant_message"])
    skill_run = cast(SkillRun, result["skill_run"])
    assert user_msg.created_at is not None
    return BrainstormTurnResponse(
        user_message=BrainstormMessageRead(
            id=user_msg.id,
            session_id=user_msg.session_id,
            role=user_msg.role.value,
            content=user_msg.content,
            sequence=user_msg.sequence,
            request_id=user_msg.request_id,
            created_at=user_msg.created_at,
        ),
        assistant_message=(_build_assistant_msg_read(assistant_msg)),
        skill_run=_run_to_read(skill_run),
        structured_update_status=str(result["structured_update_status"]),
        conclusion_updates=(
            list(result["conclusion_updates"])
            if isinstance(result["conclusion_updates"], list)
            else []
        ),
    )


@router.post(
    "/sessions/{session_id}/skill-runs/{run_id}/retry-structured",
    response_model=BrainstormTurnResponse,
)
def retry_structured_extraction(
    session_id: UUID,
    run_id: UUID,
    body: StructuredRetryRequest,
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> BrainstormTurnResponse:
    from apps.api.dependencies import get_context_service as _ctx
    from reqpilot.ai.skills.brainstorm_schemas import (
        RequirementBrainstormOutput,
        StructuredDelta,
    )
    from reqpilot.ai.skills.executor import SkillExecutor
    from reqpilot.ai.skills.registry import create_default_registry
    from reqpilot.application.services.brainstorm_turn_service import (
        BrainstormTurnService,
    )
    from tests.fakes.model_gateway import FakeModelGateway

    registry = create_default_registry()
    fake_output = RequirementBrainstormOutput(
        assistant_reply="fake retry reply",
        structured_delta=StructuredDelta(actions=[], source_refs=[], assumptions=[]),
    )
    gateway = FakeModelGateway(result=fake_output)
    executor = SkillExecutor(registry, gateway)
    context_service = _ctx(uow_factory)
    svc = BrainstormTurnService(uow_factory, executor, context_service)
    from reqpilot.domain.errors import (
        SkillRunNotFoundError,
        StaleSkillResultError,
        StructuredOutputInvalidError,
        StructuredRetryNotAllowedError,
    )

    try:
        result = svc.retry_structured_extraction(
            session_id=session_id,
            original_run_id=run_id,
            request_id=body.request_id,
            generation_intent_id=body.generation_intent_id,
        )
    except SkillRunNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except StructuredRetryNotAllowedError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except StaleSkillResultError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except StructuredOutputInvalidError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e

    skill_run = cast(SkillRun, result["skill_run"])
    assert skill_run.created_at is not None
    return BrainstormTurnResponse(
        user_message=BrainstormMessageRead(
            id=skill_run.id,
            session_id=skill_run.session_id,
            role="user",
            content="(retry)",
            sequence=0,
            request_id=skill_run.request_id,
            created_at=skill_run.created_at,
        ),
        assistant_message=None,
        skill_run=_run_to_read(skill_run),
        structured_update_status=str(result["structured_update_status"]),
        conclusion_updates=(
            list(result["conclusion_updates"])
            if isinstance(result["conclusion_updates"], list)
            else []
        ),
    )


# ── Structured Conclusions ──


@router.get(
    "/sessions/{session_id}/conclusions",
    response_model=list[ConclusionItemRead],
)
def list_conclusions(
    session_id: UUID,
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> list[ConclusionItemRead]:
    from reqpilot.application.services.conclusion_service import ConclusionService

    svc = ConclusionService(uow_factory)
    items = svc.list_items(session_id)
    return [_item_to_read(it) for it in items]


@router.get(
    "/sessions/{session_id}/conclusions/{item_id}",
    response_model=ConclusionItemRead,
)
def get_conclusion(
    session_id: UUID, item_id: UUID, uow_factory: Annotated[Any, Depends(get_uow_factory)] = None
) -> ConclusionItemRead:
    from reqpilot.application.services.conclusion_service import ConclusionService
    from reqpilot.domain.errors import ConclusionNotFoundError

    svc = ConclusionService(uow_factory)
    try:
        it = svc.get_item(item_id)
    except ConclusionNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return _item_to_read(it)


@router.get(
    "/sessions/{session_id}/conclusions/{item_id}/revisions",
    response_model=list[ConclusionRevisionRead],
)
def list_revisions(
    session_id: UUID, item_id: UUID, uow_factory: Annotated[Any, Depends(get_uow_factory)] = None
) -> list[ConclusionRevisionRead]:
    from reqpilot.application.services.conclusion_service import ConclusionService

    svc = ConclusionService(uow_factory)
    revisions = svc.get_revisions(item_id)
    return [_revision_to_read(r) for r in revisions]


@router.post(
    "/sessions/{session_id}/conclusions/{item_id}/confirm",
    response_model=ConclusionItemRead,
)
def confirm_conclusion(
    session_id: UUID,
    item_id: UUID,
    body: ConclusionConfirmRequest,
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> ConclusionItemRead:
    from reqpilot.application.services.conclusion_service import ConclusionService

    svc = ConclusionService(uow_factory)
    from reqpilot.application.services.conclusion_service import ConclusionService
    from reqpilot.domain.errors import ConclusionNotFoundError, ConclusionRowVersionConflictError

    svc = ConclusionService(uow_factory)
    try:
        it = svc.confirm_item(item_id, expected_row_version=body.expected_row_version)
    except ConclusionNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ConclusionRowVersionConflictError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    return _item_to_read(it)


@router.patch(
    "/sessions/{session_id}/conclusions/{item_id}",
    response_model=ConclusionItemRead,
)
def edit_conclusion(
    session_id: UUID,
    item_id: UUID,
    body: ConclusionEditRequest,
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> ConclusionItemRead:
    from reqpilot.application.services.conclusion_service import ConclusionService

    svc = ConclusionService(uow_factory)
    from reqpilot.application.services.conclusion_service import ConclusionService
    from reqpilot.domain.errors import ConclusionNotFoundError, ConclusionRowVersionConflictError

    svc = ConclusionService(uow_factory)
    try:
        it = svc.edit_item(
            item_id,
            content=body.content,
            category=body.category,
            expected_row_version=body.expected_row_version,
            change_reason=body.change_reason,
        )
    except ConclusionNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ConclusionRowVersionConflictError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    return _item_to_read(it)


@router.delete(
    "/sessions/{session_id}/conclusions/{item_id}",
    response_model=ConclusionItemRead,
)
def discard_conclusion(
    session_id: UUID,
    item_id: UUID,
    body: ConclusionConfirmRequest,
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> ConclusionItemRead:
    from reqpilot.application.services.conclusion_service import ConclusionService

    svc = ConclusionService(uow_factory)
    from reqpilot.application.services.conclusion_service import ConclusionService
    from reqpilot.domain.errors import ConclusionNotFoundError, ConclusionRowVersionConflictError

    svc = ConclusionService(uow_factory)
    try:
        it = svc.discard_item(item_id, expected_row_version=body.expected_row_version)
    except ConclusionNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ConclusionRowVersionConflictError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    return _item_to_read(it)


@router.post(
    "/sessions/{session_id}/conclusions/{item_id}/revisions/{revision_id}/adopt",
    response_model=ConclusionItemRead,
)
def adopt_revision(
    session_id: UUID,
    item_id: UUID,
    revision_id: UUID,
    body: ConclusionConfirmRequest,
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> ConclusionItemRead:
    from reqpilot.application.services.conclusion_service import ConclusionService

    svc = ConclusionService(uow_factory)
    from reqpilot.application.services.conclusion_service import ConclusionService
    from reqpilot.domain.errors import (
        ConclusionRevisionNotFoundError,
        ConclusionRowVersionConflictError,
        RevisionAlreadyResolvedError,
    )

    svc = ConclusionService(uow_factory)
    try:
        it = svc.adopt_revision(revision_id, item_expected_row_version=body.expected_row_version)
    except ConclusionRevisionNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except RevisionAlreadyResolvedError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except ConclusionRowVersionConflictError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    return _item_to_read(it)


@router.post(
    "/sessions/{session_id}/conclusions/{item_id}/revisions/{revision_id}/reject",
    response_model=ConclusionRevisionRead,
)
def reject_revision(
    session_id: UUID,
    item_id: UUID,
    revision_id: UUID,
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> ConclusionRevisionRead:
    from reqpilot.application.services.conclusion_service import ConclusionService

    svc = ConclusionService(uow_factory)
    from reqpilot.application.services.conclusion_service import ConclusionService
    from reqpilot.domain.errors import (
        ConclusionRevisionNotFoundError,
        RevisionAlreadyResolvedError,
    )

    svc = ConclusionService(uow_factory)
    try:
        r = svc.reject_revision(revision_id)
    except ConclusionRevisionNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except RevisionAlreadyResolvedError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    return _revision_to_read(r)


@router.post(
    "/sessions/{session_id}/conclusions/{item_id}/resolve-clarification",
    response_model=ConclusionItemRead,
)
def resolve_clarification(
    session_id: UUID,
    item_id: UUID,
    body: ConclusionResolveClarificationRequest,
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> ConclusionItemRead:
    from reqpilot.application.services.conclusion_service import ConclusionService

    svc = ConclusionService(uow_factory)
    from reqpilot.application.services.conclusion_service import ConclusionService
    from reqpilot.domain.errors import ConclusionNotFoundError, ConclusionRowVersionConflictError

    svc = ConclusionService(uow_factory)
    try:
        it = svc.resolve_clarification(
            item_id,
            resolution_content=body.resolution_content,
            expected_row_version=body.expected_row_version,
        )
    except ConclusionNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ConclusionRowVersionConflictError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    return _item_to_read(it)


# ── Context Selections ──


@router.get(
    "/sessions/{session_id}/context-selections",
    response_model=list[ContextSelectionRead],
)
def list_context_selections(
    session_id: UUID,
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> list[ContextSelectionRead]:
    from apps.api.schemas.brainstorm import ContextSelectionRead
    from reqpilot.application.services.context_service import ContextService

    svc = ContextService(uow_factory)
    selections = svc.list_active_context(session_id)
    return [
        ContextSelectionRead(
            id=s.id,
            session_id=s.session_id,
            project_id=s.project_id,
            resource_type=s.resource_type.value,
            resource_id=s.resource_id,
            resource_version_id=s.resource_version_id,
            display_label=s.display_label,
            status=s.status.value,
            created_at=s.created_at,  # type: ignore[arg-type]
            removed_at=s.removed_at,
        )
        for s in selections
    ]


@router.post(
    "/sessions/{session_id}/context-selections",
    response_model=ContextSelectionRead,
    status_code=201,
)
def add_context_selection(
    session_id: UUID,
    body: ContextAddRequest,
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> ContextSelectionRead:
    from apps.api.schemas.brainstorm import ContextSelectionRead
    from reqpilot.application.services.context_service import ContextService
    from reqpilot.domain.enums import ContextResourceType
    from reqpilot.domain.errors import (
        ContextResourceNotFoundError,
        ContextResourceProjectMismatchError,
        SessionNotFoundError,
        TemporarySessionContextForbiddenError,
    )

    svc = ContextService(uow_factory)
    try:
        s = svc.add_context(
            session_id,
            resource_type=ContextResourceType(body.resource_type),
            resource_id=body.resource_id,
            resource_version_id=body.resource_version_id,
            display_label=body.display_label,
        )
    except SessionNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except TemporarySessionContextForbiddenError as e:
        raise HTTPException(status_code=403, detail=str(e)) from e
    except ContextResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ContextResourceProjectMismatchError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    return ContextSelectionRead(
        id=s.id,
        session_id=s.session_id,
        project_id=s.project_id,
        resource_type=s.resource_type.value,
        resource_id=s.resource_id,
        resource_version_id=s.resource_version_id,
        display_label=s.display_label,
        status=s.status.value,
        created_at=s.created_at,  # type: ignore[arg-type]
        removed_at=s.removed_at,
    )


@router.delete(
    "/sessions/{session_id}/context-selections/{selection_id}",
    response_model=ContextSelectionRead,
)
def remove_context_selection(
    session_id: UUID,
    selection_id: UUID,
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> ContextSelectionRead:
    from apps.api.schemas.brainstorm import ContextSelectionRead
    from reqpilot.application.services.context_service import ContextService
    from reqpilot.domain.errors import ContextNotSelectedError

    svc = ContextService(uow_factory)
    try:
        s = svc.remove_context(session_id, selection_id)
    except ContextNotSelectedError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return ContextSelectionRead(
        id=s.id,
        session_id=s.session_id,
        project_id=s.project_id,
        resource_type=s.resource_type.value,
        resource_id=s.resource_id,
        resource_version_id=s.resource_version_id,
        display_label=s.display_label,
        status=s.status.value,
        created_at=s.created_at,  # type: ignore[arg-type]
        removed_at=s.removed_at,
    )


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


def _item_to_read(
    it: object,
) -> ConclusionItemRead:

    from apps.api.schemas.brainstorm import ConclusionItemRead
    from reqpilot.domain.brainstorm.conclusion_entity import (
        StructuredConclusionItem,
    )

    assert isinstance(it, StructuredConclusionItem)
    assert it.created_at is not None
    assert it.updated_at is not None
    return ConclusionItemRead(
        id=it.id,
        session_id=it.session_id,
        category=it.category.value,
        content=it.content,
        status=it.status.value,
        source_refs=[r.model_dump() for r in it.source_refs],
        assumptions_marker=it.assumptions_marker,
        current_revision_number=it.current_revision_number,
        row_version=it.row_version,
        sort_order=it.sort_order,
        created_at=it.created_at,
        updated_at=it.updated_at,
        discarded_at=it.discarded_at,
    )


def _revision_to_read(
    r: object,
) -> ConclusionRevisionRead:
    from apps.api.schemas.brainstorm import ConclusionRevisionRead
    from reqpilot.domain.brainstorm.conclusion_entity import (
        StructuredConclusionRevision,
    )

    assert isinstance(r, StructuredConclusionRevision)
    assert r.created_at is not None
    return ConclusionRevisionRead(
        id=r.id,
        item_id=r.item_id,
        revision_number=r.revision_number,
        previous_revision_id=r.previous_revision_id,
        content_snapshot=r.content_snapshot,
        status_snapshot=r.status_snapshot.value,
        source_refs_snapshot=[ref.model_dump() for ref in r.source_refs_snapshot],
        change_source=r.change_source.value,
        change_reason=r.change_reason,
        resolution_status=r.resolution_status.value,
        proposed_by=r.proposed_by,
        created_at=r.created_at,
        adopted_at=r.adopted_at,
        rejected_at=r.rejected_at,
    )


def _build_assistant_msg_read(am: object) -> BrainstormMessageRead | None:
    if am is None:
        return None
    msg = cast(BrainstormMessage, am)
    assert msg.created_at is not None
    return BrainstormMessageRead(
        id=msg.id,
        session_id=msg.session_id,
        role=msg.role.value,
        content=msg.content,
        sequence=msg.sequence,
        request_id=msg.request_id,
        created_at=msg.created_at,
    )


# ── Phase 10B1-E：WorkOrder Grouping Preview & Confirm ──


@router.post(
    "/sessions/{session_id}/work-order-grouping/preview",
    response_model=dict[str, object],
    status_code=200,
)
def preview_work_order_grouping(
    session_id: UUID,
    body: dict[str, object],
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> dict[str, object]:
    from datetime import UTC, datetime

    from apps.api.dependencies import get_work_order_grouping_service
    from reqpilot.domain.errors import (
        NotFoundError,
        WorkOrderGroupingAdoptedVersionRequiredError,
        WorkOrderGroupingNoStoriesError,
        WorkOrderGroupingProjectMismatchError,
        WorkOrderGroupingSessionMismatchError,
        WorkOrderGroupingStoryDiscardedError,
        WorkOrderGroupingStoryNotConfirmedError,
        WorkOrderGroupingStoryNotFoundError,
        WorkOrderGroupingTemporarySessionError,
    )

    svc = get_work_order_grouping_service(uow_factory)

    story_ids_raw = body.get("story_ids", [])
    if not isinstance(story_ids_raw, list):
        raise HTTPException(status_code=422, detail="story_ids 必须为列表")
    story_ids: list[UUID] = []
    for sid in story_ids_raw:
        if isinstance(sid, str):
            story_ids.append(UUID(sid))
        elif isinstance(sid, UUID):
            story_ids.append(sid)

    strategy = str(body.get("strategy", "one_story_per_work_order"))

    try:
        preview = svc.build_preview(session_id, story_ids, strategy)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except WorkOrderGroupingTemporarySessionError as e:
        raise HTTPException(status_code=403, detail=str(e)) from e
    except (
        WorkOrderGroupingNoStoriesError,
        WorkOrderGroupingStoryNotFoundError,
        WorkOrderGroupingSessionMismatchError,
        WorkOrderGroupingProjectMismatchError,
        WorkOrderGroupingStoryNotConfirmedError,
        WorkOrderGroupingAdoptedVersionRequiredError,
        WorkOrderGroupingStoryDiscardedError,
    ) as e:
        raise HTTPException(status_code=422, detail=str(e)) from e

    return {
        "session_id": str(preview.session_id),
        "project_id": str(preview.project_id),
        "selected_story_ids": [str(s) for s in preview.selected_story_ids],
        "strategy": preview.strategy,
        "groups": [
            {
                "group_key": g.group_key,
                "suggested_title": g.suggested_title,
                "suggested_description": g.suggested_description,
                "story_ids": [str(s) for s in g.story_ids],
                "story_summaries": [
                    {
                        "story_id": str(s.story_id),
                        "story_number": s.story_number,
                        "title": s.title,
                        "status": s.status,
                        "adopted_version_id": str(s.adopted_version_id),
                        "version_number": s.version_number,
                        "contains_assumptions": s.contains_assumptions,
                    }
                    for s in g.story_summaries
                ],
                "acceptance_criteria_preview": g.acceptance_criteria_preview,
                "assumptions_warning": g.assumptions_warning,
                "source_version_ids": [str(v) for v in g.source_version_ids],
            }
            for g in preview.groups
        ],
        "warnings": preview.warnings,
        "source_fingerprint": preview.source_fingerprint,
        "generated_at": datetime.now(UTC).isoformat(),
    }


@router.post(
    "/sessions/{session_id}/work-orders/from-stories",
    response_model=dict[str, object],
    status_code=201,
)
def create_work_orders_from_stories(
    session_id: UUID,
    body: dict[str, object],
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> dict[str, object]:
    from apps.api.dependencies import get_work_order_grouping_service
    from reqpilot.domain.errors import (
        NotFoundError,
        WorkOrderGroupingAdoptedVersionRequiredError,
        WorkOrderGroupingAlreadyCreatedError,
        WorkOrderGroupingDuplicateStoryError,
        WorkOrderGroupingEmptyGroupError,
        WorkOrderGroupingNoStoriesError,
        WorkOrderGroupingProjectMismatchError,
        WorkOrderGroupingRequestConflictError,
        WorkOrderGroupingSessionMismatchError,
        WorkOrderGroupingStaleError,
        WorkOrderGroupingStoryDiscardedError,
        WorkOrderGroupingStoryNotConfirmedError,
        WorkOrderGroupingStoryNotFoundError,
        WorkOrderGroupingTemporarySessionError,
    )

    svc = get_work_order_grouping_service(uow_factory)

    request_id_raw = body.get("request_id")
    if not isinstance(request_id_raw, str):
        raise HTTPException(status_code=422, detail="request_id 必须为字符串 UUID")
    request_id = UUID(request_id_raw)

    expected_fingerprint = str(body.get("expected_source_fingerprint", ""))
    groups_raw = body.get("groups", [])
    if not isinstance(groups_raw, list):
        raise HTTPException(status_code=422, detail="groups 必须为列表")

    groups: list[dict[str, object]] = []
    for g in groups_raw:
        if isinstance(g, dict):
            groups.append(g)

    try:
        result: dict[str, object] = svc.confirm_and_create(
            session_id=session_id,
            request_id=request_id,
            expected_source_fingerprint=expected_fingerprint,
            groups=groups,
        )
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except WorkOrderGroupingTemporarySessionError as e:
        raise HTTPException(status_code=403, detail=str(e)) from e
    except (
        WorkOrderGroupingStaleError,
        WorkOrderGroupingAlreadyCreatedError,
        WorkOrderGroupingRequestConflictError,
    ) as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except (
        WorkOrderGroupingNoStoriesError,
        WorkOrderGroupingStoryNotFoundError,
        WorkOrderGroupingSessionMismatchError,
        WorkOrderGroupingProjectMismatchError,
        WorkOrderGroupingStoryNotConfirmedError,
        WorkOrderGroupingAdoptedVersionRequiredError,
        WorkOrderGroupingStoryDiscardedError,
        WorkOrderGroupingDuplicateStoryError,
        WorkOrderGroupingEmptyGroupError,
    ) as e:
        raise HTTPException(status_code=422, detail=str(e)) from e

    return result


def _make_conclusion_svc(uow_factory: Any) -> Any:
    from reqpilot.application.services.conclusion_service import ConclusionService

    return ConclusionService(uow_factory)


def _make_context_svc(uow_factory: Any) -> Any:
    from reqpilot.application.services.context_service import ContextService

    return ContextService(uow_factory)
