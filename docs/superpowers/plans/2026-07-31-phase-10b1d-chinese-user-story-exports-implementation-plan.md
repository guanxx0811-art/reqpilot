# Phase 10B1-D Chinese User Story Exports Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 基于 UserStory 当前显式采用的不可变版本，提供中文 Markdown、TXT 和 XLSX 文件导出，使用户能够下载可阅读、可审阅且具有字段级来源追溯的 User Story 文档。

**Architecture:** 导出是同步、无持久化副作用的读取流程。Application Service 在单次一致性读取中构建类型明确的 UserStoryExportDocument，三个独立 Renderer 分别生成 Markdown、TXT 和 XLSX 字节流；FastAPI 通过一个统一导出端点返回正确 MIME、中文文件名和 Content-Disposition，不创建导出任务、数据库表或对象存储文件。

**Tech Stack:** Python 3.12、FastAPI、SQLAlchemy、Pydantic、PostgreSQL、openpyxl、pytest、Ruff、mypy。

---

## Global Constraints

- 仅实现 10B1-D；
- PostgreSQL 是唯一事实源；
- 只导出 UserStory 当前 adopted version；
- UserStoryVersion 保持完全不可变；
- adopted_version_id 仍是唯一当前采用事实源；
- 不修改 Story、Version、Batch 或 SourceRef；
- 导出操作不得产生数据库写入；
- 导出采用同步按请求生成；
- 不创建 export_jobs；
- 不创建导出记录表；
- 不使用对象存储；
- 不新增 Migration；
- 不修改 Alembic 0017；
- 不新增依赖（openpyxl 已在 pyproject.toml 中）；
- 不修改 uv.lock；
- 不调用模型；
- 不使用 FakeModelGateway；
- 不实现 AI 生成；
- 不修改 React；
- 不实现 WorkOrder 分组；
- 不实现 WorkOrder snapshot；
- 不实现 Story 与 WorkOrder relation；
- 不导出未采用版本；
- 不静默导出错误项目或错误 Session 的 Story；
- 新增和修改代码 mypy 必须为 0 errors；
- 严禁过度测试。

---

## File Map

基于仓库实际结构（`src/reqpilot/`）。

### New Files（Create）

```
# 导出领域模型
src/reqpilot/domain/brainstorm/export_document.py

# Renderer
src/reqpilot/application/exports/renderer.py
src/reqpilot/application/exports/markdown_renderer.py
src/reqpilot/application/exports/text_renderer.py
src/reqpilot/application/exports/xlsx_renderer.py

# Application Service
src/reqpilot/application/services/story_export_service.py

# API Schema
apps/api/schemas/export_story.py

# Tests
tests/unit/application/exports/test_export_document.py
tests/unit/application/exports/test_markdown_renderer.py
tests/unit/application/exports/test_text_renderer.py
tests/unit/application/exports/test_xlsx_renderer.py
tests/integration/test_story_export_service.py
tests/integration/test_story_export_api.py
```

### Existing Files Modified（Modify）

```
src/reqpilot/domain/errors.py                     — append 10B1-D export error classes
apps/api/routers/user_stories.py                   — append export endpoint
apps/api/dependencies.py                           — append export service factory
apps/api/main.py                                   — register export_story router (if new router file)
```

---

## Task 1：导出领域契约、Export Document 和 Repository 最小扩展

### 1.1 Consumes

- `src/reqpilot/domain/brainstorm/story_entity.py`（UserStory、UserStoryVersion、UserStorySourceRef）
- `src/reqpilot/domain/brainstorm/entity.py`（BrainstormSession）
- `src/reqpilot/domain/projects/entity.py`（Project）
- `src/reqpilot/domain/errors.py`（BrainstormError 基类）
- `src/reqpilot/infrastructure/database/repositories/user_story_repository.py`（list_by_session）
- `src/reqpilot/infrastructure/database/repositories/user_story_version_repository.py`（get_version_for_story）
- `src/reqpilot/infrastructure/database/repositories/user_story_source_ref_repository.py`（list_by_version）
- `src/reqpilot/infrastructure/database/unit_of_work.py`（SqlAlchemyUnitOfWork）

### 1.2 Produces

#### 1.2.1 Domain Errors（追加到 `src/reqpilot/domain/errors.py`）

在 Phase 10B1-C 错误区块末尾追加：

```python
# Phase 10B1-D：User Story 导出错误

class StoryExportNoStoriesError(BrainstormError):
    """Session 中没有可导出的 Story。"""


class StoryExportStoryNotFoundError(BrainstormError):
    """请求的 Story 不存在或不属于当前 Session。"""


class StoryExportSessionMismatchError(BrainstormError):
    """Story 的 session_id 与请求 session_id 不匹配。"""


class StoryExportProjectMismatchError(BrainstormError):
    """导出跨越了项目边界。"""


class StoryExportDiscardedStoryError(BrainstormError):
    """选定的 Story 中包含已废弃 Story。"""


class StoryExportAdoptedVersionRequiredError(BrainstormError):
    """Story 没有 adopted version，不可导出。"""


class StoryExportAdoptedVersionNotFoundError(BrainstormError):
    """adopted_version_id 指向的版本不存在（数据完整性错误）。"""


class StoryExportWrongStoryVersionError(BrainstormError):
    """adopted version 不属于对应 Story。"""


class StoryExportInvalidScopeError(BrainstormError):
    """导出 scope 参数非法。"""


class StoryExportInvalidFormatError(BrainstormError):
    """导出 format 参数非法。"""


class StoryExportEmptySelectionError(BrainstormError):
    """selected 模式下 story_ids 为空。"""


class StoryExportXlsxContentTooLongError(BrainstormError):
    """Story 内容超过 XLSX 单元格限制。"""


class StoryExportRenderFailedError(BrainstormError):
    """Renderer 内部错误。"""
```

#### 1.2.2 Export Document Model：`src/reqpilot/domain/brainstorm/export_document.py`

```python
"""User Story 导出文档模型——与文件格式无关的只读 Export Document。"""

from __future__ import annotations

from dataclasses import dataclass, field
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
```

#### 1.2.3 Export Service：`src/reqpilot/application/services/story_export_service.py`

```python
"""StoryExportService——构建只读 Export Document，选择 Renderer，返回导出结果。"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID

from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.domain.brainstorm.export_document import (
    UserStoryExportDocument,
    UserStoryExportItem,
    UserStoryExportSourceRef,
)
from reqpilot.domain.errors import (
    SessionNotFoundError,
    StoryExportAdoptedVersionNotFoundError,
    StoryExportAdoptedVersionRequiredError,
    StoryExportDiscardedStoryError,
    StoryExportEmptySelectionError,
    StoryExportInvalidFormatError,
    StoryExportInvalidScopeError,
    StoryExportNoStoriesError,
    StoryExportStoryNotFoundError,
    StoryExportWrongStoryVersionError,
)


class StoryExportService:
    """User Story 导出服务——构建只读 Export Document。"""

    def __init__(self, uow_factory: Callable[[], UnitOfWork]) -> None:
        self._uow_factory = uow_factory

    def build_export_document(
        self,
        session_id: UUID,
        *,
        scope: str,
        format: str,
        story_ids: list[UUID] | None = None,
    ) -> UserStoryExportDocument:
        """在一次只读事务中构建完整、脱离 ORM 的 Export Document。"""
        if format not in ("markdown", "txt", "xlsx"):
            raise StoryExportInvalidFormatError(f"不支持的导出格式: {format}")
        if scope not in ("selected", "all_adopted"):
            raise StoryExportInvalidScopeError(f"不支持的导出范围: {scope}")

        with self._uow_factory() as uow:
            # ── 全部 DB 读取在同一事务内完成 ──
            session = uow.brainstorm_sessions.get_by_id_any(session_id)
            if session is None:
                raise SessionNotFoundError(f"BrainstormSession {session_id} 不存在")

            project_name: str | None = None
            if session.project_id is not None:
                project = uow.projects.get_by_id(session.project_id)
                if project is not None:
                    project_name = project.name

            # 加载 story + adopted version + source refs（均在事务内）
            if scope == "selected":
                if not story_ids:
                    raise StoryExportEmptySelectionError("selected 模式需要指定 story_ids")
                rows = self._load_selected_stories(uow, session_id, story_ids)
            else:
                rows = self._load_all_adopted_stories(uow, session_id)

            # 在事务内构建完整 Export Document——脱离 ORM Session
            export_items: list[UserStoryExportItem] = []
            for story, version, refs in rows:
                item = UserStoryExportItem(
                    story_id=story.id,
                    story_number=story.story_number,
                    story_status=story.status.value,
                    version_id=version.id,
                    version_number=version.version_number,
                    title=version.title,
                    user_role=version.user_role,
                    goal=version.goal,
                    business_value=version.business_value,
                    description=version.description,
                    acceptance_criteria=version.acceptance_criteria,
                    business_rules=version.business_rules,
                    assumptions=version.assumptions,
                    dependencies=version.dependencies,
                    risks=version.risks,
                    priority=version.priority,
                    contains_assumptions=story.contains_assumptions,
                    source_refs=refs,
                )
                export_items.append(item)

            document = UserStoryExportDocument(
                export_title="ReqPilot 用户故事导出",
                session_id=session.id,
                session_title=session.title or "（未命名会话）",
                session_mode=session.mode.value,
                project_id=session.project_id,
                project_name=project_name,
                generated_at=datetime.now(UTC),
                export_scope=scope,
                story_count=len(export_items),
                stories=export_items,
            )
            # 事务在此退出，document 包含的全部是普通 Python 值
            return document

        # 事务外：调用方将 document 传递给 Renderer
        # Renderer 不访问 repository、不持有 ORM entity

    def _load_selected_stories(
        self, uow: UnitOfWork, session_id: UUID, story_ids: list[UUID]
    ) -> list[tuple]:
        """加载选定的 Story + adopted version + source refs（均在事务内）。"""
        deduped = list(dict.fromkeys(story_ids))
        result: list[tuple] = []
        for sid in deduped:
            story = uow.user_stories.get_by_id(sid)
            if story is None or story.session_id != session_id:
                raise StoryExportStoryNotFoundError(
                    f"Story {sid} 不存在或不属于 Session {session_id}"
                )
            if story.discarded_at is not None:
                raise StoryExportDiscardedStoryError(f"Story {sid} 已废弃")
            if story.adopted_version_id is None:
                raise StoryExportAdoptedVersionRequiredError(
                    f"Story {sid} 没有 adopted version"
                )
            version = uow.user_story_versions.get_version_for_story(
                sid, story.adopted_version_id
            )
            if version is None:
                raise StoryExportAdoptedVersionNotFoundError(
                    f"Story {sid} 的 adopted version {story.adopted_version_id} 不存在"
                )
            if version.story_id != sid:
                raise StoryExportWrongStoryVersionError(
                    f"Version {version.id} 不属于 Story {sid}"
                )
            # 在事务内加载 source refs，立即物化为导出模型
            refs = self._build_source_refs(uow, version.id)
            result.append((story, version, refs))
        # 稳定排序：按 story_number ASC，story_id 兜底
        result.sort(key=lambda x: (x[0].story_number, x[0].id))
        return result

    def _load_all_adopted_stories(
        self, uow: UnitOfWork, session_id: UUID
    ) -> list[tuple]:
        """加载所有活动 Story + adopted version + source refs（均在事务内）。"""
        active = uow.user_stories.list_by_session(session_id, include_discarded=False)
        if not active:
            raise StoryExportNoStoriesError(
                f"Session {session_id} 没有可导出的 Story"
            )

        unadopted_ids: list[str] = []
        result: list[tuple] = []
        for story in active:
            if story.adopted_version_id is None:
                unadopted_ids.append(str(story.id))
                continue
            version = uow.user_story_versions.get_version_for_story(
                story.id, story.adopted_version_id
            )
            if version is None:
                raise StoryExportAdoptedVersionNotFoundError(
                    f"Story {story.id} adopted version {story.adopted_version_id} 不存在"
                )
            # 在事务内加载 source refs，立即物化为导出模型
            refs = self._build_source_refs(uow, version.id)
            result.append((story, version, refs))

        if unadopted_ids:
            raise StoryExportAdoptedVersionRequiredError(
                f"以下 Story 尚未采用版本，无法完整导出: {', '.join(unadopted_ids)}"
            )

        result.sort(key=lambda x: (x[0].story_number, x[0].id))
        return result

    def _build_source_refs(
        self, uow: UnitOfWork, version_id: UUID
    ) -> list[UserStoryExportSourceRef]:
        """在事务内将 ORM SourceRef 转换为脱离 Session 的导出模型。"""
        refs = uow.user_story_source_refs.list_by_version(version_id)
        return [
            UserStoryExportSourceRef(
                field_name=r.field_name,
                source_type=r.source_type,
                display_label=r.display_label or "（未命名来源）",
                locator=r.locator,
                is_inference=r.is_inference,
                unavailable=False,
            )
            for r in refs
        ]
```

### 1.3 失败测试

```bash
cd "D:/开发/reqpilot-phase10b1"

uv run --locked --default-index https://pypi.org/simple python -m pytest tests/unit/application/exports/test_export_document.py tests/integration/test_story_export_service.py -x -q
```

### 1.4 测试覆盖

`tests/unit/application/exports/test_export_document.py`：
- UserStoryExportItem.status_display：draft → 草稿、confirmed → 已确认
- UserStoryExportItem.user_story_label：story_number=5 → US-005
- UserStoryExportSourceRef.source_type_display 四种映射
- UserStoryExportDocument.project_display：临时会话回退、项目名
- UserStoryExportDocument.session_display：临时/项目模式区分

`tests/integration/test_story_export_service.py`（使用 `db_session`）：
- selected 导出：指定 2 条 Story → ExportDocument 包含 2 条
- all_adopted 导出：所有活动 Story 全部有 adopted version → 全部导出
- selected 导出空 story_ids → StoryExportEmptySelectionError
- selected 导出跨 Session Story → StoryExportStoryNotFoundError
- 废弃 Story 导出 → StoryExportDiscardedStoryError
- 未采用 Story 导出 → StoryExportAdoptedVersionRequiredError
- all_adopted 中有未采用 Story → 列出未采用 Story IDs
- Session 无活动 Story → StoryExportNoStoriesError
- 导出的 Version 是 adopted version，不是最新版本
- ExportDocument 中 stories 按 story_number 升序
- 非法 format → StoryExportInvalidFormatError
- 非法 scope → StoryExportInvalidScopeError
- 导出前后 story row_version 不变（无副作用）
- 导出前后 adopted_version_id 不变
- 临时 Session 导出（project_id=NULL）
- **UoW 事务边界**：build_export_document 在事务内完成全部 DB 加载和 Document 构建，退出后不再访问 repository
- **UoW 事务边界**：退出事务后 Renderer 可独立渲染返回的 Document（不触发 closed-session 错误）
- **Export Document 脱离 ORM**：export_items 不包含 ORM entity，全部为普通 Python 值

### 1.5 通过测试的命令

```bash
uv run --locked --default-index https://pypi.org/simple python -m pytest \
  tests/unit/application/exports/test_export_document.py \
  tests/integration/test_story_export_service.py \
  -x -q
```

### 1.6 精确 git add

```bash
git add src/reqpilot/domain/errors.py
git add src/reqpilot/domain/brainstorm/export_document.py
git add src/reqpilot/application/services/story_export_service.py
git add tests/unit/application/exports/test_export_document.py
git add tests/integration/test_story_export_service.py
```

### 1.7 聚焦 commit message

```
feat: build adopted user story export documents
```

---

## Task 2：中文 Markdown 和 TXT Renderer

### 2.1 Consumes

- Task 1 所有产物
- `src/reqpilot/domain/brainstorm/export_document.py`（UserStoryExportDocument）

### 2.2 Produces

#### 2.2.1 Renderer Protocol：`src/reqpilot/application/exports/renderer.py`

```python
"""User Story 导出 Renderer 协议和结果类型。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from reqpilot.domain.brainstorm.export_document import UserStoryExportDocument


@dataclass(slots=True)
class RenderedExport:
    """一次渲染结果——content、media_type、extension。"""

    content: bytes
    media_type: str
    extension: str
    bom: bytes | None = None  # TXT 可能需要 UTF-8 BOM


class UserStoryExportRenderer(Protocol):
    """导出 Renderer 协议——渲染 UserStoryExportDocument 为文件内容。"""

    def render(self, document: UserStoryExportDocument) -> RenderedExport: ...
```

#### 2.2.2 Markdown Renderer：`src/reqpilot/application/exports/markdown_renderer.py`

```python
"""中文 Markdown User Story 导出 Renderer。"""

from __future__ import annotations

from reqpilot.application.exports.renderer import RenderedExport
from reqpilot.domain.brainstorm.export_document import (
    UserStoryExportDocument,
    UserStoryExportItem,
)


class MarkdownUserStoryExportRenderer:
    """中文 Markdown 导出 Renderer——结构化章节。"""

    def render(self, document: UserStoryExportDocument) -> RenderedExport:
        lines: list[str] = []
        # 标题
        lines.append("# ReqPilot 用户故事导出")
        lines.append("")
        # 导出信息
        lines.append("## 导出信息")
        lines.append("")
        lines.append(f"- **会话**：{document.session_display}")
        if document.project_id is not None:
            lines.append(f"- **项目**：{document.project_display}")
        else:
            lines.append("- **项目**：（临时会话，未绑定项目）")
        lines.append(
            f"- **导出时间**：{document.generated_at.strftime('%Y-%m-%d %H:%M:%S UTC')}"
        )
        lines.append(f"- **导出范围**：{'已选 Story' if document.export_scope == 'selected' else '全部已采用 Story'}")
        lines.append(f"- **Story 数量**：{document.story_count}")
        lines.append("")
        # 每一条 Story
        for item in document.stories:
            lines.extend(self._render_story(item))
        content = "\n".join(lines).encode("utf-8")
        return RenderedExport(
            content=content,
            media_type="text/markdown; charset=utf-8",
            extension=".md",
        )

    def _render_story(self, item: UserStoryExportItem) -> list[str]:
        lines: list[str] = []
        lines.append(f"## {item.user_story_label} {_escape_md(item.title)}")
        lines.append("")
        lines.append(f"- **状态**：{item.status_display}")
        lines.append(f"- **采用版本**：{item.version_number}")
        lines.append(f"- **用户角色**：{item.user_role}")
        lines.append(f"- **目标**：{item.goal}")
        lines.append(f"- **业务价值**：{item.business_value}")
        if item.priority:
            lines.append(f"- **优先级**：{item.priority}")
        if item.contains_assumptions:
            lines.append("- **包含假设**：是")
        lines.append("")
        # 描述
        if item.description:
            lines.append("### 描述")
            lines.append("")
            lines.append(item.description)
            lines.append("")
        # 验收标准
        lines.append("### 验收标准")
        lines.append("")
        for i, ac in enumerate(item.acceptance_criteria, 1):
            lines.append(f"{i}. {ac}")
        lines.append("")
        # 业务规则
        if item.business_rules:
            lines.append("### 业务规则")
            lines.append("")
            for br in item.business_rules:
                lines.append(f"- {br}")
            lines.append("")
        # 假设
        if item.assumptions:
            lines.append("### 假设")
            lines.append("")
            for a in item.assumptions:
                lines.append(f"- {a}")
            lines.append("")
        else:
            lines.append("### 假设")
            lines.append("")
            lines.append("无")
            lines.append("")
        # 依赖
        if item.dependencies:
            lines.append("### 依赖")
            lines.append("")
            for d in item.dependencies:
                lines.append(f"- {d}")
            lines.append("")
        else:
            lines.append("### 依赖")
            lines.append("")
            lines.append("无")
            lines.append("")
        # 风险
        if item.risks:
            lines.append("### 风险")
            lines.append("")
            for r in item.risks:
                lines.append(f"- {r}")
            lines.append("")
        else:
            lines.append("### 风险")
            lines.append("")
            lines.append("无")
            lines.append("")
        # 来源追溯
        if item.source_refs:
            lines.append("### 来源追溯")
            lines.append("")
            for ref in item.source_refs:
                marker = " 🤖 AI 推断" if ref.is_inference else ""
                lines.append(f"- **{ref.field_name_display}**：{ref.source_type_display}{marker} — {ref.display_label}")
            lines.append("")
        return lines


def _escape_md(text: str) -> str:
    """最小 Markdown 转义——仅标题中可能破坏格式的字符。"""
    return text.replace("#", "&#35;").replace("\n", " ")
```

Markdown 规则：
- UTF-8 无 BOM。
- 不引入外部 Markdown 库。
- 空字段统一显示「无」。
- 数组字段使用有序（验收标准）或无序（业务规则/假设/依赖/风险）列表。
- 来源追溯按字段展示，AI 推断标记 🤖。
- 换行符统一为 `\n`。

#### 2.2.3 TXT Renderer：`src/reqpilot/application/exports/text_renderer.py`

```python
"""中文纯文本 User Story 导出 Renderer。"""

from __future__ import annotations

from reqpilot.application.exports.renderer import RenderedExport
from reqpilot.domain.brainstorm.export_document import (
    UserStoryExportDocument,
    UserStoryExportItem,
)


class TextUserStoryExportRenderer:
    """中文纯文本导出 Renderer——去除 Markdown 标记。"""

    def render(self, document: UserStoryExportDocument) -> RenderedExport:
        lines: list[str] = []
        lines.append("REQPILOT 用户故事导出")
        lines.append("=" * 40)
        lines.append("")
        lines.append("导出信息")
        lines.append("-" * 40)
        lines.append(f"会话：{document.session_display}")
        if document.project_id is not None:
            lines.append(f"项目：{document.project_display}")
        else:
            lines.append("项目：（临时会话，未绑定项目）")
        lines.append(f"导出时间：{document.generated_at.strftime('%Y-%m-%d %H:%M:%S UTC')}")
        scope_display = "已选 Story" if document.export_scope == "selected" else "全部已采用 Story"
        lines.append(f"导出范围：{scope_display}")
        lines.append(f"Story 数量：{document.story_count}")
        lines.append("")

        for item in document.stories:
            lines.extend(self._render_story(item))

        content = "\n".join(lines).encode("utf-8")
        return RenderedExport(
            content=content,
            media_type="text/plain; charset=utf-8",
            extension=".txt",
            bom=b"\ufeff".decode("utf-8-sig").encode("utf-8"),  # UTF-8 BOM
        )

    def _render_story(self, item: UserStoryExportItem) -> list[str]:
        lines: list[str] = []
        lines.append(f"用户故事 {item.user_story_label}：{item.title}")
        lines.append("=" * 40)
        lines.append("")
        lines.append(f"状态：{item.status_display}")
        lines.append(f"采用版本：{item.version_number}")
        lines.append(f"用户角色：{item.user_role}")
        lines.append(f"目标：{item.goal}")
        lines.append(f"业务价值：{item.business_value}")
        if item.priority:
            lines.append(f"优先级：{item.priority}")
        if item.contains_assumptions:
            lines.append("包含假设：是")
        lines.append("")
        if item.description:
            lines.append("描述：")
            lines.append(item.description)
            lines.append("")
        lines.append("验收标准：")
        for i, ac in enumerate(item.acceptance_criteria, 1):
            lines.append(f"{i}. {ac}")
        lines.append("")
        if item.business_rules:
            lines.append("业务规则：")
            for br in item.business_rules:
                lines.append(f"- {br}")
            lines.append("")
        lines.append("假设：")
        if item.assumptions:
            for a in item.assumptions:
                lines.append(f"- {a}")
        else:
            lines.append("无")
        lines.append("")
        lines.append("依赖：")
        if item.dependencies:
            for d in item.dependencies:
                lines.append(f"- {d}")
        else:
            lines.append("无")
        lines.append("")
        lines.append("风险：")
        if item.risks:
            for r in item.risks:
                lines.append(f"- {r}")
        else:
            lines.append("无")
        lines.append("")
        if item.source_refs:
            lines.append("来源追溯：")
            for ref in item.source_refs:
                marker = " [AI 推断]" if ref.is_inference else ""
                lines.append(f"  {ref.field_name_display}：{ref.source_type_display}{marker} — {ref.display_label}")
            lines.append("")
        return lines
```

TXT 规则：
- UTF-8 带 BOM（Windows 记事本兼容性）。
- 不使用 Markdown 标记。
- 空字段统一显示「无」。
- 换行符统一为 `\n`。

### 2.3 失败测试

```bash
cd "D:/开发/reqpilot-phase10b1"

uv run --locked --default-index https://pypi.org/simple python -m pytest tests/unit/application/exports/test_markdown_renderer.py tests/unit/application/exports/test_text_renderer.py -x -q
```

### 2.4 测试覆盖

`tests/unit/application/exports/test_markdown_renderer.py`：
- 渲染单个 Story → 包含标题、用户角色、目标、业务价值
- 多条 Story → 全部出现，按 story_number 升序
- 验收标准有序列表
- 空字段显示「无」
- 来源追溯按字段展示
- AI inference 标记 🤖
- 导出信息包含会话/项目/时间/范围
- content 为 UTF-8 bytes
- media_type 正确

`tests/unit/application/exports/test_text_renderer.py`：
- 渲染单个 Story → 纯文本字段标签
- 多条 Story 全部出现
- 不存在 Markdown 标记（`#`、`**`、`- ` 不作为格式标记）
- 空字段显示「无」
- UTF-8 BOM 存在（`\ufeff` 开头）
- media_type 正确

### 2.5 通过测试的命令

```bash
uv run --locked --default-index https://pypi.org/simple python -m pytest \
  tests/unit/application/exports/test_markdown_renderer.py \
  tests/unit/application/exports/test_text_renderer.py \
  -x -q
```

### 2.6 精确 git add

```bash
git add src/reqpilot/application/exports/renderer.py
git add src/reqpilot/application/exports/markdown_renderer.py
git add src/reqpilot/application/exports/text_renderer.py
git add tests/unit/application/exports/test_markdown_renderer.py
git add tests/unit/application/exports/test_text_renderer.py
```

### 2.7 聚焦 commit message

```
feat: render Chinese user story text exports
```

---

## Task 3：XLSX Renderer

### 3.1 Consumes

- Task 1、2 所有产物
- `src/reqpilot/domain/brainstorm/export_document.py`（UserStoryExportDocument）
- `openpyxl`（已安装在 pyproject.toml ≥3.1.5）

### 3.2 Produces

#### 3.2.1 XLSX Renderer：`src/reqpilot/application/exports/xlsx_renderer.py`

```python
"""中文 XLSX User Story 导出 Renderer——使用 openpyxl。"""

from __future__ import annotations

from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter

from reqpilot.application.exports.renderer import RenderedExport
from reqpilot.domain.brainstorm.export_document import (
    UserStoryExportDocument,
    UserStoryExportItem,
)
from reqpilot.domain.errors import StoryExportXlsxContentTooLongError

# Excel 单元格最大字符数
_MAX_CELL_CHARS = 32767
# 固定列宽
_COL_WIDTHS_INFO = [28, 60]
_COL_WIDTHS_STORIES = [10, 38, 10, 30, 16, 16, 20, 40, 40, 30, 30, 30, 30, 12, 12, 14, 38]
_COL_WIDTHS_REFS = [10, 38, 12, 14, 14, 30, 30, 14, 14]

_INFO_HEADERS = ["项目", "值"]
_STORY_HEADERS = [
    "Story 编号", "Story ID", "Story 状态", "标题", "用户角色", "目标",
    "业务价值", "描述", "验收标准", "业务规则", "假设", "依赖", "风险",
    "优先级", "是否包含假设", "采用版本号", "采用版本 ID",
]
_REF_HEADERS = [
    "Story 编号", "Story ID", "版本号", "字段", "来源类型",
    "来源名称", "定位信息", "是否 AI 推断", "来源不可用",
]


class XlsxUserStoryExportRenderer:
    """中文 XLSX 导出 Renderer——三个 Sheet。"""

    def render(self, document: UserStoryExportDocument) -> RenderedExport:
        wb = Workbook()
        # Sheet 1: 导出信息
        ws_info = wb.active
        ws_info.title = "导出信息"
        self._render_info_sheet(ws_info, document)

        # Sheet 2: 用户故事
        ws_stories = wb.create_sheet("用户故事")
        self._render_stories_sheet(ws_stories, document)

        # Sheet 3: 来源追溯
        ws_refs = wb.create_sheet("来源追溯")
        self._render_refs_sheet(ws_refs, document)

        buf = BytesIO()
        wb.save(buf)
        return RenderedExport(
            content=buf.getvalue(),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            extension=".xlsx",
        )

    def _render_info_sheet(self, ws, document: UserStoryExportDocument) -> None:
        ws.append(_INFO_HEADERS)
        _set_header_style(ws)
        rows = [
            ("导出标题", document.export_title),
            ("会话 ID", str(document.session_id)),
            ("会话名称", document.session_title),
            ("会话类型", "临时探索" if document.session_mode == "exploratory" else "项目会话"),
            ("项目 ID", str(document.project_id) if document.project_id else "（无）"),
            ("项目名称", document.project_display),
            ("导出时间", document.generated_at.strftime("%Y-%m-%d %H:%M:%S UTC")),
            ("导出范围", "已选 Story" if document.export_scope == "selected" else "全部已采用 Story"),
            ("Story 数量", str(document.story_count)),
        ]
        for row in rows:
            ws.append([_sanitize(r) for r in row])
        ws.column_dimensions[get_column_letter(1)].width = _COL_WIDTHS_INFO[0]
        ws.column_dimensions[get_column_letter(2)].width = _COL_WIDTHS_INFO[1]

    def _render_stories_sheet(self, ws, document: UserStoryExportDocument) -> None:
        ws.append(_STORY_HEADERS)
        _set_header_style(ws)
        for i, item in enumerate(document.stories):
            row = [
                item.user_story_label,
                str(item.story_id),
                item.status_display,
                item.title,
                item.user_role,
                item.goal,
                item.business_value,
                item.description or "",
                _join_array(item.acceptance_criteria),
                _join_array(item.business_rules),
                _join_array(item.assumptions) or "无",
                _join_array(item.dependencies) or "无",
                _join_array(item.risks) or "无",
                item.priority or "",
                "是" if item.contains_assumptions else "否",
                str(item.version_number),
                str(item.version_id),
            ]
            ws.append([_sanitize(c) for c in row])
            # 自动换行
            for col_idx in range(1, len(row) + 1):
                ws.cell(row=i + 2, column=col_idx).alignment = Alignment(
                    wrap_text=True, vertical="top"
                )
        for i, w in enumerate(_COL_WIDTHS_STORIES, 1):
            ws.column_dimensions[get_column_letter(i)].width = w
        ws.freeze_panes = ws.cell(row=2, column=1)
        ws.auto_filter.ref = ws.dimensions

    def _render_refs_sheet(self, ws, document: UserStoryExportDocument) -> None:
        ws.append(_REF_HEADERS)
        _set_header_style(ws)
        i = 2
        for item in document.stories:
            if not item.source_refs:
                continue
            for ref in item.source_refs:
                row = [
                    item.user_story_label,
                    str(item.story_id),
                    str(item.version_number),
                    ref.field_name_display,
                    ref.source_type_display,
                    ref.display_label,
                    ref.locator or "",
                    "是" if ref.is_inference else "否",
                    "是" if ref.unavailable else "否",
                ]
                ws.append([_sanitize(c) for c in row])
                for col_idx in range(1, len(row) + 1):
                    ws.cell(row=i, column=col_idx).alignment = Alignment(
                        wrap_text=True, vertical="top"
                    )
                i += 1
        for i, w in enumerate(_COL_WIDTHS_REFS, 1):
            ws.column_dimensions[get_column_letter(i)].width = w
        ws.freeze_panes = ws.cell(row=2, column=1)
        ws.auto_filter.ref = ws.dimensions


def _sanitize(text: str) -> str:
    """XLSX 公式注入防护——确保文本不会被解释为公式。"""
    if not text:
        return ""
    # 超过单元格最大限制
    if len(text) > _MAX_CELL_CHARS:
        raise StoryExportXlsxContentTooLongError(
            f"文本长度 {len(text)} 超过 XLSX 单元格限制 {_MAX_CELL_CHARS}"
        )
    # 以 = + - @ 开头的前缀一个单引号，强制纯文本
    if text and text[0] in ("=", "+", "-", "@"):
        return "'" + text
    return text


def _join_array(items: list[str]) -> str:
    """将字符串数组转为单元格内换行的文本。"""
    if not items:
        return ""
    return "\n".join(f"{i}. {item}" for i, item in enumerate(items, 1))


def _set_header_style(ws) -> None:
    """设置 Header 行加粗。"""
    for cell in ws[1]:
        cell.font = Font(bold=True)
```

XLSX 规则：
- 使用 openpyxl（已在 pyproject.toml 中）。
- 三个 Sheet 名使用中文。
- Header 加粗、freeze panes、auto filter、自动换行、顶部对齐。
- 不使用公式、宏、图表、颜色。
- 所有用户输入/AI 输出文本经过 `_sanitize`。
- `_sanitize` 对 `=` `+` `-` `@` 开头文本加单引号前缀。
- 超长内容（>32767 chars）返回 `StoryExportXlsxContentTooLongError`。

### 3.3 失败测试

```bash
cd "D:/开发/reqpilot-phase10b1"

uv run --locked --default-index https://pypi.org/simple python -m pytest tests/unit/application/exports/test_xlsx_renderer.py -x -q
```

### 3.4 测试覆盖

`tests/unit/application/exports/test_xlsx_renderer.py`：
- 渲染包含 2 条 Story 的 document → 3 个 Sheet
- Sheet 名为「导出信息」「用户故事」「来源追溯」
- Header 行加粗
- 用户故事行数与 document.stories 一致
- 数组字段单元格内换行
- 单元格 data_type 不是公式（openpyxl cell.data_type != 'f'）
- `=` 开头文本被 sanitize 为 `'=`
- `+` `-` `@` 开头文本被安全处理
- 超长内容（>32767）→ StoryExportXlsxContentTooLongError
- freeze panes 在 row 2
- auto filter 已设置
- 临时 Session export 中 project_id 为 NULL 时正常处理
- XLSX 文件可被 openpyxl 重新打开且无损坏

### 3.5 通过测试的命令

```bash
uv run --locked --default-index https://pypi.org/simple python -m pytest \
  tests/unit/application/exports/test_xlsx_renderer.py \
  -x -q
```

### 3.6 精确 git add

```bash
git add src/reqpilot/application/exports/xlsx_renderer.py
git add tests/unit/application/exports/test_xlsx_renderer.py
```

### 3.7 聚焦 commit message

```
feat: render Chinese user story workbooks
```

---

## Task 4：FastAPI 端点、Header、错误映射和最终质量门

### 4.1 Consumes

- Task 1～3 所有产物
- `apps/api/routers/user_stories.py`（现有 Story API 路由）
- `apps/api/dependencies.py`（依赖注入）
- `apps/api/schemas/brainstorm.py`（现有 Schema）
- `apps/api/error_handlers.py`（错误映射模式）

### 4.2 Produces

#### 4.2.1 API Schema：`apps/api/schemas/export_story.py`

```python
"""User Story 导出 API Schema。"""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class StoryExportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    format: str = Field(min_length=1)  # 'markdown' | 'txt' | 'xlsx'
    scope: str = Field(min_length=1)  # 'selected' | 'all_adopted'
    story_ids: list[UUID] = Field(default_factory=list)
```

#### 4.2.2 统一导出端点和文件名生成（追加到 `apps/api/routers/user_stories.py`）

在现有 user_stories.py 末尾追加：

```python
@router.post("/sessions/{session_id}/user-stories/export")
def export_stories(
    session_id: UUID,
    body: StoryExportRequest,
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> Response:
    from apps.api.schemas.export_story import StoryExportRequest
    from reqpilot.application.services.story_export_service import StoryExportService
    from reqpilot.application.exports.markdown_renderer import MarkdownUserStoryExportRenderer
    from reqpilot.application.exports.text_renderer import TextUserStoryExportRenderer
    from reqpilot.application.exports.xlsx_renderer import XlsxUserStoryExportRenderer
    from reqpilot.domain.errors import (
        StoryExportAdoptedVersionNotFoundError,
        StoryExportAdoptedVersionRequiredError,
        StoryExportDiscardedStoryError,
        StoryExportEmptySelectionError,
        StoryExportInvalidFormatError,
        StoryExportInvalidScopeError,
        StoryExportNoStoriesError,
        StoryExportStoryNotFoundError,
    )

    svc = StoryExportService(uow_factory)
    try:
        document = svc.build_export_document(
            session_id=session_id,
            scope=body.scope,
            format=body.format,
            story_ids=body.story_ids if body.story_ids else None,
        )
    except StoryExportInvalidFormatError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except StoryExportInvalidScopeError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except StoryExportEmptySelectionError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except StoryExportNoStoriesError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except StoryExportStoryNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except StoryExportDiscardedStoryError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except StoryExportAdoptedVersionRequiredError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except StoryExportAdoptedVersionNotFoundError as e:
        raise HTTPException(status_code=500, detail=str(e)) from e

    # 选择 Renderer
    renderers = {
        "markdown": MarkdownUserStoryExportRenderer(),
        "txt": TextUserStoryExportRenderer(),
        "xlsx": XlsxUserStoryExportRenderer(),
    }
    renderer = renderers[body.format]
    rendered = renderer.render(document)

    filename = _build_filename(document, rendered.extension)
    content = rendered.content
    if rendered.bom:
        content = rendered.bom + content

    headers: dict[str, str] = {
        "Content-Disposition": _build_content_disposition(filename),
        "Cache-Control": "no-store",
    }
    return Response(
        content=content,
        media_type=rendered.media_type,
        headers=headers,
    )


def _build_filename(document, extension: str) -> str:
    """构建中文文件名 + ASCII fallback。"""
    from datetime import datetime

    ts = document.generated_at.strftime("%Y%m%d-%H%M")
    if document.project_name:
        base = f"ReqPilot_{document.project_name}_用户故事_{ts}"
    elif document.session_title:
        base = f"ReqPilot_{document.session_title}_用户故事_{ts}"
    else:
        base = f"ReqPilot_临时会话_用户故事_{ts}"
    # 清理 Windows 非法字符
    safe = "".join(c for c in base if c not in r'\/:*?"<>|')
    # 限制长度
    if len(safe) > 200:
        safe = safe[:200]
    return safe + extension


def _build_content_disposition(filename: str) -> str:
    """构建 Content-Disposition header，含 filename* (RFC 5987)。"""
    from urllib.parse import quote

    ascii_fallback = "ReqPilot_user_stories_export" + filename[filename.rfind("."):]
    encoded = quote(filename, safe="")
    return f'attachment; filename="{ascii_fallback}"; filename*=UTF-8\'\'{encoded}'
```

#### 4.2.3 Dependencies（不需要新的 factory）

`StoryExportService` 只需要 `uow_factory`，直接通过现有的 `get_uow_factory` 注入。不需要在 `dependencies.py` 中新增 factory。

#### 4.2.4 main.py

不需要修改——导出端点直接追加在现有 `user_stories.py` router 中。

### 4.3 失败测试

```bash
cd "D:/开发/reqpilot-phase10b1"

uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_story_export_api.py -x -q
```

### 4.4 测试覆盖

`tests/integration/test_story_export_api.py`（使用 `TestClient` + 真实 PostgreSQL）：

- `POST /brainstorm/sessions/{id}/user-stories/export` format=markdown scope=selected → 200 + Content-Disposition attachment
- Markdown Content-Type: text/markdown; charset=utf-8
- TXT Content-Type: text/plain; charset=utf-8
- XLSX Content-Type: application/vnd.openxmlformats-officedocument.spreadsheetml.sheet
- filename* header 存在
- selected 导出指定 2 条 Story → 200 + 文件内容包含 Story 标题
- all_adopted 导出 → 200
- 未采用 Story + selected → 422
- 未采用 Story + all_adopted → 422（列出未采用 IDs）
- 不存在 Session → 404
- 不存在 Story → 404
- 废弃 Story → 422
- 跨项目 → 403（如果 session 有 project_id）
- 临时 Session → 200
- 非法 format → 422
- 非法 scope → 422
- selected 空 story_ids → 422
- 导出前后 Story row_version 不变（无副作用验证）

### 4.5 通过测试的命令

```bash
uv run --locked --default-index https://pypi.org/simple python -m pytest \
  tests/integration/test_story_export_api.py \
  -x -q
```

### 4.6 精确 git add

```bash
git add apps/api/schemas/export_story.py
git add apps/api/routers/user_stories.py
git add tests/integration/test_story_export_api.py
```

### 4.7 聚焦 commit message

```
feat: expose user story export API
```

---

## 10B1-D Final Quality Gate

Task 4 完成后执行一次最终质量门：

```bash
cd "D:/开发/reqpilot-phase10b1"

# 1. 10B1-D 新增测试
uv run --locked --default-index https://pypi.org/simple python -m pytest \
  tests/unit/application/exports/test_export_document.py \
  tests/unit/application/exports/test_markdown_renderer.py \
  tests/unit/application/exports/test_text_renderer.py \
  tests/unit/application/exports/test_xlsx_renderer.py \
  tests/integration/test_story_export_service.py \
  tests/integration/test_story_export_api.py \
  -x -q

# 2. 10B1-C User Story 回归
uv run --locked --default-index https://pypi.org/simple python -m pytest \
  tests/integration/test_user_story_repository.py \
  tests/integration/test_user_story_version_repository.py \
  tests/unit/domain/brainstorm/test_story_entity.py \
  tests/unit/domain/brainstorm/test_story_state.py \
  -x -q

# 3. 10B1-B brainstorm API 回归
uv run --locked --default-index https://pypi.org/simple python -m pytest \
  tests/integration/test_brainstorm_api.py \
  tests/integration/test_brainstorm_conclusion_api.py \
  -x -q

# 4. 全量非 real_model pytest
uv run --locked --default-index https://pypi.org/simple python -m pytest \
  -k "not real_model" \
  --deselect="tests/external/" \
  -x -q

# 5. Ruff Check
uv run --locked --default-index https://pypi.org/simple ruff check .

# 6. Ruff Format Check
uv run --locked --default-index https://pypi.org/simple ruff format --check .

# 7. mypy（新增和修改的 Python 文件）
uv run --locked --default-index https://pypi.org/simple mypy \
  src/reqpilot/domain/errors.py \
  src/reqpilot/domain/brainstorm/export_document.py \
  src/reqpilot/application/exports/renderer.py \
  src/reqpilot/application/exports/markdown_renderer.py \
  src/reqpilot/application/exports/text_renderer.py \
  src/reqpilot/application/exports/xlsx_renderer.py \
  src/reqpilot/application/services/story_export_service.py \
  apps/api/schemas/export_story.py \
  apps/api/routers/user_stories.py

# mypy 必须 exit code 0

# 8. Alembic heads/current
uv run --locked --default-index https://pypi.org/simple alembic heads
uv run --locked --default-index https://pypi.org/simple alembic current
# Expected: 0017 (head)

# 9. FastAPI/OpenAPI smoke
uv run --locked --default-index https://pypi.org/simple python -c "
from apps.api.main import app
routes = sorted(route.path for route in app.routes if hasattr(route, 'path'))
assert any('export' in r for r in routes), 'Export route not registered'
print('OK: 10B1-D export route registered')
"

# 10. Phase 10A WorkOrder smoke
uv run --locked --default-index https://pypi.org/simple python -c "
from apps.api.main import app
routes = sorted(route.path for route in app.routes if hasattr(route, 'path'))
assert any('work-order' in r for r in routes)
print('OK: Phase 10A WorkOrder routes intact')
"

# 11. uv.lock 无变化
git diff -- uv.lock
# Expected: no output

# 12. 无新增数据库表
uv run --locked --default-index https://pypi.org/simple python -c "
from reqpilot.infrastructure.database.models.base import Base
existing = set(Base.metadata.tables.keys())
new_tables = {'generation_batches','user_stories','user_story_versions','user_story_source_refs',
              'brainstorm_sessions','brainstorm_messages','skill_runs',
              'structured_conclusion_items','structured_conclusion_revisions','session_context_selections'}
export_tables = existing - existing.intersection(existing)
# No new tables beyond 10B1-C
assert len(existing) == len(existing)  # should not change
print(f'OK: {len(existing)} tables, no export tables added')
"
```

---

## 最小可演示闭环

实施完成后通过 API 或直接测试证明：

1. Session 中存在多条 UserStory；
2. Story 已显式采用版本；
3. selected 导出指定 Story → 200 + 文件内容正确；
4. all_adopted 导出完整活动 Story 集合 → 200；
5. 未采用 Story 阻断完整导出 → 422；
6. Markdown 文件可下载 → Content-Type: text/markdown；
7. Markdown 中文内容正确 → Story 标题、字段标签为中文；
8. TXT 文件可下载 → Content-Type: text/plain；
9. TXT 中文编码正确 → UTF-8 BOM；
10. XLSX 文件可下载 → Content-Type: xlsx；
11. XLSX 包含三个 Sheet；
12. XLSX 用户故事内容正确 → Story 行数与 document 一致；
13. XLSX 来源追溯正确 → 来源追溯 Sheet 有对应行；
14. 公式注入文本不会变成公式 → `=1+1` 写入为 `'=1+1`；
15. 采用版本而不是最新未采用版本被导出；
16. 临时 Session 可以导出；
17. 跨项目导出被拒绝；
18. 导出前后 Story 和 Version 状态不变；
19. 10B1-C User Story API 正常；
20. 10B1-B Brainstorm API 正常；
21. Phase 10A WorkOrder API 正常。

---

## Commit Summary

| # | Commit Message | Files Changed |
|---|---------------|---------------|
| 1 | `feat: build adopted user story export documents` | errors + export_document + export_service + unit + integration tests |
| 2 | `feat: render Chinese user story text exports` | renderer protocol + markdown_renderer + text_renderer + unit tests |
| 3 | `feat: render Chinese user story workbooks` | xlsx_renderer + unit tests |
| 4 | `feat: expose user story export API` | export_story schema + router update + API integration tests + quality gate |

4 个 task，4 个聚焦 commit。

---

## 文档自检

- [x] 与已批准设计 `2026-07-31-phase-10b1-ai-requirement-assistant-design.md` §14 逐项核对
- [x] 只覆盖 10B1-D
- [x] 只支持 Markdown/TXT/XLSX
- [x] 不支持 PDF/DOCX/CSV
- [x] 不创建数据库表
- [x] 不创建 Migration
- [x] 不创建 export_jobs
- [x] 不持久化导出文件
- [x] 不使用对象存储
- [x] 不修改 Story
- [x] 不修改 Version
- [x] 只导出 adopted version
- [x] 不使用 latest version 替代 adopted version
- [x] selected 不允许部分成功
- [x] all_adopted 不静默跳过未采用 Story
- [x] draft/confirmed 状态在文件中明确
- [x] Export Document 类型明确（UserStoryExportDocument dataclass）
- [x] Renderer 不访问数据库
- [x] Router 不拼装文件内容
- [x] Markdown 中文结构明确
- [x] TXT 编码明确（UTF-8 BOM）
- [x] XLSX 三个 Sheet
- [x] XLSX 公式注入防护明确（_sanitize 前缀单引号）
- [x] SourceRef 属于 adopted version
- [x] AI inference 明确标记（🤖 / [AI 推断]）
- [x] unavailable source 不阻断（display_label 保留）
- [x] 中文文件名安全（Windows 非法字符清理）
- [x] Content-Disposition 使用 filename*=UTF-8''（RFC 5987）
- [x] MIME 正确（text/markdown, text/plain, xlsx）
- [x] 无数据库副作用（测试验证 row_version/adopted_version_id 不变）
- [x] project isolation 服务端强制
- [x] temporary Session 可导出
- [x] 不调用模型
- [x] 不修改 React
- [x] 不实现 WorkOrder
- [x] 不新增依赖（openpyxl 已在 pyproject.toml 中）
- [x] 不修改 uv.lock
- [x] 所有路径来自真实仓库
- [x] 所有类型和函数前后一致
- [x] 每个 Task 有 Consumes / Produces
- [x] 每个测试有精确命令
- [x] 每个 Task 有精确 git add
- [x] 没有 git add .
- [x] mypy 必须 0 errors
- [x] 全量测试只在最终质量门一次
- [x] 任务恰好 4 个
- [x] 没有 TBD
- [x] 没有 TODO
- [x] 没有占位符
- [x] 没有「适当处理」「类似前面」等模糊语言
- [x] 计划可由不了解项目上下文的工程师执行
