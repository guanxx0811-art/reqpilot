"""StoryGenerationService——readiness 检查和 Story 生成编排。"""

from __future__ import annotations

from collections.abc import Callable
from hashlib import sha256
from json import dumps
from uuid import UUID, uuid4

from reqpilot.ai.skills.executor import SkillExecutionRequest, SkillExecutor
from reqpilot.ai.skills.story_generation_schemas import (
    StoryGenerationConclusionRef,
    StoryGenerationInput,
    StoryGenerationOutput,
)
from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.domain.brainstorm.story_entity import (
    GenerationBatch,
    UserStory,
    UserStorySourceRef,
    UserStoryVersion,
)
from reqpilot.domain.enums import (
    ConclusionItemStatus,
    GenerationKind,
    StoryChangeSource,
    StoryGenerationReadiness,
)
from reqpilot.domain.errors import (
    SessionNotFoundError,
    StaleSkillResultError,
    StoryGenerationAcknowledgementRequiredError,
    StoryGenerationEmptyResultError,
    StoryGenerationNotReadyError,
    StoryGenerationOutputInvalidError,
)


class StoryGenerationService:
    """User Story 生成服务——readiness 检查 + batch 生成编排。"""

    def __init__(
        self,
        uow_factory: Callable[[], UnitOfWork],
        executor: SkillExecutor,
    ) -> None:
        self._uow_factory = uow_factory
        self._executor = executor

    def check_readiness(self, session_id: UUID) -> dict[str, object]:
        """检查当前 session 的 User Story 生成准备度。"""
        with self._uow_factory() as uow:
            items = uow.conclusion_items.list_by_session(session_id)
        confirmed = [i for i in items if i.status == ConclusionItemStatus.CONFIRMED]
        ai_suggested = [i for i in items if i.status == ConclusionItemStatus.AI_SUGGESTED]
        needs_clarification = [
            i for i in items if i.status == ConclusionItemStatus.NEEDS_CLARIFICATION
        ]

        unresolved = ai_suggested + needs_clarification
        readiness: str
        can_generate: bool
        requires_ack: bool
        blocking_reasons: list[str] = []

        if len(confirmed) == 0:
            readiness = StoryGenerationReadiness.INSUFFICIENT.value
            can_generate = False
            requires_ack = False
            blocking_reasons.append("确认信息不足，至少需要 1 条已确认结论")
        elif len(unresolved) > 0:
            readiness = StoryGenerationReadiness.PARTIAL.value
            can_generate = True
            requires_ack = True
        else:
            readiness = StoryGenerationReadiness.READY.value
            can_generate = True
            requires_ack = False

        return {
            "can_generate": can_generate,
            "readiness": readiness,
            "confirmed_count": len(confirmed),
            "ai_suggested_count": len(ai_suggested),
            "needs_clarification_count": len(needs_clarification),
            "unresolved_items": [
                {
                    "item_id": str(i.id),
                    "category": i.category.value,
                    "content": i.content[:200],
                    "status": i.status.value,
                }
                for i in unresolved
            ],
            "requires_acknowledgement": requires_ack,
            "blocking_reasons": blocking_reasons,
        }

    def generate(
        self,
        session_id: UUID,
        generation_kind: GenerationKind,
        request_id: UUID,
        generation_intent_id: UUID,
        *,
        user_acknowledgment: bool = False,
        selected_story_ids: list[UUID] | None = None,
    ) -> GenerationBatch:
        """执行 User Story 生成——完整事务编排。"""
        # Phase 1: readiness + session validation
        readiness = self.check_readiness(session_id)
        if not readiness["can_generate"]:
            raise StoryGenerationNotReadyError(
                f"Session {session_id} 确认信息不足: {readiness['blocking_reasons']}"
            )
        if readiness["requires_acknowledgement"] and not user_acknowledgment:
            raise StoryGenerationAcknowledgementRequiredError(
                "存在未确认项，需要用户显式确认后继续"
            )

        with self._uow_factory() as uow:
            session = uow.brainstorm_sessions.get_by_id_any(session_id)
            if session is None:
                raise SessionNotFoundError(f"BrainstormSession {session_id} 不存在")

            # Phase 2: build Skill input
            items = uow.conclusion_items.list_by_session(session_id)
            confirmed = [i for i in items if i.status == ConclusionItemStatus.CONFIRMED]
            unresolved = [i for i in items if i.status != ConclusionItemStatus.CONFIRMED]
            assumptions: list[str] = []

            skill_input = StoryGenerationInput(
                session_id=session_id,
                session_mode=session.mode.value,
                project_id=session.project_id,
                generation_kind=generation_kind.value,
                current_conclusions=[
                    StoryGenerationConclusionRef(
                        item_id=i.id,
                        category=i.category.value,
                        content=i.content[:300],
                        status=i.status.value,
                    )
                    for i in items
                ],
                confirmed_conclusions=[
                    StoryGenerationConclusionRef(
                        item_id=i.id,
                        category=i.category.value,
                        content=i.content[:300],
                        status=i.status.value,
                    )
                    for i in confirmed
                ],
                unresolved_items=[
                    StoryGenerationConclusionRef(
                        item_id=i.id,
                        category=i.category.value,
                        content=i.content[:300],
                        status=i.status.value,
                    )
                    for i in unresolved
                ],
                assumptions=assumptions,
                user_acknowledgment=user_acknowledgment,
                selected_story_ids=selected_story_ids or [],
                current_story_summaries=(
                    self._build_story_summaries(uow, selected_story_ids)
                    if selected_story_ids
                    else []
                ),
                skill_version="1.0.0",
                prompt_version="1.0.0",
                generation_intent_id=generation_intent_id,
            )

        # Phase 3: execute Skill
        exec_request = SkillExecutionRequest(
            skill_name="user_story_generation",
            skill_version="1.0.0",
            session_id=session_id,
            request_id=request_id,
            generation_intent_id=generation_intent_id,
            input_payload=skill_input,
        )
        exec_result = self._executor.execute(exec_request)

        output = exec_result.output_payload
        if output is None or not isinstance(output, StoryGenerationOutput):
            raise StoryGenerationEmptyResultError("Skill 执行失败，无有效输出")

        # Phase 4: Schema validation
        self._validate_output(output)

        # Phase 5: database transaction
        return self._persist_batch(
            session_id,
            session.project_id,
            generation_kind,
            request_id,
            generation_intent_id,
            output,
            selected_story_ids or [],
            model_provider=exec_result.model_provider,
            model_name=exec_result.model_name,
        )

    def _validate_output(self, output: StoryGenerationOutput) -> None:
        if len(output.stories) == 0:
            raise StoryGenerationEmptyResultError("Skill 输出 0 条 Story")
        for s in output.stories:
            if not s.title.strip():
                raise StoryGenerationOutputInvalidError("Story title 不能为空")
            if not s.user_role.strip():
                raise StoryGenerationOutputInvalidError("Story user_role 不能为空")
            if not s.goal.strip():
                raise StoryGenerationOutputInvalidError("Story goal 不能为空")
            if not s.business_value.strip():
                raise StoryGenerationOutputInvalidError("Story business_value 不能为空")
            if len(s.acceptance_criteria) == 0:
                raise StoryGenerationOutputInvalidError("acceptance_criteria 至少一条")
            for ac in s.acceptance_criteria:
                if not ac.strip():
                    raise StoryGenerationOutputInvalidError("acceptance_criteria 每项不能为空")

    def _persist_batch(
        self,
        session_id: UUID,
        project_id: UUID | None,
        generation_kind: GenerationKind,
        request_id: UUID,
        generation_intent_id: UUID,
        output: StoryGenerationOutput,
        selected_story_ids: list[UUID],
        *,
        model_provider: str = "",
        model_name: str = "",
    ) -> GenerationBatch:
        with self._uow_factory() as uow:
            # Check idempotency
            existing = uow.generation_batches.find_by_request_id(session_id, request_id)
            if existing is not None:
                fp = _fingerprint(output)
                if existing.payload_fingerprint == fp:
                    return existing
                from reqpilot.domain.errors import RequestIdPayloadConflictError

                raise RequestIdPayloadConflictError(
                    f"request_id {request_id} 已存在但 payload 不同"
                )

            # Check stale
            newer = uow.skill_runs.find_newer_intent(session_id, generation_intent_id)
            if newer is not None:
                raise StaleSkillResultError(
                    f"generation_intent_id {generation_intent_id} 已被更新的 intent 取代"
                )

            # Create SkillRun audit
            from reqpilot.domain.brainstorm.entity import SkillRun
            from reqpilot.domain.enums import SkillRunStatus

            skill_run = SkillRun(
                session_id=session_id,
                skill_name="user_story_generation",
                skill_version="1.0.0",
                prompt_version="1.0.0",
                request_id=request_id,
                generation_intent_id=generation_intent_id,
                payload_fingerprint=_fingerprint(output),
                status=SkillRunStatus.SUCCEEDED,
                model_provider=model_provider or None,
                model_name=model_name or None,
            )
            created_run = uow.skill_runs.create(skill_run)

            # Create GenerationBatch
            batch_number = uow.generation_batches.get_next_batch_number(session_id)
            batch = GenerationBatch(
                session_id=session_id,
                skill_run_id=created_run.id,
                request_id=request_id,
                generation_intent_id=generation_intent_id,
                batch_number=batch_number,
                generation_kind=generation_kind,
                story_count=len(output.stories),
                project_id=project_id,
                payload_fingerprint=_fingerprint(output),
                assumptions_acknowledged=(
                    False  # 10B1-C tracks via contains_assumptions on stories
                ),
            )
            created_batch = uow.generation_batches.create(batch)

            # Create stories + versions + source refs
            for candidate in output.stories:
                story_number = uow.user_stories.get_next_story_number(session_id)
                story = UserStory(
                    session_id=session_id,
                    origin_batch_id=created_batch.id,
                    story_number=story_number,
                    project_id=project_id,
                    contains_assumptions=bool(output.assumptions),
                )
                created_story = uow.user_stories.create(story)

                version_number = uow.user_story_versions.get_next_version_number(created_story.id)
                version = UserStoryVersion(
                    story_id=created_story.id,
                    version_number=version_number,
                    title=candidate.title,
                    user_role=candidate.user_role,
                    goal=candidate.goal,
                    business_value=candidate.business_value,
                    description=candidate.description,
                    acceptance_criteria=candidate.acceptance_criteria,
                    business_rules=candidate.business_rules,
                    assumptions=candidate.assumptions,
                    dependencies=candidate.dependencies,
                    risks=candidate.risks,
                    priority=candidate.priority,
                    change_source=StoryChangeSource.AI_GENERATION,
                    source_batch_id=created_batch.id,
                    source_skill_run_id=created_run.id,
                )
                created_version = uow.user_story_versions.create(version)

                if candidate.source_refs:
                    refs = [
                        UserStorySourceRef(
                            story_version_id=created_version.id,
                            field_name=str(ref.get("field_name", "description")),
                            source_type=str(ref.get("source_type", "ai_inference")),
                            source_id=UUID(str(ref.get("source_id", uuid4()))),
                            is_inference=ref.get("source_type") == "ai_inference",
                            display_label=str(ref.get("display_label", "")),
                        )
                        for ref in candidate.source_refs
                    ]
                    uow.user_story_source_refs.create_batch(refs)

            uow.commit()
            return created_batch

    def _build_story_summaries(
        self, uow: UnitOfWork, story_ids: list[UUID] | None
    ) -> list[dict[str, object]]:
        if not story_ids:
            return []
        result: list[dict[str, object]] = []
        for sid in story_ids:
            story = uow.user_stories.get_by_id(sid)
            if story is not None:
                summary: dict[str, object] = {
                    "story_id": str(story.id),
                    "status": story.status.value,
                    "story_number": story.story_number,
                }
                if story.adopted_version_id is not None:
                    v = uow.user_story_versions.get_by_id(story.adopted_version_id)
                    if v is not None:
                        summary["title"] = v.title
                        summary["user_role"] = v.user_role
                        summary["goal"] = v.goal
                        summary["business_value"] = v.business_value
                result.append(summary)
        return result


def _fingerprint(payload: object) -> str:
    if hasattr(payload, "model_dump"):
        raw = dumps(payload.model_dump(), sort_keys=True, default=str)
    else:
        raw = dumps(payload, sort_keys=True, default=str)
    return sha256(raw.encode()).hexdigest()[:64]
