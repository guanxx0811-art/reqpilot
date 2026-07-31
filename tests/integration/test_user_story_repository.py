"""UserStoryRepository 集成测试——真实 PostgreSQL。"""

from __future__ import annotations

from uuid import uuid4

import pytest

from reqpilot.domain.brainstorm.entity import BrainstormSession, SkillRun
from reqpilot.domain.brainstorm.story_entity import (
    GenerationBatch,
    UserStory,
    UserStoryVersion,
)
from reqpilot.domain.enums import GenerationKind, StoryChangeSource
from reqpilot.domain.errors import StoryVersionRowConflictError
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
    return bs, gb


def test_create_story(db_session: object) -> None:
    repo = SqlAlchemyUserStoryRepository(db_session)  # type: ignore[arg-type]
    bs, gb = _setup(db_session)
    story = UserStory(session_id=bs.id, origin_batch_id=gb.id, story_number=1)
    created = repo.create(story)
    assert created.id == story.id
    assert created.adopted_version_id is None
    assert created.row_version == 0


def test_list_by_session_excludes_discarded(db_session: object) -> None:
    repo = SqlAlchemyUserStoryRepository(db_session)  # type: ignore[arg-type]
    bs, gb = _setup(db_session)
    s1 = repo.create(UserStory(session_id=bs.id, origin_batch_id=gb.id, story_number=1))
    s2 = repo.create(UserStory(session_id=bs.id, origin_batch_id=gb.id, story_number=2))
    s2.discard()
    repo.update(s2)
    result = repo.list_by_session(bs.id)
    assert len(result) == 1


def test_update_with_expected_row_version(db_session: object) -> None:
    repo = SqlAlchemyUserStoryRepository(db_session)  # type: ignore[arg-type]
    bs, gb = _setup(db_session)
    story = repo.create(UserStory(session_id=bs.id, origin_batch_id=gb.id, story_number=1))

    # Create a version first so adopted_version_id FK is satisfied
    v_repo = SqlAlchemyUserStoryVersionRepository(db_session)  # type: ignore[arg-type]
    version = v_repo.create(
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

    story.adopt_version(version.id)
    updated = repo.update(story, expected_row_version=0)
    assert updated.row_version == 1
    assert updated.adopted_version_id == version.id


def test_update_row_version_mismatch(db_session: object) -> None:
    repo = SqlAlchemyUserStoryRepository(db_session)  # type: ignore[arg-type]
    bs, gb = _setup(db_session)
    story = repo.create(UserStory(session_id=bs.id, origin_batch_id=gb.id, story_number=1))
    with pytest.raises(StoryVersionRowConflictError):
        repo.update(story, expected_row_version=99)


# Note: update_project_id bulk-updates project_id for NULL-project_id stories
# in a session.  Full integration test requires a project to exist (FK constraint).
# This is exercised in StoryLifecycleService.bind_project integration tests (Task 5).
