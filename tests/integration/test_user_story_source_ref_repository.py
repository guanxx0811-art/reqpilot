"""UserStorySourceRefRepository 集成测试——真实 PostgreSQL。"""

from __future__ import annotations

from uuid import uuid4

from reqpilot.domain.brainstorm.entity import BrainstormSession, SkillRun
from reqpilot.domain.brainstorm.story_entity import (
    GenerationBatch,
    UserStory,
    UserStorySourceRef,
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
from reqpilot.infrastructure.database.repositories.user_story_source_ref_repository import (
    SqlAlchemyUserStorySourceRefRepository,
)
from reqpilot.infrastructure.database.repositories.user_story_version_repository import (
    SqlAlchemyUserStoryVersionRepository,
)


def _setup(db_session: object) -> object:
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
    usv_repo = SqlAlchemyUserStoryVersionRepository(db_session)  # type: ignore[arg-type]
    version = usv_repo.create(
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
    return version


def test_create_batch_and_list(db_session: object) -> None:
    repo = SqlAlchemyUserStorySourceRefRepository(db_session)  # type: ignore[arg-type]
    version = _setup(db_session)
    ref = UserStorySourceRef(
        story_version_id=version.id,
        field_name="title",
        source_type="user_message",
        source_id=uuid4(),
        is_inference=False,
    )
    created = repo.create_batch([ref])
    assert len(created) == 1
    assert created[0].field_name == "title"

    listed = repo.list_by_version(version.id)
    assert len(listed) == 1
    assert listed[0].source_type == "user_message"
