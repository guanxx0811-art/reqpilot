"""User Story API Router——Phase 10B1-C 生成、版本管理、adopt、refine。"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Any, cast
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from apps.api.dependencies import (
    get_story_generation_service,
    get_story_lifecycle_service,
    get_story_refinement_service,
    get_uow_factory,
)
from apps.api.schemas.brainstorm import (
    FieldDiffRead,
    GenerationBatchRead,
    GenerationReadinessResponse,
    StoryAdoptRequest,
    StoryConfirmRequest,
    StoryGenerateRequest,
    StoryManualCreateRequest,
    StoryManualEditRequest,
    StoryRefinementRead,
    StoryRefineRequest,
    StorySourceRefRead,
    StoryVersionRead,
    UserStoryRead,
)
from apps.api.schemas.export_story import StoryExportRequest
from reqpilot.application.services.story_generation_service import StoryGenerationService
from reqpilot.application.services.story_lifecycle_service import StoryLifecycleService
from reqpilot.application.services.story_refinement_service import StoryRefinementService
from reqpilot.domain.brainstorm.export_document import UserStoryExportDocument
from reqpilot.domain.brainstorm.story_entity import (
    GenerationBatch,
    UserStory,
    UserStoryVersion,
)
from reqpilot.domain.brainstorm.story_state import is_version_adopted
from reqpilot.domain.enums import GenerationKind
from reqpilot.domain.errors import (
    RequestIdPayloadConflictError,
    SessionNotFoundError,
    SkillRunAlreadyActiveError,
    StaleSkillResultError,
    StoryAdoptedVersionRequiredError,
    StoryAlreadyConfirmedError,
    StoryDiscardedError,
    StoryGenerationAcknowledgementRequiredError,
    StoryGenerationEmptyResultError,
    StoryGenerationNotReadyError,
    StoryGenerationOutputInvalidError,
    StoryMergeRequiresMultipleStoriesError,
    StoryNotFoundError,
    StoryRefinementOutputInvalidError,
    StorySplitInvalidError,
    StoryVersionNotFoundError,
    StoryVersionRowConflictError,
    StoryVersionWrongStoryError,
)

router = APIRouter(prefix="/brainstorm", tags=["user-stories"])


# ── helpers ──


def _story_to_read(story: UserStory) -> UserStoryRead:
    assert story.created_at is not None
    assert story.updated_at is not None
    return UserStoryRead(
        id=story.id,
        session_id=story.session_id,
        project_id=story.project_id,
        origin_batch_id=story.origin_batch_id,
        story_number=story.story_number,
        status=story.status.value,
        adopted_version_id=story.adopted_version_id,
        row_version=story.row_version,
        contains_assumptions=story.contains_assumptions,
        created_at=story.created_at,
        updated_at=story.updated_at,
        discarded_at=story.discarded_at,
    )


def _version_to_read(
    version: UserStoryVersion, story_adopted_version_id: UUID | None
) -> StoryVersionRead:
    assert version.created_at is not None
    return StoryVersionRead(
        id=version.id,
        story_id=version.story_id,
        version_number=version.version_number,
        title=version.title,
        user_role=version.user_role,
        goal=version.goal,
        business_value=version.business_value,
        description=version.description,
        acceptance_criteria=version.acceptance_criteria,
        business_rules=version.business_rules,
        assumptions=version.assumptions,
        dependencies=version.dependencies,
        risks=version.risks,
        priority=version.priority,
        change_source=version.change_source.value,
        change_reason=version.change_reason,
        source_batch_id=version.source_batch_id,
        source_skill_run_id=version.source_skill_run_id,
        source_story_ids=version.source_story_ids,
        created_at=version.created_at,
        is_adopted=is_version_adopted(version.id, story_adopted_version_id),
    )


# ── Generation Readiness ──


@router.get(
    "/sessions/{session_id}/story-generation-readiness",
    response_model=GenerationReadinessResponse,
)
def get_generation_readiness(
    session_id: UUID,
    svc: Annotated[StoryGenerationService, Depends(get_story_generation_service)],
) -> GenerationReadinessResponse:
    result = svc.check_readiness(session_id)
    return GenerationReadinessResponse(
        can_generate=bool(result["can_generate"]),
        readiness=str(result["readiness"]),
        confirmed_count=result["confirmed_count"],  # type: ignore[arg-type]
        ai_suggested_count=result["ai_suggested_count"],  # type: ignore[arg-type]
        needs_clarification_count=result["needs_clarification_count"],  # type: ignore[arg-type]
        unresolved_items=cast(list[dict[str, object]], result["unresolved_items"]),
        requires_acknowledgement=bool(result["requires_acknowledgement"]),
        blocking_reasons=cast(list[str], result["blocking_reasons"]),
    )


# ── Generate ──


@router.post(
    "/sessions/{session_id}/stories/generate",
    response_model=GenerationBatchRead,
    status_code=201,
)
def generate_stories(
    session_id: UUID,
    body: StoryGenerateRequest,
    svc: Annotated[StoryGenerationService, Depends(get_story_generation_service)],
) -> GenerationBatchRead:
    try:
        batch = svc.generate(
            session_id=session_id,
            generation_kind=GenerationKind(body.generation_kind),
            request_id=body.request_id,
            generation_intent_id=body.generation_intent_id,
            user_acknowledgment=body.user_acknowledgment,
            selected_story_ids=body.selected_story_ids if body.selected_story_ids else None,
        )
    except StoryGenerationNotReadyError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except StoryGenerationAcknowledgementRequiredError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except StoryGenerationEmptyResultError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except StoryGenerationOutputInvalidError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except SessionNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except RequestIdPayloadConflictError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except StaleSkillResultError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    return _batch_to_read(batch)


# ── Batches ──


@router.get("/sessions/{session_id}/batches", response_model=list[GenerationBatchRead])
def list_batches(
    session_id: UUID,
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> list[GenerationBatchRead]:
    with uow_factory() as uow:
        batches = uow.generation_batches.list_by_session(session_id)
    return [_batch_to_read(b) for b in batches]


@router.get("/sessions/{session_id}/batches/{batch_id}", response_model=GenerationBatchRead)
def get_batch(
    session_id: UUID,
    batch_id: UUID,
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> GenerationBatchRead:
    with uow_factory() as uow:
        batch = uow.generation_batches.get_by_id(batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail=f"Batch {batch_id} 不存在")
    return _batch_to_read(batch)


# ── Stories ──


@router.get("/sessions/{session_id}/stories", response_model=list[UserStoryRead])
def list_stories(
    session_id: UUID,
    include_discarded: Annotated[bool, Query()] = False,
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> list[UserStoryRead]:
    with uow_factory() as uow:
        stories = uow.user_stories.list_by_session(session_id, include_discarded=include_discarded)
    return [_story_to_read(s) for s in stories]


@router.get("/sessions/{session_id}/stories/{story_id}", response_model=UserStoryRead)
def get_story(
    session_id: UUID,
    story_id: UUID,
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> UserStoryRead:
    with uow_factory() as uow:
        story = uow.user_stories.get_by_id(story_id)
    if story is None:
        raise HTTPException(status_code=404, detail=f"Story {story_id} 不存在")
    return _story_to_read(story)


@router.post("/sessions/{session_id}/stories", response_model=UserStoryRead, status_code=201)
def manual_create_story(
    session_id: UUID,
    body: StoryManualCreateRequest,
    svc: Annotated[StoryRefinementService, Depends(get_story_refinement_service)],
) -> UserStoryRead:
    try:
        story = svc.manual_create(
            session_id=session_id,
            title=body.title,
            user_role=body.user_role,
            goal=body.goal,
            business_value=body.business_value,
            description=body.description,
            acceptance_criteria=body.acceptance_criteria,
            business_rules=body.business_rules,
            assumptions=body.assumptions,
            dependencies=body.dependencies,
            risks=body.risks,
            priority=body.priority,
            adopt_immediately=body.adopt_immediately,
        )
    except StoryNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return _story_to_read(story)


@router.post("/sessions/{session_id}/stories/{story_id}/confirm", response_model=UserStoryRead)
def confirm_story(
    session_id: UUID,
    story_id: UUID,
    body: StoryConfirmRequest,
    svc: Annotated[StoryLifecycleService, Depends(get_story_lifecycle_service)],
) -> UserStoryRead:
    try:
        story = svc.confirm_story(story_id, expected_row_version=body.expected_row_version)
    except StoryNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except StoryAdoptedVersionRequiredError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except StoryAlreadyConfirmedError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except StoryVersionRowConflictError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    return _story_to_read(story)


@router.delete("/sessions/{session_id}/stories/{story_id}", response_model=UserStoryRead)
def discard_story(
    session_id: UUID,
    story_id: UUID,
    body: StoryConfirmRequest,
    svc: Annotated[StoryLifecycleService, Depends(get_story_lifecycle_service)],
) -> UserStoryRead:
    try:
        story = svc.discard_story(story_id, expected_row_version=body.expected_row_version)
    except StoryNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except StoryDiscardedError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except StoryVersionRowConflictError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    return _story_to_read(story)


# ── Refine ──


@router.post(
    "/sessions/{session_id}/stories/{story_id}/refine",
    response_model=StoryRefinementRead,
    status_code=201,
)
def refine_story(
    session_id: UUID,
    story_id: UUID,
    body: StoryRefineRequest,
    svc: Annotated[StoryRefinementService, Depends(get_story_refinement_service)],
    uow_factory: Annotated[Callable[[], Any], Depends(get_uow_factory)],
) -> StoryRefinementRead:
    try:
        result = svc.refine(
            session_id=session_id,
            story_id=story_id,
            operation=body.operation,
            user_instruction=body.user_instruction,
            request_id=body.request_id,
            generation_intent_id=body.generation_intent_id,
            related_story_ids=body.related_story_ids if body.related_story_ids else None,
            base_version_id=body.base_version_id,
        )
    except StoryNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except StoryDiscardedError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except StoryVersionNotFoundError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except StoryRefinementOutputInvalidError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except StorySplitInvalidError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except StoryMergeRequiresMultipleStoriesError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except RequestIdPayloadConflictError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except SkillRunAlreadyActiveError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except StaleSkillResultError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e

    # Build new_version from result
    new_version_read: StoryVersionRead | None = None
    new_version_id_raw = cast(str | None, result.get("new_version_id"))
    if new_version_id_raw is not None:
        with uow_factory() as uow:
            story = uow.user_stories.get_by_id(story_id)
            new_version = uow.user_story_versions.get_by_id(UUID(new_version_id_raw))
            if story is not None and new_version is not None:
                new_version_read = _version_to_read(new_version, story.adopted_version_id)

    return StoryRefinementRead(
        skill_run_id=UUID(str(result.get("skill_run_id", uuid4()))),
        operation=body.operation,
        new_version=new_version_read,
        change_summary=str(result.get("change_summary", "")),
        warnings=cast(list[str], result.get("warnings", [])),
    )


# ── Versions ──


@router.get(
    "/sessions/{session_id}/stories/{story_id}/versions",
    response_model=list[StoryVersionRead],
)
def list_versions(
    session_id: UUID,
    story_id: UUID,
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> list[StoryVersionRead]:
    with uow_factory() as uow:
        story = uow.user_stories.get_by_id(story_id)
        if story is None:
            raise HTTPException(status_code=404, detail=f"Story {story_id} 不存在")
        versions = uow.user_story_versions.list_by_story(story_id)
    return [_version_to_read(v, story.adopted_version_id) for v in versions]


@router.get(
    "/sessions/{session_id}/stories/{story_id}/versions/compare",
    response_model=list[FieldDiffRead],
)
def compare_versions(
    session_id: UUID,
    story_id: UUID,
    version_a: Annotated[int, Query()],
    version_b: Annotated[int, Query()],
    svc: Annotated[StoryRefinementService, Depends(get_story_refinement_service)],
) -> list[FieldDiffRead]:
    try:
        diffs = svc.compare_versions(story_id, version_a, version_b)
    except StoryNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return [
        FieldDiffRead(
            field_name=str(d["field_name"]),
            old_value=d.get("old_value"),
            new_value=d.get("new_value"),
            change_type=str(d["change_type"]),
            left_is_adopted=bool(d["left_is_adopted"]),
            right_is_adopted=bool(d["right_is_adopted"]),
        )
        for d in diffs
    ]


@router.get(
    "/sessions/{session_id}/stories/{story_id}/versions/{version_id}",
    response_model=StoryVersionRead,
)
def get_version(
    session_id: UUID,
    story_id: UUID,
    version_id: UUID,
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> StoryVersionRead:
    with uow_factory() as uow:
        story = uow.user_stories.get_by_id(story_id)
        if story is None:
            raise HTTPException(status_code=404, detail=f"Story {story_id} 不存在")
        version = uow.user_story_versions.get_version_for_story(story_id, version_id)
    if version is None:
        raise HTTPException(status_code=404, detail=f"Version {version_id} 不存在")
    return _version_to_read(version, story.adopted_version_id)


@router.post(
    "/sessions/{session_id}/stories/{story_id}/versions/{version_id}/adopt",
    response_model=UserStoryRead,
)
def adopt_version(
    session_id: UUID,
    story_id: UUID,
    version_id: UUID,
    body: StoryAdoptRequest,
    svc: Annotated[StoryLifecycleService, Depends(get_story_lifecycle_service)],
) -> UserStoryRead:
    try:
        story = svc.adopt_version(
            story_id, version_id, expected_row_version=body.expected_row_version
        )
    except StoryNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except StoryVersionWrongStoryError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except StoryDiscardedError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except StoryVersionRowConflictError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    return _story_to_read(story)


@router.patch(
    "/sessions/{session_id}/stories/{story_id}",
    response_model=StoryVersionRead,
)
def manual_edit_story(
    session_id: UUID,
    story_id: UUID,
    body: StoryManualEditRequest,
    svc: Annotated[StoryRefinementService, Depends(get_story_refinement_service)],
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> StoryVersionRead:
    try:
        version = svc.manual_edit(
            story_id=story_id,
            title=body.title,
            user_role=body.user_role,
            goal=body.goal,
            business_value=body.business_value,
            expected_row_version=body.expected_row_version,
            change_reason=body.change_reason,
            adopt_immediately=body.adopt_immediately,
            description=body.description,
            acceptance_criteria=body.acceptance_criteria,
            business_rules=body.business_rules,
            assumptions=body.assumptions,
            dependencies=body.dependencies,
            risks=body.risks,
            priority=body.priority,
        )
    except StoryNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except StoryVersionRowConflictError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    with uow_factory() as uow:
        story = uow.user_stories.get_by_id(story_id)
    adopted_vid = story.adopted_version_id if story else None
    return _version_to_read(version, adopted_vid)


# ── Source Refs ──


@router.get(
    "/sessions/{session_id}/stories/{story_id}/versions/{version_id}/source-refs",
    response_model=list[StorySourceRefRead],
)
def list_source_refs(
    session_id: UUID,
    story_id: UUID,
    version_id: UUID,
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> list[StorySourceRefRead]:
    with uow_factory() as uow:
        refs = uow.user_story_source_refs.list_by_version(version_id)
    return [
        StorySourceRefRead(
            id=r.id,
            story_version_id=r.story_version_id,
            field_name=r.field_name,
            source_type=r.source_type,
            source_id=r.source_id,
            source_version_id=r.source_version_id,
            message_id=r.message_id,
            conclusion_item_id=r.conclusion_item_id,
            conclusion_revision_id=r.conclusion_revision_id,
            display_label=r.display_label,
            locator=r.locator,
            is_inference=r.is_inference,
            created_at=cast(datetime, r.created_at),
        )
        for r in refs
    ]


def _batch_to_read(batch: GenerationBatch) -> GenerationBatchRead:
    assert batch.created_at is not None
    return GenerationBatchRead(
        id=batch.id,
        session_id=batch.session_id,
        project_id=batch.project_id,
        skill_run_id=batch.skill_run_id,
        batch_number=batch.batch_number,
        generation_kind=batch.generation_kind.value,
        story_count=batch.story_count,
        status=batch.status.value,
        assumptions_acknowledged=batch.assumptions_acknowledged,
        created_at=batch.created_at,
    )


# ── Export ──


@router.post("/sessions/{session_id}/user-stories/export")
def export_stories(
    session_id: UUID,
    body: StoryExportRequest,
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> Response:
    from reqpilot.application.exports.markdown_renderer import (
        MarkdownUserStoryExportRenderer,
    )
    from reqpilot.application.exports.text_renderer import TextUserStoryExportRenderer
    from reqpilot.application.exports.xlsx_renderer import XlsxUserStoryExportRenderer
    from reqpilot.application.services.story_export_service import StoryExportService
    from reqpilot.domain.errors import (
        SessionNotFoundError,
        StoryExportAdoptedVersionNotFoundError,
        StoryExportAdoptedVersionRequiredError,
        StoryExportDiscardedStoryError,
        StoryExportEmptySelectionError,
        StoryExportInvalidFormatError,
        StoryExportInvalidScopeError,
        StoryExportNoStoriesError,
        StoryExportStoryNotFoundError,
    )

    svc = StoryExportService(uow_factory)
    try:
        document = svc.build_export_document(
            session_id=session_id,
            scope=body.scope,
            format=body.format,
            story_ids=body.story_ids if body.story_ids else None,
        )
    except StoryExportInvalidFormatError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except StoryExportInvalidScopeError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except StoryExportEmptySelectionError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except StoryExportNoStoriesError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except StoryExportStoryNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except StoryExportDiscardedStoryError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except StoryExportAdoptedVersionRequiredError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except StoryExportAdoptedVersionNotFoundError as e:
        raise HTTPException(status_code=500, detail=str(e)) from e
    except SessionNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e

    # 选择 Renderer
    renderers: dict[str, object] = {
        "markdown": MarkdownUserStoryExportRenderer(),
        "txt": TextUserStoryExportRenderer(),
        "xlsx": XlsxUserStoryExportRenderer(),
    }
    renderer = renderers[body.format]
    rendered = renderer.render(document)  # type: ignore[attr-defined]

    filename = _build_export_filename(document, rendered.extension)
    content = rendered.content
    if rendered.bom:
        content = rendered.bom + content

    headers: dict[str, str] = {
        "Content-Disposition": _build_content_disposition(filename),
        "Cache-Control": "no-store",
    }
    return Response(
        content=content,
        media_type=rendered.media_type,
        headers=headers,
    )


def _build_export_filename(document: UserStoryExportDocument, extension: str) -> str:
    """构建中文文件名 + ASCII fallback。"""
    ts = document.generated_at.strftime("%Y%m%d-%H%M")
    if document.project_name:
        base = f"ReqPilot_{document.project_name}_用户故事_{ts}"
    elif document.session_title:
        base = f"ReqPilot_{document.session_title}_用户故事_{ts}"
    else:
        base = f"ReqPilot_临时会话_用户故事_{ts}"
    # 清理 Windows 非法字符
    safe = "".join(c for c in base if c not in r'\/:*?"<>|')
    # 限制长度
    if len(safe) > 200:
        safe = safe[:200]
    return safe + extension


def _build_content_disposition(filename: str) -> str:
    """构建 Content-Disposition header，含 filename* (RFC 5987)。"""
    from urllib.parse import quote

    ascii_fallback = "ReqPilot_user_stories_export" + filename[filename.rfind(".") :]
    encoded = quote(filename, safe="")
    return f"attachment; filename=\"{ascii_fallback}\"; filename*=UTF-8''{encoded}"
