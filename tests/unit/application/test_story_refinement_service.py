"""StoryRefinementService 单元测试——F4 base_version_id、SkillRun 持久化与幂等。"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID, uuid4

import pytest

from reqpilot.ai.skills.executor import SkillExecutionRequest, SkillExecutionResult
from reqpilot.ai.skills.registry import SkillRegistry
from reqpilot.ai.skills.story_refinement_schemas import (
    RefinementResult,
    StoryRefinementInput,
    StoryRefinementOutput,
)
from reqpilot.application.services.story_refinement_service import StoryRefinementService
from reqpilot.domain.brainstorm.entity import SkillRun
from reqpilot.domain.brainstorm.story_entity import (
    UserStorySourceRef,
    UserStoryVersion,
)
from reqpilot.domain.enums import (
    SkillRunStatus,
    StoryChangeSource,
)
from reqpilot.domain.errors import (
    RequestIdPayloadConflictError,
    StoryDiscardedError,
    StoryNotFoundError,
    StoryRefinementOutputInvalidError,
    StoryVersionNotFoundError,
)

# ── Fake repositories ──


@dataclass
class FakeUserStory:
    id: UUID
    session_id: UUID
    status: str = "draft"
    adopted_version_id: UUID | None = None
    discarded_at: str | None = None
    project_id: UUID | None = None

    def adopt_version(self, version_id: UUID) -> None:
        self.adopted_version_id = version_id


class FakeUserStoryRepository:
    def __init__(self) -> None:
        self.stories: dict[UUID, FakeUserStory] = {}

    def get_by_id(self, story_id: UUID) -> FakeUserStory | None:
        return self.stories.get(story_id)

    def create(self, story: FakeUserStory) -> FakeUserStory:
        self.stories[story.id] = story
        return story

    def get_next_story_number(self, session_id: UUID) -> int:
        cnt = sum(1 for s in self.stories.values() if s.session_id == session_id)
        return cnt + 1


class FakeUserStoryVersionRepository:
    def __init__(self) -> None:
        self.versions: dict[UUID, UserStoryVersion] = {}
        self._bv: list[UserStorySourceRef] = []

    def get_by_id(self, version_id: UUID) -> UserStoryVersion | None:
        return self.versions.get(version_id)

    def get_next_version_number(self, story_id: UUID) -> int:
        cnt = sum(1 for v in self.versions.values() if v.story_id == story_id)
        return cnt + 1

    def create(self, version: UserStoryVersion) -> UserStoryVersion:
        self.versions[version.id] = version
        return version

    def create_batch(self, entities: list[UserStorySourceRef]) -> None:
        self._bv.extend(entities)

    def list_by_story(self, story_id: UUID) -> list[UserStoryVersion]:
        return [v for v in self.versions.values() if v.story_id == story_id]

    def get_by_story_and_number(
        self, story_id: UUID, version_number: int
    ) -> UserStoryVersion | None:
        for v in self.versions.values():
            if v.story_id == story_id and v.version_number == version_number:
                return v
        return None


class FakeConclusionItemRepository:
    def list_by_session(self, session_id: UUID) -> list:
        return []


@dataclass
class FakeBrainstormSession:
    id: UUID
    project_id: UUID | None = None


class FakeBrainstormSessionRepository:
    def __init__(self) -> None:
        self._sessions: dict[UUID, FakeBrainstormSession] = {}

    def get_by_id_any(self, session_id: UUID) -> FakeBrainstormSession | None:
        return self._sessions.get(session_id)


class FakeSkillRunRepository:
    """Fake SkillRun 仓库——支持幂等、active 与 stale intent 检查。"""

    def __init__(self) -> None:
        self.runs: dict[UUID, SkillRun] = {}

    def create(self, run: SkillRun) -> SkillRun:
        self.runs[run.id] = run
        return run

    def get_by_id(self, run_id: UUID) -> SkillRun | None:
        return self.runs.get(run_id)

    def update(self, run: SkillRun) -> SkillRun:
        self.runs[run.id] = run
        return run

    def find_by_request_id(self, session_id: UUID, request_id: UUID) -> SkillRun | None:
        for r in self.runs.values():
            if r.session_id == session_id and r.request_id == request_id:
                return r
        return None

    def find_active_by_session(self, session_id: UUID) -> SkillRun | None:
        for r in self.runs.values():
            if r.session_id == session_id and r.status in (
                SkillRunStatus.QUEUED,
                SkillRunStatus.RUNNING,
            ):
                return r
        return None

    def find_newer_intent(self, session_id: UUID, generation_intent_id: UUID) -> SkillRun | None:
        return None


class FakeUoW:
    def __init__(self) -> None:
        self.user_stories = FakeUserStoryRepository()
        self.user_story_versions = FakeUserStoryVersionRepository()
        self.conclusion_items = FakeConclusionItemRepository()
        self.user_story_source_refs = FakeUserStoryVersionRepository()
        self.brainstorm_sessions = FakeBrainstormSessionRepository()
        self.skill_runs = FakeSkillRunRepository()
        self.committed = False

    def commit(self) -> None:
        self.committed = True

    def __enter__(self) -> FakeUoW:
        return self

    def __exit__(self, *args: object) -> None:
        pass


# ── Fake SkillExecutor ──


class FakeSkillRegistry(SkillRegistry):
    def __init__(self) -> None:
        pass

    def get(self, skill_name: str) -> object:
        return type(
            "_Def",
            (),
            {"version": "1.0.0", "model_role": "standard", "output_schema": StoryRefinementOutput},
        )()


def _make_refinement_output(
    title: str = "优化后标题",
    change_summary: str = "优化了标题和描述",
) -> StoryRefinementOutput:
    return StoryRefinementOutput(
        new_candidate_version=RefinementResult(
            title=title,
            user_role="测试角色",
            goal="优化后目标",
            business_value="优化后价值",
            description="优化后描述",
            acceptance_criteria=["AC1", "AC2"],
            change_summary=change_summary,
        ),
        change_summary=change_summary,
        warnings=[],
    )


class FakeSkillExecutor:
    """确定性 fake SkillExecutor，返回预先配置的输出。"""

    def __init__(
        self,
        output: StoryRefinementOutput | None = None,
        fail: bool = False,
        error_msg: str = "model error",
    ) -> None:
        self._output = output or _make_refinement_output()
        self._fail = fail
        self._error_msg = error_msg
        self.calls: list[SkillExecutionRequest] = []

    def execute(self, request: SkillExecutionRequest) -> SkillExecutionResult:
        self.calls.append(request)
        if self._fail:
            return SkillExecutionResult(
                skill_name=request.skill_name,
                skill_version=request.skill_version,
                task_id=request.generation_intent_id,
                status=SkillRunStatus.FAILED,
                output_payload=None,
                model_provider="fake",
                model_name="stub",
                error=self._error_msg,
            )
        return SkillExecutionResult(
            skill_name=request.skill_name,
            skill_version=request.skill_version,
            task_id=request.generation_intent_id,
            status=SkillRunStatus.SUCCEEDED,
            output_payload=self._output,
            model_provider="fake",
            model_name="stub",
            error=None,
        )


# ── Helpers ──


def _make_service(
    uow: FakeUoW | None = None,
    executor: FakeSkillExecutor | None = None,
) -> StoryRefinementService:
    uow = uow or FakeUoW()
    executor = executor or FakeSkillExecutor()
    return StoryRefinementService(
        uow_factory=lambda: uow,
        executor=executor,  # type: ignore[arg-type]
        skill_run_service=None,
    )


def _make_version(story_id: UUID, **kwargs: object) -> UserStoryVersion:
    defaults: dict[str, object] = {
        "id": uuid4(),
        "story_id": story_id,
        "version_number": 1,
        "title": "基础版本",
        "user_role": "用户",
        "goal": "目标",
        "business_value": "价值",
        "description": "描述",
        "acceptance_criteria": ["AC1"],
        "business_rules": [],
        "assumptions": [],
        "dependencies": [],
        "risks": [],
        "priority": "medium",
        "change_source": StoryChangeSource.AI_GENERATION,
        "change_reason": "",
        "source_batch_id": None,
        "source_skill_run_id": None,
        "source_story_ids": None,
    }
    defaults.update({k: v for k, v in kwargs.items() if k in UserStoryVersion.__dataclass_fields__})  # type: ignore[attr-defined]
    return UserStoryVersion(**defaults)  # type: ignore[arg-type]


# ── Tests ──


class TestBaseVersionIdExplicit:
    """显式 base_version_id 被使用。"""

    def test_uses_explicit_base_version_when_provided(self) -> None:
        story_id = uuid4()
        base_vid = uuid4()
        base_version = _make_version(story_id, id=base_vid, title="指定的基础版本")

        uow = FakeUoW()
        uow.user_stories.stories[story_id] = FakeUserStory(
            id=story_id, session_id=uuid4(), adopted_version_id=uuid4()
        )
        uow.user_story_versions.versions[base_vid] = base_version

        executor = FakeSkillExecutor()
        svc = _make_service(uow, executor)

        svc.refine(
            session_id=uow.user_stories.stories[story_id].session_id,
            story_id=story_id,
            operation="rewrite",
            user_instruction="优化标题",
            request_id=uuid4(),
            generation_intent_id=uuid4(),
            base_version_id=base_vid,
        )

        assert executor.calls
        skill_input = executor.calls[0].input_payload
        assert isinstance(skill_input, StoryRefinementInput)
        vs = skill_input.selected_version_summary
        assert vs.get("title") == "指定的基础版本"


class TestBaseVersionValidation:
    """base_version_id 校验。"""

    def test_base_version_not_belong_to_story_raises(self) -> None:
        story_id = uuid4()
        other_story_id = uuid4()
        base_vid = uuid4()
        base_version = _make_version(other_story_id, id=base_vid)

        uow = FakeUoW()
        uow.user_stories.stories[story_id] = FakeUserStory(id=story_id, session_id=uuid4())
        uow.user_story_versions.versions[base_vid] = base_version

        svc = _make_service(uow)

        with pytest.raises(StoryVersionNotFoundError):
            svc.refine(
                session_id=uow.user_stories.stories[story_id].session_id,
                story_id=story_id,
                operation="rewrite",
                user_instruction="test",
                request_id=uuid4(),
                generation_intent_id=uuid4(),
                base_version_id=base_vid,
            )

    def test_base_version_not_exists_raises(self) -> None:
        story_id = uuid4()
        uow = FakeUoW()
        uow.user_stories.stories[story_id] = FakeUserStory(id=story_id, session_id=uuid4())

        svc = _make_service(uow)

        with pytest.raises(StoryVersionNotFoundError):
            svc.refine(
                session_id=uow.user_stories.stories[story_id].session_id,
                story_id=story_id,
                operation="rewrite",
                user_instruction="test",
                request_id=uuid4(),
                generation_intent_id=uuid4(),
                base_version_id=uuid4(),
            )


class TestBaseVersionFallback:
    """base_version_id 为空时回退 adopted version。"""

    def test_falls_back_to_adopted_when_base_is_none(self) -> None:
        story_id = uuid4()
        adopted_vid = uuid4()
        adopted_version = _make_version(story_id, id=adopted_vid, title="Adopted 版本")

        uow = FakeUoW()
        uow.user_stories.stories[story_id] = FakeUserStory(
            id=story_id, session_id=uuid4(), adopted_version_id=adopted_vid
        )
        uow.user_story_versions.versions[adopted_vid] = adopted_version

        executor = FakeSkillExecutor()
        svc = _make_service(uow, executor)

        svc.refine(
            session_id=uow.user_stories.stories[story_id].session_id,
            story_id=story_id,
            operation="rewrite",
            user_instruction="test",
            request_id=uuid4(),
            generation_intent_id=uuid4(),
            base_version_id=None,
        )

        assert executor.calls
        skill_input = executor.calls[0].input_payload
        vs = skill_input.selected_version_summary
        assert vs.get("title") == "Adopted 版本"


class TestNewVersionCreated:
    """refinement 成功创建不可变新版本。"""

    def test_creates_new_version_with_ai_refinement_source(self) -> None:
        story_id = uuid4()
        base_vid = uuid4()
        base_version = _make_version(story_id, id=base_vid)

        uow = FakeUoW()
        uow.user_stories.stories[story_id] = FakeUserStory(
            id=story_id, session_id=uuid4(), adopted_version_id=base_vid
        )
        uow.user_story_versions.versions[base_vid] = base_version

        svc = _make_service(uow)

        result = svc.refine(
            session_id=uow.user_stories.stories[story_id].session_id,
            story_id=story_id,
            operation="rewrite",
            user_instruction="优化",
            request_id=uuid4(),
            generation_intent_id=uuid4(),
            base_version_id=base_vid,
        )

        assert result["new_version_id"] is not None
        assert isinstance(result["new_version_id"], str)

        new_vid = UUID(str(result["new_version_id"]))
        new_version = uow.user_story_versions.get_by_id(new_vid)
        assert new_version is not None
        assert new_version.change_source == StoryChangeSource.AI_REFINEMENT
        assert new_version.title == "优化后标题"
        assert uow.committed


class TestResponseNewVersionNonNull:
    """响应 new_version_id 非空。"""

    def test_new_version_id_is_non_null_string(self) -> None:
        story_id = uuid4()
        base_vid = uuid4()
        base_version = _make_version(story_id, id=base_vid)

        uow = FakeUoW()
        uow.user_stories.stories[story_id] = FakeUserStory(
            id=story_id, session_id=uuid4(), adopted_version_id=base_vid
        )
        uow.user_story_versions.versions[base_vid] = base_version

        svc = _make_service(uow)

        result = svc.refine(
            session_id=uow.user_stories.stories[story_id].session_id,
            story_id=story_id,
            operation="rewrite",
            user_instruction="test",
            request_id=uuid4(),
            generation_intent_id=uuid4(),
            base_version_id=base_vid,
        )

        new_vid = result.get("new_version_id")
        assert new_vid is not None
        assert isinstance(new_vid, str)
        assert len(new_vid) > 0


class TestChangeSummaryReturned:
    """change_summary 正确返回。"""

    def test_change_summary_from_output(self) -> None:
        story_id = uuid4()
        base_vid = uuid4()
        base_version = _make_version(story_id, id=base_vid)

        uow = FakeUoW()
        uow.user_stories.stories[story_id] = FakeUserStory(
            id=story_id, session_id=uuid4(), adopted_version_id=base_vid
        )
        uow.user_story_versions.versions[base_vid] = base_version

        custom_summary = "调整了验收标准和风险描述"
        executor = FakeSkillExecutor(output=_make_refinement_output(change_summary=custom_summary))
        svc = _make_service(uow, executor)

        result = svc.refine(
            session_id=uow.user_stories.stories[story_id].session_id,
            story_id=story_id,
            operation="rewrite",
            user_instruction="test",
            request_id=uuid4(),
            generation_intent_id=uuid4(),
            base_version_id=base_vid,
        )

        assert result.get("change_summary") == custom_summary


class TestNoAutoAdopt:
    """refinement 不自动 Adopt。"""

    def test_does_not_auto_adopt(self) -> None:
        story_id = uuid4()
        original_adopted = uuid4()
        base_version = _make_version(story_id, id=original_adopted)

        uow = FakeUoW()
        story = FakeUserStory(id=story_id, session_id=uuid4(), adopted_version_id=original_adopted)
        uow.user_stories.stories[story_id] = story
        uow.user_story_versions.versions[original_adopted] = base_version

        svc = _make_service(uow)

        svc.refine(
            session_id=story.session_id,
            story_id=story_id,
            operation="rewrite",
            user_instruction="test",
            request_id=uuid4(),
            generation_intent_id=uuid4(),
            base_version_id=original_adopted,
        )

        assert story.adopted_version_id == original_adopted


class TestStoryStatusUnchanged:
    """refinement 不改变 Story status。"""

    def test_story_status_unchanged(self) -> None:
        story_id = uuid4()
        base_vid = uuid4()
        base_version = _make_version(story_id, id=base_vid)

        uow = FakeUoW()
        story = FakeUserStory(
            id=story_id, session_id=uuid4(), adopted_version_id=base_vid, status="draft"
        )
        uow.user_stories.stories[story_id] = story
        uow.user_story_versions.versions[base_vid] = base_version

        svc = _make_service(uow)

        svc.refine(
            session_id=story.session_id,
            story_id=story_id,
            operation="rewrite",
            user_instruction="test",
            request_id=uuid4(),
            generation_intent_id=uuid4(),
            base_version_id=base_vid,
        )

        assert story.status == "draft"


class TestStoryDiscarded:
    """Story discarded 时应抛错。"""

    def test_discarded_story_raises(self) -> None:
        story_id = uuid4()
        uow = FakeUoW()
        uow.user_stories.stories[story_id] = FakeUserStory(
            id=story_id,
            session_id=uuid4(),
            status="discarded",
            discarded_at="2026-01-01T00:00:00Z",
        )

        svc = _make_service(uow)

        with pytest.raises(StoryDiscardedError):
            svc.refine(
                session_id=uuid4(),
                story_id=story_id,
                operation="rewrite",
                user_instruction="test",
                request_id=uuid4(),
                generation_intent_id=uuid4(),
            )

    # ── compare_versions ──

    def test_compare_versions_different_title_description(self) -> None:
        story_id = uuid4()
        v1 = _make_version(
            story_id,
            version_number=1,
            title="Fake Story",
            description="测试描述",
            user_role="用户",
            goal="目标",
            business_value="价值",
        )
        v2 = _make_version(
            story_id,
            version_number=2,
            title="Fake Refined",
            description="调整后描述",
            user_role="用户",
            goal="目标",
            business_value="价值",
        )
        uow = FakeUoW()
        uow.user_stories.stories[story_id] = FakeUserStory(id=story_id, session_id=uuid4())
        uow.user_story_versions.versions[v1.id] = v1
        uow.user_story_versions.versions[v2.id] = v2
        svc = _make_service(uow)

        diffs = svc.compare_versions(story_id, 1, 2)
        assert len(diffs) >= 2

    def test_compare_versions_same_content(self) -> None:
        story_id = uuid4()
        v = _make_version(story_id, version_number=1, title="Same", description="Same")
        v2 = _make_version(story_id, version_number=2, title="Same", description="Same")
        uow = FakeUoW()
        uow.user_stories.stories[story_id] = FakeUserStory(id=story_id, session_id=uuid4())
        uow.user_story_versions.versions[v.id] = v
        uow.user_story_versions.versions[v2.id] = v2
        svc = _make_service(uow)

        diffs = svc.compare_versions(story_id, 1, 2)
        assert len(diffs) == 10

    def test_compare_versions_cross_story_blocked(self) -> None:
        story_a = uuid4()
        story_b = uuid4()
        v1 = _make_version(story_a, version_number=1, title="A")
        v2 = _make_version(story_b, version_number=1, title="B")
        uow = FakeUoW()
        uow.user_stories.stories[story_a] = FakeUserStory(id=story_a, session_id=uuid4())
        uow.user_stories.stories[story_b] = FakeUserStory(id=story_b, session_id=uuid4())
        uow.user_story_versions.versions[v1.id] = v1
        uow.user_story_versions.versions[v2.id] = v2
        svc = _make_service(uow)

        diffs = svc.compare_versions(story_a, 1, 2)
        assert diffs == []

    # ── manual_create ──

    def test_manual_create_inherits_project_id_from_session(self) -> None:
        session_id = uuid4()
        project_id = uuid4()
        uow = FakeUoW()
        uow.brainstorm_sessions._sessions[session_id] = FakeBrainstormSession(
            id=session_id, project_id=project_id
        )
        svc = _make_service(uow)

        story = svc.manual_create(
            session_id=session_id,
            title="Manual Story",
            user_role="用户",
            goal="目标",
            business_value="价值",
            acceptance_criteria=["验收标准"],
        )
        assert story.project_id == project_id
        assert story.session_id == session_id

    def test_manual_create_session_not_found(self) -> None:
        svc = _make_service()
        with pytest.raises(StoryNotFoundError):
            svc.manual_create(
                session_id=uuid4(),
                title="Test",
                user_role="用户",
                goal="目标",
                business_value="价值",
                acceptance_criteria=["AC"],
            )


# ── SkillRun persistence & idempotency tests ──


class TestSkillRunPersistence:
    """refinement 成功时创建真实 SkillRun 记录。"""

    def test_creates_skill_run_on_success(self) -> None:
        story_id = uuid4()
        base_vid = uuid4()
        base_version = _make_version(story_id, id=base_vid)

        uow = FakeUoW()
        uow.user_stories.stories[story_id] = FakeUserStory(
            id=story_id, session_id=uuid4(), adopted_version_id=base_vid
        )
        uow.user_story_versions.versions[base_vid] = base_version

        svc = _make_service(uow)

        result = svc.refine(
            session_id=uow.user_stories.stories[story_id].session_id,
            story_id=story_id,
            operation="rewrite",
            user_instruction="test",
            request_id=uuid4(),
            generation_intent_id=uuid4(),
            base_version_id=base_vid,
        )

        # skill_run_id 来自数据库
        skill_run_id_raw = result.get("skill_run_id")
        assert skill_run_id_raw is not None
        assert isinstance(skill_run_id_raw, str)

        run_id = UUID(str(skill_run_id_raw))
        run = uow.skill_runs.get_by_id(run_id)
        assert run is not None
        assert run.skill_name == "user_story_refinement"
        assert run.skill_version == "1.0.0"
        assert run.status == SkillRunStatus.SUCCEEDED

    def test_records_provider_and_model_on_success(self) -> None:
        story_id = uuid4()
        base_vid = uuid4()
        base_version = _make_version(story_id, id=base_vid)

        uow = FakeUoW()
        uow.user_stories.stories[story_id] = FakeUserStory(
            id=story_id, session_id=uuid4(), adopted_version_id=base_vid
        )
        uow.user_story_versions.versions[base_vid] = base_version

        svc = _make_service(uow)

        result = svc.refine(
            session_id=uow.user_stories.stories[story_id].session_id,
            story_id=story_id,
            operation="rewrite",
            user_instruction="test",
            request_id=uuid4(),
            generation_intent_id=uuid4(),
            base_version_id=base_vid,
        )

        run_id = UUID(str(result["skill_run_id"]))
        run = uow.skill_runs.get_by_id(run_id)
        assert run is not None
        assert run.model_provider == "fake"
        assert run.model_name == "stub"
        assert run.model_params_snapshot == {"provider": "fake", "model": "stub"}

    def test_api_skill_run_id_matches_db_record(self) -> None:
        """API skill_run_id 与数据库记录一致（非 uuid4 伪造）。"""
        story_id = uuid4()
        base_vid = uuid4()
        base_version = _make_version(story_id, id=base_vid)

        uow = FakeUoW()
        uow.user_stories.stories[story_id] = FakeUserStory(
            id=story_id, session_id=uuid4(), adopted_version_id=base_vid
        )
        uow.user_story_versions.versions[base_vid] = base_version

        svc = _make_service(uow)

        result = svc.refine(
            session_id=uow.user_stories.stories[story_id].session_id,
            story_id=story_id,
            operation="rewrite",
            user_instruction="test",
            request_id=uuid4(),
            generation_intent_id=uuid4(),
            base_version_id=base_vid,
        )

        result_run_id = UUID(str(result["skill_run_id"]))
        db_run = uow.skill_runs.get_by_id(result_run_id)
        assert db_run is not None
        # The ids should be identical
        assert db_run.id == result_run_id


class TestSkillRunFailure:
    """SkillRun 失败时记录失败状态、不创建版本。"""

    def test_failed_skill_run_records_error(self) -> None:
        story_id = uuid4()
        base_vid = uuid4()
        base_version = _make_version(story_id, id=base_vid)

        uow = FakeUoW()
        uow.user_stories.stories[story_id] = FakeUserStory(
            id=story_id, session_id=uuid4(), adopted_version_id=base_vid
        )
        uow.user_story_versions.versions[base_vid] = base_version

        executor = FakeSkillExecutor(fail=True, error_msg="deepseek timeout")
        svc = _make_service(uow, executor)

        with pytest.raises(StoryRefinementOutputInvalidError):
            svc.refine(
                session_id=uow.user_stories.stories[story_id].session_id,
                story_id=story_id,
                operation="rewrite",
                user_instruction="test",
                request_id=uuid4(),
                generation_intent_id=uuid4(),
                base_version_id=base_vid,
            )

        # SkillRun 已创建并记录失败
        assert len(uow.skill_runs.runs) == 1
        run = list(uow.skill_runs.runs.values())[0]
        assert run.status == SkillRunStatus.FAILED
        assert run.error_type == "deepseek timeout"
        # 没有创建版本
        assert len(uow.user_story_versions.versions) == 1  # only base_version

    def test_failed_refinement_leaves_no_version(self) -> None:
        story_id = uuid4()
        original_adopted = uuid4()
        base_version = _make_version(story_id, id=original_adopted)

        uow = FakeUoW()
        story = FakeUserStory(id=story_id, session_id=uuid4(), adopted_version_id=original_adopted)
        uow.user_stories.stories[story_id] = story
        uow.user_story_versions.versions[original_adopted] = base_version

        version_count_before = len(uow.user_story_versions.versions)

        executor = FakeSkillExecutor(fail=True)
        svc = _make_service(uow, executor)

        try:
            svc.refine(
                session_id=story.session_id,
                story_id=story_id,
                operation="rewrite",
                user_instruction="test",
                request_id=uuid4(),
                generation_intent_id=uuid4(),
                base_version_id=original_adopted,
            )
        except StoryRefinementOutputInvalidError:
            pass

        assert story.adopted_version_id == original_adopted
        assert len(uow.user_story_versions.versions) == version_count_before


class TestRequestIdIdempotency:
    """request_id 幂等——同 request_id + 同 payload 不重复调用、不重复创建版本。"""

    def test_same_request_id_same_payload_returns_existing(self) -> None:
        story_id = uuid4()
        base_vid = uuid4()
        base_version = _make_version(story_id, id=base_vid)
        session_id = uuid4()
        request_id = uuid4()
        intent_id = uuid4()

        uow = FakeUoW()
        uow.user_stories.stories[story_id] = FakeUserStory(
            id=story_id, session_id=session_id, adopted_version_id=base_vid
        )
        uow.user_story_versions.versions[base_vid] = base_version

        executor = FakeSkillExecutor()
        svc = _make_service(uow, executor)

        # First call
        r1 = svc.refine(
            session_id=session_id,
            story_id=story_id,
            operation="rewrite",
            user_instruction="test",
            request_id=request_id,
            generation_intent_id=intent_id,
            base_version_id=base_vid,
        )

        model_calls_after_first = len(executor.calls)
        versions_after_first = len(uow.user_story_versions.versions)

        # Second call with same request_id AND same intent_id
        r2 = svc.refine(
            session_id=session_id,
            story_id=story_id,
            operation="rewrite",
            user_instruction="test",
            request_id=request_id,
            generation_intent_id=intent_id,
            base_version_id=base_vid,
        )

        # 不重复调用模型
        assert len(executor.calls) == model_calls_after_first
        # 不重复创建版本
        assert len(uow.user_story_versions.versions) == versions_after_first
        # 返回相同 new_version_id
        assert r2["new_version_id"] == r1["new_version_id"]
        # 返回相同 skill_run_id（因为复用了 SkillRun）
        assert r2["skill_run_id"] == r1["skill_run_id"]

    def test_same_request_id_different_payload_raises_conflict(self) -> None:
        story_id = uuid4()
        base_vid = uuid4()
        base_version = _make_version(story_id, id=base_vid)
        session_id = uuid4()
        request_id = uuid4()

        uow = FakeUoW()
        uow.user_stories.stories[story_id] = FakeUserStory(
            id=story_id, session_id=session_id, adopted_version_id=base_vid
        )
        uow.user_story_versions.versions[base_vid] = base_version

        svc = _make_service(uow)

        # First call with one instruction
        svc.refine(
            session_id=session_id,
            story_id=story_id,
            operation="rewrite",
            user_instruction="first instruction",
            request_id=request_id,
            generation_intent_id=uuid4(),
            base_version_id=base_vid,
        )

        # Second call with same request_id but different instruction
        with pytest.raises(RequestIdPayloadConflictError):
            svc.refine(
                session_id=session_id,
                story_id=story_id,
                operation="rewrite",
                user_instruction="different instruction",
                request_id=request_id,
                generation_intent_id=uuid4(),
                base_version_id=base_vid,
            )

    def test_different_request_id_creates_separate_refinements(self) -> None:
        story_id = uuid4()
        base_vid = uuid4()
        base_version = _make_version(story_id, id=base_vid)
        session_id = uuid4()

        uow = FakeUoW()
        uow.user_stories.stories[story_id] = FakeUserStory(
            id=story_id, session_id=session_id, adopted_version_id=base_vid
        )
        uow.user_story_versions.versions[base_vid] = base_version

        executor = FakeSkillExecutor()
        svc = _make_service(uow, executor)

        r1 = svc.refine(
            session_id=session_id,
            story_id=story_id,
            operation="rewrite",
            user_instruction="first",
            request_id=uuid4(),
            generation_intent_id=uuid4(),
            base_version_id=base_vid,
        )

        r2 = svc.refine(
            session_id=session_id,
            story_id=story_id,
            operation="rewrite",
            user_instruction="second",
            request_id=uuid4(),
            generation_intent_id=uuid4(),
            base_version_id=base_vid,
        )

        # 两次独立调用 → 两个 SkillRun
        assert len(uow.skill_runs.runs) == 2
        # 两个新版本
        assert len(uow.user_story_versions.versions) == 3  # base + 2 new
        # skill_run_id 不同
        assert r1["skill_run_id"] != r2["skill_run_id"]


class TestFailureBoundaries:
    """失败边界——原有测试迁移至新 SkillRun 模式。"""

    def test_nonexistent_story_raises(self) -> None:
        uow = FakeUoW()
        svc = _make_service(uow)

        with pytest.raises(StoryNotFoundError):
            svc.refine(
                session_id=uuid4(),
                story_id=uuid4(),
                operation="rewrite",
                user_instruction="test",
                request_id=uuid4(),
                generation_intent_id=uuid4(),
            )

    def test_empty_instruction_allowed(self) -> None:
        story_id = uuid4()
        base_vid = uuid4()
        base_version = _make_version(story_id, id=base_vid)

        uow = FakeUoW()
        uow.user_stories.stories[story_id] = FakeUserStory(
            id=story_id, session_id=uuid4(), adopted_version_id=base_vid
        )
        uow.user_story_versions.versions[base_vid] = base_version

        svc = _make_service(uow)

        result = svc.refine(
            session_id=uow.user_stories.stories[story_id].session_id,
            story_id=story_id,
            operation="rewrite",
            user_instruction="",
            request_id=uuid4(),
            generation_intent_id=uuid4(),
            base_version_id=base_vid,
        )

        assert result["new_version_id"] is not None

    def test_output_payload_none_returns_empty(self) -> None:
        """executor 返回 output_payload=None 时 new_version_id 为空。"""
        story_id = uuid4()
        base_vid = uuid4()
        base_version = _make_version(story_id, id=base_vid)

        uow = FakeUoW()
        uow.user_stories.stories[story_id] = FakeUserStory(
            id=story_id, session_id=uuid4(), adopted_version_id=base_vid
        )
        uow.user_story_versions.versions[base_vid] = base_version

        executor = FakeSkillExecutor(
            output=StoryRefinementOutput(
                new_candidate_version=None,
                change_summary="empty",
            )
        )
        svc = _make_service(uow, executor)

        result = svc.refine(
            session_id=uow.user_stories.stories[story_id].session_id,
            story_id=story_id,
            operation="rewrite",
            user_instruction="test",
            request_id=uuid4(),
            generation_intent_id=uuid4(),
            base_version_id=base_vid,
        )

        assert result.get("new_version_id") is None
        assert result.get("refined_stories") == []
        # SkillRun exists and is SUCCEEDED
        assert len(uow.skill_runs.runs) == 1

    def test_output_not_story_refinement_output_raises(self) -> None:
        """executor 返回非 StoryRefinementOutput 类型时抛错 + SkillRun 记录失败。"""
        story_id = uuid4()
        base_vid = uuid4()
        base_version = _make_version(story_id, id=base_vid)

        uow = FakeUoW()
        uow.user_stories.stories[story_id] = FakeUserStory(
            id=story_id, session_id=uuid4(), adopted_version_id=base_vid
        )
        uow.user_story_versions.versions[base_vid] = base_version

        original_execute = FakeSkillExecutor().execute

        class _BadExecutor:
            def execute(self, request: SkillExecutionRequest) -> SkillExecutionResult:
                result = original_execute(request)
                return SkillExecutionResult(
                    skill_name=result.skill_name,
                    skill_version=result.skill_version,
                    task_id=result.task_id,
                    status=SkillRunStatus.SUCCEEDED,
                    output_payload="not a refinement output",  # type: ignore[arg-type]
                    model_provider="fake",
                    model_name="stub",
                    error=None,
                )

        svc_bad = _make_service(uow, _BadExecutor())  # type: ignore[arg-type]

        with pytest.raises(StoryRefinementOutputInvalidError):
            svc_bad.refine(
                session_id=uow.user_stories.stories[story_id].session_id,
                story_id=story_id,
                operation="rewrite",
                user_instruction="test",
                request_id=uuid4(),
                generation_intent_id=uuid4(),
                base_version_id=base_vid,
            )

        # SkillRun 记录了失败
        assert len(uow.skill_runs.runs) == 1
        run = list(uow.skill_runs.runs.values())[0]
        assert run.status == SkillRunStatus.FAILED

    def test_failed_skill_raises(self) -> None:
        story_id = uuid4()
        base_vid = uuid4()
        base_version = _make_version(story_id, id=base_vid)

        uow = FakeUoW()
        uow.user_stories.stories[story_id] = FakeUserStory(
            id=story_id, session_id=uuid4(), adopted_version_id=base_vid
        )
        uow.user_story_versions.versions[base_vid] = base_version

        executor = FakeSkillExecutor(fail=True)
        svc = _make_service(uow, executor)

        with pytest.raises(StoryRefinementOutputInvalidError):
            svc.refine(
                session_id=uow.user_stories.stories[story_id].session_id,
                story_id=story_id,
                operation="rewrite",
                user_instruction="test",
                request_id=uuid4(),
                generation_intent_id=uuid4(),
                base_version_id=base_vid,
            )
