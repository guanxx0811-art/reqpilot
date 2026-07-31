"""Skill 注册定义——三个 AI 需求助手 Skill 的元数据。"""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import BaseModel

from reqpilot.ai.skills.brainstorm_schemas import (
    RequirementBrainstormInput,
    RequirementBrainstormOutput,
)
from reqpilot.ai.skills.story_generation_schemas import (
    StoryGenerationInput,
    StoryGenerationOutput,
)
from reqpilot.ai.skills.story_refinement_schemas import (
    StoryRefinementInput,
    StoryRefinementOutput,
)
from reqpilot.domain.modeling import ModelRole

# ── SkillDefinition ──


@dataclass(frozen=True, slots=True)
class SkillDefinition:
    """Skill 的注册定义——名称、版本、输入输出类型、能力元数据。"""

    name: str
    version: str
    description: str
    model_role: ModelRole
    input_schema: type[BaseModel]
    output_schema: type[BaseModel]
    timeout_seconds: int


# ── 三个 Skill 实例 ──

REQUIREMENT_BRAINSTORM = SkillDefinition(
    name="requirement_brainstorm",
    version="1.0.0",
    description="头脑风暴对话——每轮用户输入必经",
    model_role=ModelRole.STANDARD,
    input_schema=RequirementBrainstormInput,
    output_schema=RequirementBrainstormOutput,
    timeout_seconds=60,
)

USER_STORY_GENERATION = SkillDefinition(
    name="user_story_generation",
    version="1.0.0",
    description="用户故事生成——从结构化结论生成 User Story 批次",
    model_role=ModelRole.STANDARD,
    input_schema=StoryGenerationInput,
    output_schema=StoryGenerationOutput,
    timeout_seconds=90,
)

USER_STORY_REFINEMENT = SkillDefinition(
    name="user_story_refinement",
    version="1.0.0",
    description="用户故事调整——拆分、合并、补充、改写选定 Story",
    model_role=ModelRole.STANDARD,
    input_schema=StoryRefinementInput,
    output_schema=StoryRefinementOutput,
    timeout_seconds=90,
)
