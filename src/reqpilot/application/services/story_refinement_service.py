"""StoryRefinementService——AI refinement、人工编辑、split/merge、字段级 diff。"""

from __future__ import annotations

from collections.abc import Callable
from uuid import UUID, uuid4

from reqpilot.ai.skills.executor import SkillExecutionRequest, SkillExecutor
from reqpilot.ai.skills.story_refinement_schemas import (
    RefinementResult,
    StoryRefinementInput,
    StoryRefinementOutput,
)
from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.application.services.skill_run_service import SkillRunService
from reqpilot.domain.brainstorm.story_entity import (
    UserStory,
    UserStorySourceRef,
    UserStoryVersion,
)
from reqpilot.domain.brainstorm.story_state import (
    is_version_adopted,
)
from reqpilot.domain.enums import StoryChangeSource
from reqpilot.domain.errors import (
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
        skill_run_service: SkillRunService,
    ) -> None:
        self._uow_factory = uow_factory
        self._executor = executor
        self._skill_run_service = skill_run_service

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
        """AI 调整——创建新版本（或 split/merge 新 Story）。"""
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

        # Execute Skill
        exec_request = SkillExecutionRequest(
            skill_name="user_story_refinement",
            skill_version="1.0.0",
            session_id=session_id,
            request_id=request_id,
            generation_intent_id=generation_intent_id,
            input_payload=skill_input,
        )
        exec_result = self._executor.execute(exec_request)

        output = exec_result.output_payload
        if output is None or not isinstance(output, StoryRefinementOutput):
            raise StoryRefinementOutputInvalidError("Refinement Skill 执行失败")

        # Persist
        with self._uow_factory() as uow:
            refined_stories: list[str] = []
            new_version_id: str | None = None

            # Single story modification
            if output.new_candidate_version is not None:
                r = output.new_candidate_version
                version = self._create_new_version(
                    uow, story_id, r, change_source=StoryChangeSource.AI_REFINEMENT
                )
                # Source refs
                if r.source_refs:
                    self._create_refs(uow, version.id, r.source_refs)
                refined_stories = [str(story_id)]
                new_version_id = str(version.id)

            # Split / Merge
            for nr in output.new_candidate_stories:
                new_story = UserStory(
                    session_id=story.session_id,
                    origin_batch_id=None,
                    story_number=uow.user_stories.get_next_story_number(story.session_id),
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
                "refined_stories": refined_stories,
                "new_version_id": new_version_id,
                "change_summary": output.change_summary,
                "warnings": list(output.warnings),
            }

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

        # Array fields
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
