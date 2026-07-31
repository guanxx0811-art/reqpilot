"""Skill 注册定义——三个 AI 需求助手 Skill 的元数据骨架。

10B1-A 仅使用最小 input/output envelope。
后续批次扩展真实 Prompt 和完整输入输出 Schema。
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from reqpilot.domain.modeling import ModelRole


# ── 最小 input/output envelope（仅 10B1-A fake/stub 使用） ──


class _BrainstormInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_message: str = Field(min_length=1)


class _BrainstormOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reply: str
    task_id: UUID


class _StoryGenerationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_message: str = Field(min_length=1)


class _StoryGenerationOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reply: str
    task_id: UUID


class _StoryRefinementInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_message: str = Field(min_length=1)


class _StoryRefinementOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reply: str
    task_id: UUID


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
    input_schema=_BrainstormInput,
    output_schema=_BrainstormOutput,
    timeout_seconds=60,
)

USER_STORY_GENERATION = SkillDefinition(
    name="user_story_generation",
    version="1.0.0",
    description="用户故事生成——从结构化结论生成 User Story 批次",
    model_role=ModelRole.STANDARD,
    input_schema=_StoryGenerationInput,
    output_schema=_StoryGenerationOutput,
    timeout_seconds=90,
)

USER_STORY_REFINEMENT = SkillDefinition(
    name="user_story_refinement",
    version="1.0.0",
    description="用户故事调整——拆分、合并、补充、改写选定 Story",
    model_role=ModelRole.STANDARD,
    input_schema=_StoryRefinementInput,
    output_schema=_StoryRefinementOutput,
    timeout_seconds=90,
)
