"""User Story 导出文档模型——与文件格式无关的只读 Export Document。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(slots=True)
class UserStoryExportSourceRef:
    """字段级来源引用——用于导出展示。"""

    field_name: str
    source_type: str
    display_label: str
    locator: str | None
    is_inference: bool
    unavailable: bool

    @property
    def source_type_display(self) -> str:
        _MAP = {
            "user_message": "用户消息",
            "project_document": "项目文档",
            "requirement_version": "正式需求版本",
            "ai_inference": "AI 推断",
        }
        return _MAP.get(self.source_type, self.source_type)

    @property
    def field_name_display(self) -> str:
        _MAP = {
            "title": "标题",
            "user_role": "用户角色",
            "goal": "用户目标",
            "business_value": "业务价值",
            "description": "描述",
            "acceptance_criteria": "验收标准",
            "business_rules": "业务规则",
            "assumptions": "假设",
            "dependencies": "依赖",
            "risks": "风险",
        }
        return _MAP.get(self.field_name, self.field_name)


@dataclass(slots=True)
class UserStoryExportItem:
    """单条 User Story 的导出数据——来自 adopted version。"""

    story_id: UUID
    story_number: int
    story_status: str  # 'draft' | 'confirmed'
    version_id: UUID
    version_number: int
    title: str
    user_role: str
    goal: str
    business_value: str
    description: str
    acceptance_criteria: list[str]
    business_rules: list[str]
    assumptions: list[str]
    dependencies: list[str]
    risks: list[str]
    priority: str | None
    contains_assumptions: bool
    source_refs: list[UserStoryExportSourceRef]

    @property
    def status_display(self) -> str:
        return "已确认" if self.story_status == "confirmed" else "草稿"

    @property
    def user_story_label(self) -> str:
        return f"US-{self.story_number:03d}"

    @property
    def standard_form(self) -> str:
        return f"As a {self.user_role}\nI want {self.goal}\nSo that {self.business_value}"


@dataclass(slots=True)
class UserStoryExportDocument:
    """User Story 导出文档——一次导出的完整数据。"""

    export_title: str
    session_id: UUID
    session_title: str
    session_mode: str  # 'exploratory' | 'project_bound'
    project_id: UUID | None
    project_name: str | None
    generated_at: datetime
    export_scope: str  # 'selected' | 'all_adopted'
    story_count: int
    stories: list[UserStoryExportItem]

    @property
    def session_display(self) -> str:
        if self.session_mode == "exploratory":
            return f"临时探索 — {self.session_title}"
        return self.session_title

    @property
    def project_display(self) -> str:
        if self.project_name:
            return self.project_name
        if self.session_mode == "exploratory":
            return "（临时会话，未绑定项目）"
        return "（未命名项目）"
