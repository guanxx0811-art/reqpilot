"""user_story_refinement Skill 正式输入输出 Schema。"""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class StoryRefinementInput(BaseModel):
    """user_story_refinement Skill 正式输入 Schema。"""

    model_config = ConfigDict(extra="forbid")

    session_id: UUID
    session_mode: str
    project_id: UUID | None = None

    # 'rewrite' | 'supplement' | 'change_role' | 'improve_ac' | 'split' | 'merge' | 'adjust'
    operation: str

    selected_story_id: UUID
    selected_version_summary: dict[str, object] = Field(default_factory=dict)

    related_story_summaries: list[dict[str, object]] = Field(default_factory=list)

    user_instruction: str = ""
    current_conclusions: list[dict[str, object]] = Field(default_factory=list)

    skill_version: str
    prompt_version: str
    generation_intent_id: UUID


class RefinementResult(BaseModel):
    """Refinement 输出——修改单条 Story 的结果。"""

    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1)
    user_role: str = Field(min_length=1)
    goal: str = Field(min_length=1)
    business_value: str = Field(min_length=1)
    description: str = ""
    acceptance_criteria: list[str] = Field(default_factory=list, min_length=1)
    business_rules: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    priority: str | None = None
    change_summary: str = ""
    source_refs: list[dict[str, object]] = Field(default_factory=list)


class StoryRefinementOutput(BaseModel):
    """user_story_refinement Skill 正式输出 Schema。"""

    model_config = ConfigDict(extra="forbid")

    new_candidate_version: RefinementResult | None = None
    new_candidate_stories: list[RefinementResult] = Field(default_factory=list)

    change_summary: str = ""
    assumptions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    model_provider: str | None = None
    model_name: str | None = None
