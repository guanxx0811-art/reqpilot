"""user_story_generation Skill 正式输入输出 Schema。"""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

# ── 输入 ──


class StoryGenerationConclusionRef(BaseModel):
    """单个结论引用——Skill 输入中使用的精简版。"""

    model_config = ConfigDict(extra="forbid")
    item_id: UUID
    category: str
    content: str
    status: str  # 'confirmed' | 'ai_suggested' | 'needs_clarification'


class StoryGenerationInput(BaseModel):
    """user_story_generation Skill 正式输入 Schema。"""

    model_config = ConfigDict(extra="forbid")

    session_id: UUID
    session_mode: str  # 'exploratory' | 'project_bound'
    project_id: UUID | None = None

    generation_kind: str  # 'initial' | 'regenerate_all' | 'regenerate_selected'

    current_conclusions: list[StoryGenerationConclusionRef] = Field(default_factory=list)
    confirmed_conclusions: list[StoryGenerationConclusionRef] = Field(default_factory=list)
    unresolved_items: list[StoryGenerationConclusionRef] = Field(default_factory=list)

    assumptions: list[str] = Field(default_factory=list)
    user_acknowledgment: bool = False

    # selected regeneration
    selected_story_ids: list[UUID] = Field(default_factory=list)
    current_story_summaries: list[dict[str, object]] = Field(default_factory=list)

    skill_version: str
    prompt_version: str
    generation_intent_id: UUID


# ── 输出 ──


class StoryCandidate(BaseModel):
    """单条候选 Story——AI 生成输出。"""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=500)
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

    source_refs: list[dict[str, object]] = Field(default_factory=list)

    target_story_id: UUID | None = None
    split_rationale: str | None = None


class StoryGenerationOutput(BaseModel):
    """user_story_generation Skill 正式输出 Schema。"""

    model_config = ConfigDict(extra="forbid")

    batch_summary: str = ""
    stories: list[StoryCandidate] = Field(min_length=1)
    split_rationale: str | None = None
    assumptions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    model_provider: str | None = None
    model_name: str | None = None
