"""Skill Registry——按名称查找 SkillDefinition。"""

from __future__ import annotations

from collections.abc import Sequence

from reqpilot.ai.skills.definitions import (
    REQUIREMENT_BRAINSTORM,
    USER_STORY_GENERATION,
    USER_STORY_REFINEMENT,
    SkillDefinition,
)
from reqpilot.domain.errors import SkillNotRegisteredError


class SkillRegistry:
    """Skill 注册中心——按名称查找 SkillDefinition。"""

    def __init__(self) -> None:
        self._skills: dict[str, SkillDefinition] = {}

    def register(self, skill: SkillDefinition) -> None:
        """注册一个 Skill（后注册覆盖先注册）。"""
        self._skills[skill.name] = skill

    def get(self, name: str) -> SkillDefinition:
        """按名称获取 SkillDefinition，未注册时抛 SkillNotRegisteredError。"""
        if name not in self._skills:
            raise SkillNotRegisteredError(f"Skill '{name}' 未注册")
        return self._skills[name]

    def list_all(self) -> Sequence[SkillDefinition]:
        """列出全部已注册 Skill。"""
        return list(self._skills.values())


def create_default_registry() -> SkillRegistry:
    """创建默认注册中心，包含三个 10B1-A Skill。"""
    registry = SkillRegistry()
    registry.register(REQUIREMENT_BRAINSTORM)
    registry.register(USER_STORY_GENERATION)
    registry.register(USER_STORY_REFINEMENT)
    return registry
