"""SkillRegistry 单元测试。"""

from __future__ import annotations

import pytest

from reqpilot.ai.skills.definitions import (
    REQUIREMENT_BRAINSTORM,
    USER_STORY_GENERATION,
    USER_STORY_REFINEMENT,
    SkillDefinition,
)
from reqpilot.ai.skills.registry import SkillRegistry, create_default_registry
from reqpilot.domain.errors import SkillNotRegisteredError
from reqpilot.domain.modeling import ModelRole


class TestSkillRegistry:
    def test_register_and_get(self) -> None:
        registry = SkillRegistry()
        registry.register(REQUIREMENT_BRAINSTORM)
        skill = registry.get("requirement_brainstorm")
        assert skill.name == "requirement_brainstorm"
        assert skill.version == "1.0.0"

    def test_get_unregistered_raises(self) -> None:
        registry = SkillRegistry()
        with pytest.raises(SkillNotRegisteredError, match="unknown_skill"):
            registry.get("unknown_skill")

    def test_duplicate_register_overwrites(self) -> None:
        registry = SkillRegistry()
        registry.register(REQUIREMENT_BRAINSTORM)
        new_def = SkillDefinition(
            name="requirement_brainstorm",
            version="2.0.0",
            description="updated",
            model_role=ModelRole.STANDARD,
            input_schema=REQUIREMENT_BRAINSTORM.input_schema,
            output_schema=REQUIREMENT_BRAINSTORM.output_schema,
            timeout_seconds=120,
        )
        registry.register(new_def)
        skill = registry.get("requirement_brainstorm")
        assert skill.version == "2.0.0"

    def test_list_all(self) -> None:
        registry = create_default_registry()
        skills = registry.list_all()
        assert len(skills) == 3
        names = {s.name for s in skills}
        assert names == {
            "requirement_brainstorm",
            "user_story_generation",
            "user_story_refinement",
        }


class TestDefaultRegistry:
    def test_creates_with_three_skills(self) -> None:
        registry = create_default_registry()
        assert len(registry.list_all()) == 3

    def test_default_skills_individually_accessible(self) -> None:
        registry = create_default_registry()
        assert registry.get("requirement_brainstorm").timeout_seconds == 60
        assert registry.get("user_story_generation").timeout_seconds == 90
        assert registry.get("user_story_refinement").timeout_seconds == 90
