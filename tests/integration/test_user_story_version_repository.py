"""UserStoryVersionRepository 集成测试——真实 PostgreSQL。"""

from __future__ import annotations

from uuid import uuid4

from reqpilot.domain.brainstorm.entity import BrainstormSession, SkillRun
from reqpilot.domain.brainstorm.story_entity import (
    GenerationBatch,
    UserStory,
    UserStoryVersion,
)
from reqpilot.domain.enums import GenerationKind, StoryChangeSource
from reqpilot.infrastructure.database.repositories.brainstorm_session_repository import (
    SqlAlchemyBrainstormSessionRepository,
)
from reqpilot.infrastructure.database.repositories.generation_batch_repository import (
    SqlAlchemyGenerationBatchRepository,
)
from reqpilot.infrastructure.database.repositories.skill_run_repository import (
    SqlAlchemySkillRunRepository,
)
from reqpilot.infrastructure.database.repositories.user_story_repository import (
    SqlAlchemyUserStoryRepository,
)
from reqpilot.infrastructure.database.repositories.user_story_version_repository import (
    SqlAlchemyUserStoryVersionRepository,
)


def _setup(db_session: object) -> tuple:
    s_repo = SqlAlchemyBrainstormSessionRepository(db_session)  # type: ignore[arg-type]
    bs = s_repo.create(BrainstormSession(title="test"))
    sr_repo = SqlAlchemySkillRunRepository(db_session)  # type: ignore[arg-type]
    sr = sr_repo.create(
        SkillRun(
            session_id=bs.id,
            skill_name="test",
            skill_version="1.0.0",
            prompt_version="1.0.0",
            request_id=uuid4(),
            generation_intent_id=uuid4(),
        )
    )
    gb_repo = SqlAlchemyGenerationBatchRepository(db_session)  # type: ignore[arg-type]
    gb = gb_repo.create(
        GenerationBatch(
            session_id=bs.id,
            skill_run_id=sr.id,
            request_id=uuid4(),
            generation_intent_id=uuid4(),
            batch_number=1,
            generation_kind=GenerationKind.INITIAL,
            story_count=1,
        )
    )
    us_repo = SqlAlchemyUserStoryRepository(db_session)  # type: ignore[arg-type]
    story = us_repo.create(
        UserStory(session_id=bs.id, origin_batch_id=gb.id, story_number=1)
    )
    return bs, story


def test_create_version(db_session: object) -> None:
    repo = SqlAlchemyUserStoryVersionRepository(db_session)  # type: ignore[arg-type]
    _, story = _setup(db_session)
    version = UserStoryVersion(
        story_id=story.id,
        version_number=1,
        title="Test",
        user_role="User",
        goal="Goal",
        business_value="Value",
        change_source=StoryChangeSource.AI_GENERATION,
        acceptance_criteria=["AC1"],
    )
    created = repo.create(version)
    assert created.version_number == 1
    assert created.change_source == StoryChangeSource.AI_GENERATION


def test_list_by_story(db_session: object) -> None:
    repo = SqlAlchemyUserStoryVersionRepository(db_session)  # type: ignore[arg-type]
    _, story = _setup(db_session)
    repo.create(
        UserStoryVersion(
            story_id=story.id,
            version_number=1,
            title="V1",
            user_role="U",
            goal="G",
            business_value="V",
            change_source=StoryChangeSource.AI_GENERATION,
            acceptance_criteria=["OK"],
        )
    )
    repo.create(
        UserStoryVersion(
            story_id=story.id,
            version_number=2,
            title="V2",
            user_role="U",
            goal="G",
            business_value="V",
            change_source=StoryChangeSource.USER_EDIT,
            acceptance_criteria=["OK"],
        )
    )
    results = repo.list_by_story(story.id)
    assert len(results) == 2
    assert results[0].version_number == 2  # DESC


def test_get_version_for_story(db_session: object) -> None:
    repo = SqlAlchemyUserStoryVersionRepository(db_session)  # type: ignore[arg-type]
    _, story = _setup(db_session)
    v = repo.create(
        UserStoryVersion(
            story_id=story.id,
            version_number=1,
            title="T",
            user_role="U",
            goal="G",
            business_value="V",
            change_source=StoryChangeSource.AI_GENERATION,
            acceptance_criteria=["OK"],
        )
    )
    found = repo.get_version_for_story(story.id, v.id)
    assert found is not None
    assert found.id == v.id
    # wrong story
    other_story = _setup(db_session)[1]
    assert repo.get_version_for_story(other_story.id, v.id) is None


def test_get_next_version_number(db_session: object) -> None:
    repo = SqlAlchemyUserStoryVersionRepository(db_session)  # type: ignore[arg-type]
    _, story = _setup(db_session)
    assert repo.get_next_version_number(story.id) == 1
    repo.create(
        UserStoryVersion(
            story_id=story.id,
            version_number=1,
            title="T",
            user_role="U",
            goal="G",
            business_value="V",
            change_source=StoryChangeSource.AI_GENERATION,
            acceptance_criteria=["OK"],
        )
    )
    assert repo.get_next_version_number(story.id) == 2
