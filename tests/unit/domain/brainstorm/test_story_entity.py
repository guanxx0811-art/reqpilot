"""User Story domain entity 单元测试。"""

from __future__ import annotations

from uuid import uuid4

import pytest

from reqpilot.domain.brainstorm.story_entity import (
    GenerationBatch,
    UserStory,
    UserStorySourceRef,
    UserStoryVersion,
)
from reqpilot.domain.enums import (
    GenerationKind,
    StoryChangeSource,
    StoryStatus,
)


class TestGenerationBatch:
    def test_create_valid_batch(self) -> None:
        batch = GenerationBatch(
            session_id=uuid4(),
            skill_run_id=uuid4(),
            request_id=uuid4(),
            generation_intent_id=uuid4(),
            batch_number=1,
            generation_kind=GenerationKind.INITIAL,
            story_count=3,
        )
        assert batch.batch_number == 1
        assert batch.story_count == 3
        assert batch.generation_kind == GenerationKind.INITIAL

    def test_batch_number_must_be_positive(self) -> None:
        with pytest.raises(ValueError, match="batch_number"):
            GenerationBatch(
                session_id=uuid4(),
                skill_run_id=uuid4(),
                request_id=uuid4(),
                generation_intent_id=uuid4(),
                batch_number=0,
                generation_kind=GenerationKind.INITIAL,
                story_count=1,
            )

    def test_story_count_must_be_positive(self) -> None:
        with pytest.raises(ValueError, match="story_count"):
            GenerationBatch(
                session_id=uuid4(),
                skill_run_id=uuid4(),
                request_id=uuid4(),
                generation_intent_id=uuid4(),
                batch_number=1,
                generation_kind=GenerationKind.INITIAL,
                story_count=0,
            )


class TestUserStory:
    def test_create_draft_story(self) -> None:
        story = UserStory(
            session_id=uuid4(),
            origin_batch_id=uuid4(),
            story_number=1,
        )
        assert story.status == StoryStatus.DRAFT
        assert story.adopted_version_id is None
        assert story.row_version == 0

    def test_story_number_must_be_positive(self) -> None:
        with pytest.raises(ValueError, match="story_number"):
            UserStory(session_id=uuid4(), origin_batch_id=uuid4(), story_number=0)

    def test_adopt_version_sets_adopted_version_id(self) -> None:
        story = UserStory(session_id=uuid4(), origin_batch_id=uuid4(), story_number=1)
        vid = uuid4()
        story.adopt_version(vid)
        assert story.adopted_version_id == vid
        assert story.row_version == 1

    def test_confirm_requires_adopted_version(self) -> None:
        story = UserStory(session_id=uuid4(), origin_batch_id=uuid4(), story_number=1)
        with pytest.raises(ValueError, match="confirm"):
            story.confirm()

    def test_confirm_sets_status(self) -> None:
        story = UserStory(session_id=uuid4(), origin_batch_id=uuid4(), story_number=1)
        story.adopt_version(uuid4())
        story.confirm()
        assert story.status == StoryStatus.CONFIRMED

    def test_confirm_discarded_raises(self) -> None:
        story = UserStory(session_id=uuid4(), origin_batch_id=uuid4(), story_number=1)
        story.adopt_version(uuid4())
        story.discard()
        with pytest.raises(ValueError, match="废弃"):
            story.confirm()

    def test_discard_sets_discarded_at(self) -> None:
        story = UserStory(session_id=uuid4(), origin_batch_id=uuid4(), story_number=1)
        story.discard()
        assert story.discarded_at is not None

    def test_discard_already_discarded_raises(self) -> None:
        story = UserStory(session_id=uuid4(), origin_batch_id=uuid4(), story_number=1)
        story.discard()
        with pytest.raises(ValueError, match="已废弃"):
            story.discard()


class TestUserStoryVersion:
    def test_create_valid_version(self) -> None:
        version = UserStoryVersion(
            story_id=uuid4(),
            version_number=1,
            title="Test Title",
            user_role="Tester",
            goal="Test Goal",
            business_value="Test Value",
            change_source=StoryChangeSource.AI_GENERATION,
            acceptance_criteria=["AC1"],
        )
        assert version.version_number == 1
        assert version.title == "Test Title"

    def test_version_number_must_be_positive(self) -> None:
        with pytest.raises(ValueError, match="version_number"):
            UserStoryVersion(
                story_id=uuid4(),
                version_number=0,
                title="T",
                user_role="R",
                goal="G",
                business_value="V",
                change_source=StoryChangeSource.AI_GENERATION,
            )

    def test_title_cannot_be_blank(self) -> None:
        with pytest.raises(ValueError, match="title"):
            UserStoryVersion(
                story_id=uuid4(),
                version_number=1,
                title="  ",
                user_role="R",
                goal="G",
                business_value="V",
                change_source=StoryChangeSource.AI_GENERATION,
            )

    def test_acceptance_criteria_at_least_one(self) -> None:
        with pytest.raises(ValueError, match="acceptance_criteria"):
            UserStoryVersion(
                story_id=uuid4(),
                version_number=1,
                title="T",
                user_role="R",
                goal="G",
                business_value="V",
                change_source=StoryChangeSource.AI_GENERATION,
                acceptance_criteria=[],
            )

    def test_acceptance_criteria_no_empty_strings(self) -> None:
        with pytest.raises(ValueError, match="acceptance_criteria"):
            UserStoryVersion(
                story_id=uuid4(),
                version_number=1,
                title="T",
                user_role="R",
                goal="G",
                business_value="V",
                change_source=StoryChangeSource.AI_GENERATION,
                acceptance_criteria=["  "],
            )

    def test_array_fields_no_empty_strings(self) -> None:
        with pytest.raises(ValueError, match="business_rules"):
            UserStoryVersion(
                story_id=uuid4(),
                version_number=1,
                title="T",
                user_role="R",
                goal="G",
                business_value="V",
                change_source=StoryChangeSource.AI_GENERATION,
                acceptance_criteria=["OK"],
                business_rules=["  "],
            )
