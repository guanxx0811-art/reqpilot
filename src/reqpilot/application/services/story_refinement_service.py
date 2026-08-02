"""StoryRefinementService——AI refinement、人工编辑、split/merge、字段级 diff。"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from hashlib import sha256
from json import dumps
from uuid import UUID, uuid4

from reqpilot.ai.skills.executor import SkillExecutionRequest, SkillExecutor
from reqpilot.ai.skills.story_refinement_schemas import (
    RefinementResult,
    StoryRefinementInput,
    StoryRefinementOutput,
)
from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.domain.brainstorm.entity import SkillRun
from reqpilot.domain.brainstorm.story_entity import (
    UserStory,
    UserStorySourceRef,
    UserStoryVersion,
)
from reqpilot.domain.brainstorm.story_state import (
    is_version_adopted,
)
from reqpilot.domain.enums import (
    SkillRunResultStatus,
    SkillRunStatus,
    StoryChangeSource,
)
from reqpilot.domain.errors import (
    RequestIdPayloadConflictError,
    SkillRunAlreadyActiveError,
    StaleSkillResultError,
    StoryDiscardedError,
    StoryNotFoundError,
    StoryRefinementOutputInvalidError,
    StoryVersionNotFoundError,
    StoryVersionRowConflictError,
)


class StoryRefinementService:
    """User Story 调整服务——AI refinement、人工编辑、split/merge、版本对比。"""

    def __init__(
        self,
        uow_factory: Callable[[], UnitOfWork],
        executor: SkillExecutor,
        skill_run_service: object | None = None,  # no longer unused; kept for DI compatibility
    ) -> None:
        self._uow_factory = uow_factory
        self._executor = executor

    # ── AI Refinement ──

    def refine(
        self,
        session_id: UUID,
        story_id: UUID,
        operation: str,
        user_instruction: str,
        request_id: UUID,
        generation_intent_id: UUID,
        *,
        related_story_ids: list[UUID] | None = None,
        base_version_id: UUID | None = None,
    ) -> dict[str, object]:
        """AI 调整——创建 SkillRun、执行模型、持久化新版本。

        新增 SkillRun 持久化与幂等性：
        - 执行前创建真实 SkillRun（QUEUED）；
        - request_id + payload_fingerprint 幂等；
        - 成功/失败均更新 SkillRun 状态/provider/model/error/latency；
        - 失败不创建 Story version。
        """
        # ── Phase 1: Validate story + build context ──
        with self._uow_factory() as uow:
            story = uow.user_stories.get_by_id(story_id)
            if story is None:
                raise StoryNotFoundError(f"UserStory {story_id} 不存在")
            if story.discarded_at is not None:
                raise StoryDiscardedError(f"UserStory {story_id} 已废弃")

            version_summary: dict[str, object] = {}
            if base_version_id is not None:
                v = uow.user_story_versions.get_by_id(base_version_id)
                if v is None or v.story_id != story_id:
                    raise StoryVersionNotFoundError(
                        f"base_version_id {base_version_id} 不存在或不属于 Story {story_id}"
                    )
                version_summary = _build_version_summary(v)
            elif story.adopted_version_id is not None:
                v = uow.user_story_versions.get_by_id(story.adopted_version_id)
                if v is not None:
                    version_summary = _build_version_summary(v)

            related_summaries: list[dict[str, object]] = []
            if related_story_ids:
                for rid in related_story_ids:
                    rs = uow.user_stories.get_by_id(rid)
                    if rs is not None and rs.adopted_version_id is not None:
                        rv = uow.user_story_versions.get_by_id(rs.adopted_version_id)
                        if rv is not None:
                            related_summaries.append(_build_version_summary(rv))

            conclusions = uow.conclusion_items.list_by_session(session_id)

        skill_input = StoryRefinementInput(
            session_id=session_id,
            session_mode="project_bound",
            operation=operation,
            selected_story_id=story_id,
            selected_version_summary=version_summary,
            related_story_summaries=related_summaries,
            user_instruction=user_instruction,
            current_conclusions=[
                {"item_id": str(i.id), "category": i.category.value, "content": i.content[:300]}
                for i in conclusions
            ],
            skill_version="1.0.0",
            prompt_version="1.0.0",
            generation_intent_id=generation_intent_id,
        )

        # ── Phase 2: Create SkillRun + idempotency/active checks ──
        fp = _fingerprint(skill_input)
        skill_run, is_existing = self._create_skill_run(
            session_id=session_id,
            skill_name="user_story_refinement",
            skill_version="1.0.0",
            prompt_version="1.0.0",
            request_id=request_id,
            generation_intent_id=generation_intent_id,
            payload_fingerprint=fp,
        )

        # Idempotency: 已有相同 SkillRun → 跳过模型调用，直接返回已有结果
        if is_existing:
            return self._replay_existing_refinement(skill_run, session_id, story_id)

        # ── Phase 3: Execute model ──
        now = datetime.now(UTC)
        exec_request = SkillExecutionRequest(
            skill_name="user_story_refinement",
            skill_version="1.0.0",
            session_id=session_id,
            request_id=request_id,
            generation_intent_id=generation_intent_id,
            input_payload=skill_input,
        )
        exec_error: str | None = None
        try:
            exec_result = self._executor.execute(exec_request)
        except Exception as exc:
            exec_result = None
            exec_error = str(exc)

        # ── Phase 4: Update SkillRun + create version if successful ──
        with self._uow_factory() as uow:
            fresh = uow.skill_runs.get_by_id(skill_run.id)

            # Stale intent check
            newer = uow.skill_runs.find_newer_intent(session_id, generation_intent_id)
            if newer is not None:
                if fresh is not None:
                    fresh.result_status = SkillRunResultStatus.STALE
                    fresh.status = SkillRunStatus.FAILED
                    fresh.completed_at = datetime.now(UTC)
                    uow.skill_runs.update(fresh)
                    uow.commit()
                raise StaleSkillResultError(
                    f"SkillRun {skill_run.id} 的 generation_intent_id 已被更新的 intent 取代"
                )

            if fresh is None:
                raise StoryNotFoundError(f"SkillRun {skill_run.id} 不存在")

            # Validate output before updating SkillRun status
            raw_output = exec_result.output_payload if exec_result is not None else None
            output_valid = raw_output is not None and isinstance(raw_output, StoryRefinementOutput)

            # Update SkillRun status
            if (
                exec_result is not None
                and exec_result.status == SkillRunStatus.SUCCEEDED
                and output_valid
            ):
                fresh.status = SkillRunStatus.SUCCEEDED
                fresh.result_status = SkillRunResultStatus.VALID
                fresh.model_provider = exec_result.model_provider or None
                fresh.model_name = exec_result.model_name or None
                fresh.model_params_snapshot = {
                    "provider": fresh.model_provider,
                    "model": fresh.model_name,
                }
                fresh.error_type = None
            else:
                fresh.status = SkillRunStatus.FAILED
                fresh.error_type = exec_result.error if exec_result is not None else exec_error
            fresh.started_at = now
            fresh.completed_at = datetime.now(UTC)
            fresh.latency_ms = int((fresh.completed_at - now).total_seconds() * 1000)

            updated = uow.skill_runs.update(fresh)

            if not output_valid:
                uow.commit()
                raise StoryRefinementOutputInvalidError(
                    f"Refinement Skill 执行失败: {fresh.error_type or 'unknown'}"
                )

            # mypy: after the raise above, raw_output is guaranteed to be StoryRefinementOutput
            assert isinstance(raw_output, StoryRefinementOutput)
            output: StoryRefinementOutput = raw_output

            # Create version(s)
            refined_stories: list[str] = []
            new_version_id: str | None = None

            if output.new_candidate_version is not None:
                r = output.new_candidate_version
                version = self._create_new_version(
                    uow, story_id, r, change_source=StoryChangeSource.AI_REFINEMENT
                )
                if r.source_refs:
                    self._create_refs(uow, version.id, r.source_refs)
                refined_stories = [str(story_id)]
                new_version_id = str(version.id)

            for nr in output.new_candidate_stories:
                new_story = UserStory(
                    session_id=session_id,
                    origin_batch_id=None,
                    story_number=uow.user_stories.get_next_story_number(session_id),
                    project_id=story.project_id,
                )
                created_story = uow.user_stories.create(new_story)
                version = self._create_new_version(
                    uow,
                    created_story.id,
                    nr,
                    change_source=(
                        StoryChangeSource.SPLIT if operation == "split" else StoryChangeSource.MERGE
                    ),
                    source_story_ids=([story_id] if operation == "split" else related_story_ids),
                )
                if nr.source_refs:
                    self._create_refs(uow, version.id, nr.source_refs)
                refined_stories.append(str(created_story.id))

            uow.commit()
            return {
                "skill_run_id": str(updated.id),
                "refined_stories": refined_stories,
                "new_version_id": new_version_id,
                "change_summary": output.change_summary,
                "warnings": list(output.warnings),
            }

    def _create_skill_run(
        self,
        *,
        session_id: UUID,
        skill_name: str,
        skill_version: str,
        prompt_version: str,
        request_id: UUID,
        generation_intent_id: UUID,
        payload_fingerprint: str,
    ) -> tuple[SkillRun, bool]:
        """创建 SkillRun——幂等检查与 active 互斥。

        Returns (SkillRun, is_existing). is_existing=True 表示该 run 已存在，
        调用方应跳过模型执行直接返回已有结果。
        """
        with self._uow_factory() as uow:
            # Idempotency
            existing = uow.skill_runs.find_by_request_id(session_id, request_id)
            if existing is not None:
                if existing.payload_fingerprint == payload_fingerprint:
                    return existing, True
                raise RequestIdPayloadConflictError(
                    f"request_id {request_id} 已存在但 payload fingerprint 不同"
                )

            # Active mutual exclusion
            active = uow.skill_runs.find_active_by_session(session_id)
            if active is not None:
                raise SkillRunAlreadyActiveError(
                    f"Session {session_id} 已有活跃 SkillRun {active.id}"
                )

            run = SkillRun(
                session_id=session_id,
                skill_name=skill_name,
                skill_version=skill_version,
                prompt_version=prompt_version,
                request_id=request_id,
                generation_intent_id=generation_intent_id,
                payload_fingerprint=payload_fingerprint,
                status=SkillRunStatus.QUEUED,
            )
            created = uow.skill_runs.create(run)
            uow.commit()
            return created, False

    # ── 人工操作 ──

    def manual_create(
        self,
        session_id: UUID,
        title: str,
        user_role: str,
        goal: str,
        business_value: str,
        *,
        description: str = "",
        acceptance_criteria: list[str] | None = None,
        business_rules: list[str] | None = None,
        assumptions: list[str] | None = None,
        dependencies: list[str] | None = None,
        risks: list[str] | None = None,
        priority: str | None = None,
        adopt_immediately: bool = False,
    ) -> UserStory:
        with self._uow_factory() as uow:
            session = uow.brainstorm_sessions.get_by_id_any(session_id)
            if session is None:
                raise StoryNotFoundError(f"BrainstormSession {session_id} 不存在")
            story_number = uow.user_stories.get_next_story_number(session_id)
            story = UserStory(
                session_id=session_id,
                origin_batch_id=None,
                story_number=story_number,
                project_id=session.project_id,
            )
            created_story = uow.user_stories.create(story)

            vn = uow.user_story_versions.get_next_version_number(created_story.id)
            version = UserStoryVersion(
                story_id=created_story.id,
                version_number=vn,
                title=title,
                user_role=user_role,
                goal=goal,
                business_value=business_value,
                description=description,
                acceptance_criteria=acceptance_criteria or [],
                business_rules=business_rules or [],
                assumptions=assumptions or [],
                dependencies=dependencies or [],
                risks=risks or [],
                priority=priority,
                change_source=StoryChangeSource.USER_CREATED,
            )
            created_version = uow.user_story_versions.create(version)

            if adopt_immediately:
                created_story.adopt_version(created_version.id)
                created_story = uow.user_stories.update(created_story, expected_row_version=0)

            uow.commit()
            return created_story

    def manual_edit(
        self,
        story_id: UUID,
        title: str,
        user_role: str,
        goal: str,
        business_value: str,
        *,
        expected_row_version: int,
        change_reason: str = "",
        adopt_immediately: bool = False,
        description: str = "",
        acceptance_criteria: list[str] | None = None,
        business_rules: list[str] | None = None,
        assumptions: list[str] | None = None,
        dependencies: list[str] | None = None,
        risks: list[str] | None = None,
        priority: str | None = None,
    ) -> UserStoryVersion:
        with self._uow_factory() as uow:
            story = uow.user_stories.get_by_id(story_id)
            if story is None:
                raise StoryNotFoundError(f"UserStory {story_id} 不存在")

            if expected_row_version is not None and story.row_version != expected_row_version:
                raise StoryVersionRowConflictError(
                    f"Story {story_id} row_version {story.row_version} "
                    f"!= expected {expected_row_version}"
                )

            vn = uow.user_story_versions.get_next_version_number(story_id)
            version = UserStoryVersion(
                story_id=story_id,
                version_number=vn,
                title=title,
                user_role=user_role,
                goal=goal,
                business_value=business_value,
                description=description,
                acceptance_criteria=acceptance_criteria or [],
                business_rules=business_rules or [],
                assumptions=assumptions or [],
                dependencies=dependencies or [],
                risks=risks or [],
                priority=priority,
                change_source=StoryChangeSource.USER_EDIT,
                change_reason=change_reason,
            )
            created_version = uow.user_story_versions.create(version)

            if adopt_immediately:
                story.adopt_version(created_version.id)
                uow.user_stories.update(story, expected_row_version=expected_row_version)

            uow.commit()
            return created_version

    # ── 版本比较 ──

    def compare_versions(
        self, story_id: UUID, version_a: int, version_b: int
    ) -> list[dict[str, object]]:
        with self._uow_factory() as uow:
            story = uow.user_stories.get_by_id(story_id)
            if story is None:
                raise StoryNotFoundError(f"UserStory {story_id} 不存在")
            v1 = uow.user_story_versions.get_by_story_and_number(story_id, version_a)
            v2 = uow.user_story_versions.get_by_story_and_number(story_id, version_b)
            if v1 is None or v2 is None:
                return []

        a_adopted = is_version_adopted(v1.id, story.adopted_version_id)
        b_adopted = is_version_adopted(v2.id, story.adopted_version_id)

        fields = [
            ("title", v1.title, v2.title),
            ("user_role", v1.user_role, v2.user_role),
            ("goal", v1.goal, v2.goal),
            ("business_value", v1.business_value, v2.business_value),
            ("description", v1.description, v2.description),
        ]
        diffs: list[dict[str, object]] = []
        for name, old, new in fields:
            if old == new:
                diffs.append(
                    {
                        "field_name": name,
                        "old_value": old,
                        "new_value": new,
                        "change_type": "unchanged",
                        "left_is_adopted": a_adopted,
                        "right_is_adopted": b_adopted,
                    }
                )
            else:
                diffs.append(
                    {
                        "field_name": name,
                        "old_value": old,
                        "new_value": new,
                        "change_type": "changed",
                        "left_is_adopted": a_adopted,
                        "right_is_adopted": b_adopted,
                    }
                )

        for arr_name, old_arr, new_arr in [
            ("acceptance_criteria", v1.acceptance_criteria, v2.acceptance_criteria),
            ("business_rules", v1.business_rules, v2.business_rules),
            ("assumptions", v1.assumptions, v2.assumptions),
            ("dependencies", v1.dependencies, v2.dependencies),
            ("risks", v1.risks, v2.risks),
        ]:
            if old_arr == new_arr:
                ct = "unchanged"
            elif not old_arr and new_arr:
                ct = "added"
            elif old_arr and not new_arr:
                ct = "removed"
            else:
                ct = "changed"
            diffs.append(
                {
                    "field_name": arr_name,
                    "old_value": old_arr,
                    "new_value": new_arr,
                    "change_type": ct,
                    "left_is_adopted": a_adopted,
                    "right_is_adopted": b_adopted,
                }
            )

        return diffs

    # ── helpers ──

    def _replay_existing_refinement(
        self, skill_run: SkillRun, session_id: UUID, story_id: UUID
    ) -> dict[str, object]:
        """幂等重放——SkillRun 已存在时重建返回结果，不重复调用模型。

        从数据库读取该 Story 的最新版本（最高 version_number），
        构造与首次调用等价的返回结构。
        """
        with self._uow_factory() as uow:
            versions = uow.user_story_versions.list_by_story(story_id)
        # 最新版本即本次 refinement 创建的版本
        if versions:
            latest = max(versions, key=lambda v: v.version_number)
            if latest.change_source in (
                StoryChangeSource.AI_REFINEMENT,
                StoryChangeSource.SPLIT,
                StoryChangeSource.MERGE,
            ):
                return {
                    "skill_run_id": str(skill_run.id),
                    "refined_stories": [str(story_id)],
                    "new_version_id": str(latest.id),
                    "change_summary": "",
                    "warnings": [],
                }
        # 无匹配版本时返回空结果
        return {
            "skill_run_id": str(skill_run.id),
            "refined_stories": [],
            "new_version_id": None,
            "change_summary": "",
            "warnings": [],
        }

    def _create_new_version(
        self,
        uow: UnitOfWork,
        story_id: UUID,
        r: RefinementResult,
        *,
        change_source: StoryChangeSource,
        source_story_ids: list[UUID] | None = None,
    ) -> UserStoryVersion:
        vn = uow.user_story_versions.get_next_version_number(story_id)
        version = UserStoryVersion(
            story_id=story_id,
            version_number=vn,
            title=r.title,
            user_role=r.user_role,
            goal=r.goal,
            business_value=r.business_value,
            description=r.description,
            acceptance_criteria=r.acceptance_criteria,
            business_rules=r.business_rules,
            assumptions=r.assumptions,
            dependencies=r.dependencies,
            risks=r.risks,
            priority=r.priority,
            change_source=change_source,
            source_story_ids=source_story_ids,
        )
        return uow.user_story_versions.create(version)

    def _create_refs(
        self, uow: UnitOfWork, version_id: UUID, refs: list[dict[str, object]]
    ) -> None:
        entities = [
            UserStorySourceRef(
                story_version_id=version_id,
                field_name=str(ref.get("field_name", "description")),
                source_type=str(ref.get("source_type", "ai_inference")),
                source_id=UUID(str(ref.get("source_id", uuid4()))),
                is_inference=ref.get("source_type") == "ai_inference",
                display_label=str(ref.get("display_label", "")),
            )
            for ref in refs
        ]
        if entities:
            uow.user_story_source_refs.create_batch(entities)


def _fingerprint(payload: object) -> str:
    """计算 payload 的 SHA-256 fingerprint（前 64 字符）。"""
    if hasattr(payload, "model_dump"):
        raw = dumps(payload.model_dump(), sort_keys=True, default=str)
    else:
        raw = dumps(payload, sort_keys=True, default=str)
    return sha256(raw.encode()).hexdigest()[:64]


def _build_version_summary(v: UserStoryVersion) -> dict[str, object]:
    return {
        "version_id": str(v.id),
        "version_number": v.version_number,
        "title": v.title,
        "user_role": v.user_role,
        "goal": v.goal,
        "business_value": v.business_value,
        "description": v.description,
    }
