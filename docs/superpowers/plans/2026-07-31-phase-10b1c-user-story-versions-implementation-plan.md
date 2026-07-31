# Phase 10B1-C User Story Versions Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在已确认的结构化结论基础上，实现显式生成 User Story、Generation Batch、不可覆盖的版本历史、人工与 AI 调整、显式采用和 Story 生命周期，为后续中文导出及 WorkOrder 快照提供稳定事实源。

**Architecture:** PostgreSQL 继续作为唯一事实源；新增 GenerationBatch、UserStory、UserStoryVersion 和 UserStorySourceRef 四个领域实体。`user_story_generation` 与 `user_story_refinement` 统一通过现有 SkillExecutor 和 Model Gateway 执行，AI 输出只创建不可变 Story 或不可变版本，不写入采用状态列；只有用户显式采用后才更新 UserStory.adopted_version_id 作为唯一持久化的当前采用事实源。

**Tech Stack:** Python 3.12、FastAPI、SQLAlchemy、Alembic、Pydantic、PostgreSQL、现有 Skill registry、现有 Model Gateway、FakeModelGateway、pytest、Ruff、mypy。

---

## Global Constraints

- 仅实现 10B1-C；
- PostgreSQL 是唯一事实源；
- AI 助手是辅助流程；
- 不修改 Phase 10A WorkOrder 主流程；
- 不修改 10B1-B 结构化结论语义；
- User Story 必须由用户显式触发生成；
- 重新生成不得覆盖旧批次或旧版本；
- AI 调整只创建不可变新版本，不自动 adopt；
- 人工编辑必须创建新版本；
- 每条 Story 同时最多一个当前采用版本；
- 未采用版本不得进入后续正式 WorkOrder；
- 用户必须显式采用版本；
- 历史版本只读；
- confirmed Story 与 adopted version 是两个不同概念；
- 所有 Story Skill 只能通过 Model Gateway；
- 模型由服务端配置；
- 测试使用 FakeModelGateway；
- 不调用真实模型；
- 不实现中文导出；
- 不实现 WorkOrder 分组；
- 不实现 WorkOrder 快照；
- 不创建 UserStoryWorkOrderLink；
- 不修改 React；
- 不升级依赖；
- 不修改 uv.lock；
- 新增及修改代码的 mypy 必须为 0 errors；
- 严禁过度测试。

---

## File Map

基于仓库实际结构（`src/reqpilot/`）。

### New Files（Create）

```
# Migration
alembic/versions/0017_add_user_story_generation_batch_version_tables.py

# Domain entities
src/reqpilot/domain/brainstorm/story_entity.py
src/reqpilot/domain/brainstorm/story_repository.py
src/reqpilot/domain/brainstorm/story_state.py

# ORM models
src/reqpilot/infrastructure/database/models/generation_batch.py
src/reqpilot/infrastructure/database/models/user_story.py
src/reqpilot/infrastructure/database/models/user_story_version.py
src/reqpilot/infrastructure/database/models/user_story_source_ref.py

# Repository implementations
src/reqpilot/infrastructure/database/repositories/generation_batch_repository.py
src/reqpilot/infrastructure/database/repositories/user_story_repository.py
src/reqpilot/infrastructure/database/repositories/user_story_version_repository.py
src/reqpilot/infrastructure/database/repositories/user_story_source_ref_repository.py

# Skill schemas (expanded)
src/reqpilot/ai/skills/story_generation_schemas.py
src/reqpilot/ai/skills/story_refinement_schemas.py

# Application services
src/reqpilot/application/services/story_generation_service.py
src/reqpilot/application/services/story_refinement_service.py
src/reqpilot/application/services/story_lifecycle_service.py

# API router (new file, separate from brainstorm.py)
apps/api/routers/user_stories.py

# Tests
tests/unit/domain/brainstorm/test_story_entity.py
tests/unit/domain/brainstorm/test_story_state.py
tests/integration/test_generation_batch_repository.py
tests/integration/test_user_story_repository.py
tests/integration/test_user_story_version_repository.py
tests/integration/test_user_story_source_ref_repository.py
tests/integration/test_story_generation_service.py
tests/integration/test_story_refinement_service.py
tests/integration/test_story_lifecycle_service.py
tests/integration/test_user_story_api.py
```

### Existing Files Modified（Modify）

```
src/reqpilot/domain/enums.py                            — append 10B1-C enums
src/reqpilot/domain/errors.py                           — append 10B1-C error classes
src/reqpilot/ai/skills/definitions.py                   — replace _StoryGenerationInput/_StoryGenerationOutput with formal schemas
src/reqpilot/infrastructure/database/unit_of_work.py     — add 4 repository properties
src/reqpilot/infrastructure/database/models/__init__.py  — import 4 new ORM records
src/reqpilot/application/ports/unit_of_work.py           — add 4 repository protocol properties
apps/api/schemas/brainstorm.py                           — append 10B1-C user story API schemas
apps/api/dependencies.py                                 — append 10B1-C service factories
apps/api/main.py                                         — register user_stories router
tests/unit/infrastructure/test_metadata_four_tables.py   — add 4 new tables to expected set
```

---

## Task 1：Migration 0017、枚举与 SQLAlchemy 模型

### 1.1 Consumes

- `alembic/versions/0016_add_session_context_selection_conclusion_tables.py`（当前 head）
- `src/reqpilot/domain/enums.py`（现有 StrEnum 模式，含 10B1-A/B 枚举）
- `src/reqpilot/domain/errors.py`（现有 BrainstormError 体系和 10B1-A/B 错误类）
- `src/reqpilot/infrastructure/database/models/brainstorm_session.py`（ORM Record 风格参考）
- `src/reqpilot/infrastructure/database/models/__init__.py`（Base、Record 导入与 __all__）
- `tests/unit/infrastructure/test_metadata_four_tables.py`（table count 测试）

### 1.2 Produces

#### 1.2.1 Enums（追加到 `src/reqpilot/domain/enums.py`）

在现有 `# Phase 10B1-B` 枚举区块末尾追加 `# Phase 10B1-C：User Story 与版本枚举` 区块：

```python
# Phase 10B1-C：User Story 与版本枚举

class StoryStatus(StrEnum):
    """User Story 生命周期状态。"""
    DRAFT = "draft"
    CONFIRMED = "confirmed"
    DISCARDED = "discarded"


class StoryChangeSource(StrEnum):
    """Story 版本变更来源。"""
    AI_GENERATION = "ai_generation"
    AI_REGENERATION = "ai_regeneration"
    AI_REFINEMENT = "ai_refinement"
    USER_EDIT = "user_edit"
    USER_CREATED = "user_created"
    SPLIT = "split"
    MERGE = "merge"


class GenerationKind(StrEnum):
    """生成批次类型。"""
    INITIAL = "initial"
    REGENERATE_ALL = "regenerate_all"
    REGENERATE_SELECTED = "regenerate_selected"


class GenerationBatchStatus(StrEnum):
    """生成批次状态。"""
    COMPLETED = "completed"


class StoryGenerationReadiness(StrEnum):
    """User Story 生成准备度。"""
    READY = "ready"
    PARTIAL = "partial"
    INSUFFICIENT = "insufficient"


class FieldDiffType(StrEnum):
    """字段级版本差异类型。"""
    ADDED = "added"
    REMOVED = "removed"
    CHANGED = "changed"
    UNCHANGED = "unchanged"


class StorySourceFieldName(StrEnum):
    """UserStoryVersion 中支持 source ref 的业务字段名——受控枚举。"""
    TITLE = "title"
    USER_ROLE = "user_role"
    GOAL = "goal"
    BUSINESS_VALUE = "business_value"
    DESCRIPTION = "description"
    ACCEPTANCE_CRITERIA = "acceptance_criteria"
    BUSINESS_RULES = "business_rules"
    ASSUMPTIONS = "assumptions"
    DEPENDENCIES = "dependencies"
    RISKS = "risks"
```

#### 1.2.2 Domain Errors（追加到 `src/reqpilot/domain/errors.py`）

在现有 `# Phase 10B1-B` 错误区块末尾追加 `# Phase 10B1-C：User Story 错误` 区块：

```python
# Phase 10B1-C：User Story 错误

class StoryBatchNotFoundError(BrainstormError):
    """GenerationBatch 不存在。"""


class StoryNotFoundError(BrainstormError):
    """UserStory 不存在或跨项目访问。"""


class StoryVersionNotFoundError(BrainstormError):
    """UserStoryVersion 不存在。"""


class StoryProjectMismatchError(BrainstormError):
    """Story project_id 与请求 project_id 不匹配。"""


class StorySessionMismatchError(BrainstormError):
    """Story session_id 与请求 session_id 不匹配。"""


class StoryDiscardedError(BrainstormError):
    """Story 已废弃，不可写入。"""


class StoryAlreadyConfirmedError(BrainstormError):
    """Story 已确认，不可重复确认。"""


class StoryAdoptedVersionRequiredError(BrainstormError):
    """操作要求存在 adopted version，但当前 Story 无 adopted version。"""


class StoryVersionNotCandidateError(BrainstormError):
    """版本已是当前 adopted version（通过 version.id == story.adopted_version_id 派生），
    不可重复 adopt。"""


class StoryVersionAlreadyAdoptedError(BrainstormError):
    """版本已是当前 adopted version（version.id == story.adopted_version_id），
    与 StoryVersionNotCandidateError 语义一致，保留两者仅为向后兼容错误消费者。"""


class StoryVersionRowConflictError(BrainstormError):
    """乐观锁冲突——Story row_version 与 expected 不匹配。"""


class StoryVersionWrongStoryError(BrainstormError):
    """版本不属于指定 Story。"""


class StoryGenerationNotReadyError(BrainstormError):
    """确认信息不足，当前不能生成 Story。"""


class StoryGenerationAcknowledgementRequiredError(BrainstormError):
    """存在未确认项，需要用户显式 acknowledgment。"""


class StoryGenerationOutputInvalidError(BrainstormError):
    """user_story_generation Skill 输出 Schema 或业务规则校验失败。"""


class StoryGenerationEmptyResultError(BrainstormError):
    """Skill 输出 0 条有效 Story——不创建 Batch。"""


class StoryRefinementOutputInvalidError(BrainstormError):
    """user_story_refinement Skill 输出校验失败。"""


class StorySplitInvalidError(BrainstormError):
    """Split 输出无效——未产生 2+ 条 Story 或原 Story 信息丢失。"""


class StoryMergeRequiresMultipleStoriesError(BrainstormError):
    """Merge 需要至少 2 条 Story。"""


class StoryVersionSourceRefInvalidError(BrainstormError):
    """source_ref 校验失败——非法 source_type、missing field 等。"""
```

#### 1.2.3 Migration `alembic/versions/0017_add_user_story_generation_batch_version_tables.py`

`down_revision = '0016'`。四张表，按避免循环 FK 的顺序创建。

**Migration 创建顺序和 adopted_version FK 方案（方案 A）：**

1. 创建 `generation_batches` → FK 指向 brainstorm_sessions、skill_runs
2. 创建 `user_stories` → FK 指向 brainstorm_sessions、generation_batches；`adopted_version_id` 先为 nullable UUID 列，暂不加 FK
3. 创建 `user_story_versions` → FK 指向 user_stories、generation_batches、skill_runs
4. 创建 `user_story_source_refs` → FK 指向 user_story_versions
5. 追加 FK：`user_stories.adopted_version_id` → `user_story_versions.id`（此时 user_story_versions 表已存在，无循环问题）

**generation_batches**

| Column | Type | Constraints |
|--------|------|------------|
| id | UUID | PK |
| session_id | UUID | NOT NULL，FK → brainstorm_sessions.id |
| project_id | UUID | NULL（临时会话为空） |
| skill_run_id | UUID | NOT NULL，FK → skill_runs.id |
| request_id | UUID | NOT NULL |
| generation_intent_id | UUID | NOT NULL |
| batch_number | INTEGER | NOT NULL，CHECK >= 1 |
| generation_kind | VARCHAR(32) | NOT NULL，CHECK IN ('initial','regenerate_all','regenerate_selected') |
| source_conclusion_snapshot | JSONB | NOT NULL，DEFAULT '[]' |
| unresolved_summary | JSONB | NOT NULL，DEFAULT '{}' |
| assumptions_acknowledged | BOOLEAN | NOT NULL，DEFAULT false |
| status | VARCHAR(16) | NOT NULL，CHECK IN ('completed')，DEFAULT 'completed' |
| story_count | INTEGER | NOT NULL，CHECK >= 1 |
| payload_fingerprint | VARCHAR(64) | NOT NULL，DEFAULT '' |
| created_at | TIMESTAMPTZ | NOT NULL，server_default=func.current_timestamp() |
| created_by | UUID | NULL |

约束：
- `gb_session_id_fkey`：FK → brainstorm_sessions.id
- `gb_skill_run_id_fkey`：FK → skill_runs.id
- `gb_project_id_fkey`：FK → projects.id
- `gb_generation_kind_check`：CHECK generation_kind
- `gb_status_check`：CHECK status
- `gb_batch_number_check`：CHECK (batch_number >= 1)
- `gb_story_count_check`：CHECK (story_count >= 1)
- `gb_session_batch_unique`：UNIQUE(session_id, batch_number)
- `gb_request_id_idx`：Index on request_id
- `gb_session_id_idx`：Index on session_id

JSONB 边界：
- `source_conclusion_snapshot`：存储生成时结论摘要的不可变快照 `[{"item_id": "...", "category": "...", "content_summary": "..."}]`——只用于审计追溯，不作为 Story 内容事实源。
- `unresolved_summary`：存储 `{"unresolved_count": N, "clarification_count": N, "items": [...]}`——受控结构，不存储完整结论内容。

**user_stories**

| Column | Type | Constraints |
|--------|------|------------|
| id | UUID | PK |
| session_id | UUID | NOT NULL，FK → brainstorm_sessions.id |
| project_id | UUID | NULL（临时会话为空） |
| origin_batch_id | UUID | NOT NULL，FK → generation_batches.id |
| story_number | INTEGER | NOT NULL，CHECK >= 1 |
| status | VARCHAR(16) | NOT NULL，CHECK IN ('draft','confirmed','discarded')，DEFAULT 'draft' |
| adopted_version_id | UUID | NULL（初始无采用版本；FK 在第 5 步追加） |
| row_version | INTEGER | NOT NULL，DEFAULT 0 |
| contains_assumptions | BOOLEAN | NOT NULL，DEFAULT false |
| created_at | TIMESTAMPTZ | NOT NULL，server_default=func.current_timestamp() |
| updated_at | TIMESTAMPTZ | NOT NULL，server_default=func.current_timestamp() |
| discarded_at | TIMESTAMPTZ | NULL |
| created_by | UUID | NULL |

约束：
- `us_session_id_fkey`：FK → brainstorm_sessions.id
- `us_origin_batch_id_fkey`：FK → generation_batches.id
- `us_project_id_fkey`：FK → projects.id
- `us_status_check`：CHECK status
- `us_story_number_check`：CHECK (story_number >= 1)
- `us_session_story_unique`：UNIQUE(session_id, story_number)
- `us_session_id_idx`：Index on session_id
- `us_project_id_idx`：Index on project_id
- `us_status_idx`：Index on status
- `us_row_version_idx`：Index on (id, row_version)——辅助乐观锁查询
- `us_adopted_version_id_fkey`：FK → user_story_versions.id（第 5 步追加，ON DELETE SET NULL？NO ACTION）

规则：
- `adopted_version_id` 初始为 NULL，Story 创建时无采用版本。
- `story_number` 在 session 内递增，与 `batch_number` 无关。
- `discarded_at IS NOT NULL` 表示已废弃；status 保留原值。
- `adopted_version_id` 通过数据库 FK → `user_story_versions.id` 保证引用完整性；
  服务层附加校验 `version.story_id == story.id`，保证 adopted version 属于同一 Story。

**user_story_versions**

| Column | Type | Constraints |
|--------|------|------------|
| id | UUID | PK |
| story_id | UUID | NOT NULL，FK → user_stories.id |
| version_number | INTEGER | NOT NULL，CHECK >= 1 |
| title | VARCHAR(500) | NOT NULL |
| user_role | TEXT | NOT NULL |
| goal | TEXT | NOT NULL |
| business_value | TEXT | NOT NULL |
| description | TEXT | NOT NULL，DEFAULT '' |
| acceptance_criteria | JSONB | NOT NULL，DEFAULT '[]' |
| business_rules | JSONB | NOT NULL，DEFAULT '[]' |
| assumptions | JSONB | NOT NULL，DEFAULT '[]' |
| dependencies | JSONB | NOT NULL，DEFAULT '[]' |
| risks | JSONB | NOT NULL，DEFAULT '[]' |
| priority | VARCHAR(16) | NULL |
| change_source | VARCHAR(32) | NOT NULL，CHECK IN ('ai_generation','ai_regeneration','ai_refinement','user_edit','user_created','split','merge') |
| change_reason | TEXT | NOT NULL，DEFAULT '' |
| source_batch_id | UUID | NULL，FK → generation_batches.id |
| source_skill_run_id | UUID | NULL，FK → skill_runs.id |
| source_story_ids | JSONB | NULL（split/merge 场景记录 parent Story IDs） |
| created_at | TIMESTAMPTZ | NOT NULL，server_default=func.current_timestamp() |
| created_by | UUID | NULL |

约束：
- `usv_story_id_fkey`：FK → user_stories.id
- `usv_source_batch_id_fkey`：FK → generation_batches.id
- `usv_source_skill_run_id_fkey`：FK → skill_runs.id
- `usv_change_source_check`：CHECK change_source
- `usv_version_number_check`：CHECK (version_number >= 1)
- `usv_story_version_unique`：UNIQUE(story_id, version_number)
- `usv_story_id_idx`：Index on story_id
- `usv_story_version_idx`：Index on (story_id, version_number DESC)

JSONB 边界——严格受控：

- `acceptance_criteria`：`string[]`——Pydantic 校验每个元素为 `str(min_length=1)`。
- `business_rules`：`string[]`——同上。
- `assumptions`：`string[]`——同上。
- `dependencies`：`string[]`——同上。
- `risks`：`string[]`——每个元素为简单 risk description string。不嵌套 Risk 对象（Risk 结构化评估属于 Phase 5，不在此处重复）。
- `source_story_ids`：`UUID[]`——split/merge 场景记录 parent Story IDs，NULL 表示非 split/merge 版本。

数据库层不约束 JSONB 内部结构（PostgreSQL JSONB 不做 schema enforcement），Pydantic 校验在 domain/service 层执行。

版本规则：
- 版本创建后不可变（内容不修改、不执行 UPDATE）。
- `version_number` 在 Story 内唯一且递增（repository 负责分配）。
- 版本不持久化采用状态——采用状态由 `UserStory.adopted_version_id` 唯一确定。
- `change_source=ai_generation` 用于首次生成。
- `change_source=ai_regeneration` 用于 regenerate selected（在原 Story 上创建新版本）。
- `change_source=split` / `merge` 记录 source_story_ids。
- 所有新版本默认不被自动采用；只有用户显式 adopt 后才更新 `adopted_version_id`。

**user_story_source_refs**

| Column | Type | Constraints |
|--------|------|------------|
| id | UUID | PK |
| story_version_id | UUID | NOT NULL，FK → user_story_versions.id |
| field_name | VARCHAR(32) | NOT NULL，CHECK IN（StorySourceFieldName 枚举值） |
| source_type | VARCHAR(32) | NOT NULL，CHECK IN ('user_message','project_document','requirement_version','ai_inference') |
| source_id | UUID | NOT NULL |
| source_version_id | UUID | NULL |
| message_id | UUID | NULL |
| conclusion_item_id | UUID | NULL（来源为 conclusion item 时填充） |
| conclusion_revision_id | UUID | NULL |
| display_label | VARCHAR(300) | NOT NULL，DEFAULT '' |
| locator | TEXT | NULL |
| is_inference | BOOLEAN | NOT NULL，DEFAULT false |
| unavailable_snapshot | JSONB | NULL（source 不可用时保留历史引用快照） |
| created_at | TIMESTAMPTZ | NOT NULL，server_default=func.current_timestamp() |

约束：
- `ussr_version_id_fkey`：FK → user_story_versions.id
- `ussr_field_name_check`：CHECK field_name IN (...)
- `ussr_source_type_check`：CHECK source_type IN (...)
- `ussr_version_id_idx`：Index on story_version_id
- `ussr_field_name_idx`：Index on (story_version_id, field_name)

规则：
- 每条 source ref 必须属于具体 StoryVersion。
- 一条 field 允许多个 source ref。
- `is_inference=True` 标记 AI 推断来源。
- `unavailable_snapshot`：当 source 当前不可访问时，保留 `{"display_label": "...", "source_type": "..."}` 历史引用。不复制完整文档内容。
- `field_name` 必须使用 `StorySourceFieldName` 受控枚举。
- 复用 10B1-B `source_ref_schemas.py` 中的四种 `SourceRefType`。
- 不创建完整的 discriminated union schema——10B1-C source refs 使用扁平的单一 model（因为存储已扁平化到 user_story_source_refs 表），不复制 10B1-B 的四种 SourceRef 子类型。

#### 1.2.4 SQLAlchemy ORM Models（4 个文件）

遵循现有 `*Record` 后缀、`mapped_column` 定义和 `__table_args__` 约束命名风格。

**`src/reqpilot/infrastructure/database/models/generation_batch.py`**

```python
"""GenerationBatch ORM Model。"""
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    Boolean, CheckConstraint, DateTime, ForeignKeyConstraint,
    Index, Integer, String, UniqueConstraint, Uuid, func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from reqpilot.infrastructure.database.models.base import Base

_GENERATION_KIND_VALUES = "'initial','regenerate_all','regenerate_selected'"
_STATUS_VALUES = "'completed'"


class GenerationBatchRecord(Base):
    __tablename__ = "generation_batches"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    session_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    project_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    skill_run_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    request_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    generation_intent_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    batch_number: Mapped[int] = mapped_column(Integer, nullable=False)
    generation_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    source_conclusion_snapshot: Mapped[object] = mapped_column(
        JSONB, nullable=False, default=lambda: []
    )
    unresolved_summary: Mapped[object] = mapped_column(
        JSONB, nullable=False, default=lambda: {}
    )
    assumptions_acknowledged: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="completed", server_default="completed"
    )
    story_count: Mapped[int] = mapped_column(Integer, nullable=False)
    payload_fingerprint: Mapped[str] = mapped_column(
        String(64), nullable=False, default="", server_default=""
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
    created_by: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)

    __table_args__ = (
        CheckConstraint(
            f"generation_kind IN ({_GENERATION_KIND_VALUES})",
            name="gb_generation_kind_check",
        ),
        CheckConstraint(f"status IN ({_STATUS_VALUES})", name="gb_status_check"),
        CheckConstraint("batch_number >= 1", name="gb_batch_number_check"),
        CheckConstraint("story_count >= 1", name="gb_story_count_check"),
        ForeignKeyConstraint(
            ["session_id"], ["brainstorm_sessions.id"], name="gb_session_id_fkey"
        ),
        ForeignKeyConstraint(
            ["skill_run_id"], ["skill_runs.id"], name="gb_skill_run_id_fkey"
        ),
        ForeignKeyConstraint(
            ["project_id"], ["projects.id"], name="gb_project_id_fkey"
        ),
        UniqueConstraint("session_id", "batch_number", name="gb_session_batch_unique"),
        Index("gb_request_id_idx", "request_id"),
        Index("gb_session_id_idx", "session_id"),
    )
```

**`src/reqpilot/infrastructure/database/models/user_story.py`**

```python
"""UserStory ORM Model。"""
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    Boolean, CheckConstraint, DateTime, ForeignKeyConstraint,
    Index, Integer, String, UniqueConstraint, Uuid, func,
)
from sqlalchemy.orm import Mapped, mapped_column

from reqpilot.infrastructure.database.models.base import Base

_STATUS_VALUES = "'draft','confirmed','discarded'"


class UserStoryRecord(Base):
    __tablename__ = "user_stories"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    session_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    project_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    origin_batch_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    story_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="draft", server_default="draft"
    )
    adopted_version_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    row_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    contains_assumptions: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
    discarded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)

    __table_args__ = (
        CheckConstraint(f"status IN ({_STATUS_VALUES})", name="us_status_check"),
        CheckConstraint("story_number >= 1", name="us_story_number_check"),
        ForeignKeyConstraint(
            ["session_id"], ["brainstorm_sessions.id"], name="us_session_id_fkey"
        ),
        ForeignKeyConstraint(
            ["origin_batch_id"], ["generation_batches.id"], name="us_origin_batch_id_fkey"
        ),
        ForeignKeyConstraint(
            ["project_id"], ["projects.id"], name="us_project_id_fkey"
        ),
        UniqueConstraint("session_id", "story_number", name="us_session_story_unique"),
        Index("us_session_id_idx", "session_id"),
        Index("us_project_id_idx", "project_id"),
        Index("us_status_idx", "status"),
        Index("us_row_version_idx", "id", "row_version"),
        # adopted_version_id FK：use_alter=True 与 Migration 第 5 步推迟创建一致
        ForeignKeyConstraint(
            ["adopted_version_id"],
            ["user_story_versions.id"],
            name="us_adopted_version_id_fkey",
            use_alter=True,
        ),
    )
```

注意：`adopted_version_id` 的 FK 约束在 Migration 中第 5 步追加（使用 `use_alter=True` 让 Alembic 推迟 FK 创建，ORM `__table_args__` 中通过 `ForeignKeyConstraint` 声明同一 FK，Migration metadata 与 ORM metadata 保持完全一致）。服务层附加校验 `version.story_id == story.id`，保证 adopted version 属于同一 Story。

**`src/reqpilot/infrastructure/database/models/user_story_version.py`**

```python
"""UserStoryVersion ORM Model。"""
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint, DateTime, ForeignKeyConstraint,
    Index, Integer, String, Text, UniqueConstraint, Uuid, func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from reqpilot.infrastructure.database.models.base import Base

_CHANGE_SOURCE_VALUES = (
    "'ai_generation','ai_regeneration','ai_refinement',"
    "'user_edit','user_created','split','merge'"
)


class UserStoryVersionRecord(Base):
    __tablename__ = "user_story_versions"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    story_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    user_role: Mapped[str] = mapped_column(Text, nullable=False)
    goal: Mapped[str] = mapped_column(Text, nullable=False)
    business_value: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    acceptance_criteria: Mapped[object] = mapped_column(JSONB, nullable=False, default=lambda: [])
    business_rules: Mapped[object] = mapped_column(JSONB, nullable=False, default=lambda: [])
    assumptions: Mapped[object] = mapped_column(JSONB, nullable=False, default=lambda: [])
    dependencies: Mapped[object] = mapped_column(JSONB, nullable=False, default=lambda: [])
    risks: Mapped[object] = mapped_column(JSONB, nullable=False, default=lambda: [])
    priority: Mapped[str | None] = mapped_column(String(16), nullable=True)
    change_source: Mapped[str] = mapped_column(String(32), nullable=False)
    change_reason: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    source_batch_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    source_skill_run_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    source_story_ids: Mapped[object] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
    created_by: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)

    __table_args__ = (
        CheckConstraint(
            f"change_source IN ({_CHANGE_SOURCE_VALUES})",
            name="usv_change_source_check",
        ),
        CheckConstraint("version_number >= 1", name="usv_version_number_check"),
        ForeignKeyConstraint(
            ["story_id"], ["user_stories.id"], name="usv_story_id_fkey"
        ),
        ForeignKeyConstraint(
            ["source_batch_id"], ["generation_batches.id"], name="usv_source_batch_id_fkey"
        ),
        ForeignKeyConstraint(
            ["source_skill_run_id"], ["skill_runs.id"], name="usv_source_skill_run_id_fkey"
        ),
        UniqueConstraint("story_id", "version_number", name="usv_story_version_unique"),
        Index("usv_story_id_idx", "story_id"),
        Index("usv_story_version_idx", "story_id", "version_number"),
    )
```

**`src/reqpilot/infrastructure/database/models/user_story_source_ref.py`**

```python
"""UserStorySourceRef ORM Model。"""
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    Boolean, CheckConstraint, DateTime, ForeignKeyConstraint,
    Index, String, Text, Uuid, func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from reqpilot.infrastructure.database.models.base import Base

_FIELD_NAME_VALUES = (
    "'title','user_role','goal','business_value','description',"
    "'acceptance_criteria','business_rules','assumptions','dependencies','risks'"
)
_SOURCE_TYPE_VALUES = (
    "'user_message','project_document','requirement_version','ai_inference'"
)


class UserStorySourceRefRecord(Base):
    __tablename__ = "user_story_source_refs"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    story_version_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    field_name: Mapped[str] = mapped_column(String(32), nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    source_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    source_version_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    message_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    conclusion_item_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    conclusion_revision_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    display_label: Mapped[str] = mapped_column(
        String(300), nullable=False, default="", server_default=""
    )
    locator: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_inference: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    unavailable_snapshot: Mapped[object] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )

    __table_args__ = (
        CheckConstraint(
            f"field_name IN ({_FIELD_NAME_VALUES})", name="ussr_field_name_check"
        ),
        CheckConstraint(
            f"source_type IN ({_SOURCE_TYPE_VALUES})", name="ussr_source_type_check"
        ),
        ForeignKeyConstraint(
            ["story_version_id"],
            ["user_story_versions.id"],
            name="ussr_version_id_fkey",
        ),
        Index("ussr_version_id_idx", "story_version_id"),
        Index("ussr_field_name_idx", "story_version_id", "field_name"),
    )
```

#### 1.2.5 models/__init__.py 更新

追加 4 个新 Record 的 import 和 `__all__` 条目：

```python
from reqpilot.infrastructure.database.models.generation_batch import GenerationBatchRecord
from reqpilot.infrastructure.database.models.user_story import UserStoryRecord
from reqpilot.infrastructure.database.models.user_story_version import UserStoryVersionRecord
from reqpilot.infrastructure.database.models.user_story_source_ref import UserStorySourceRefRecord
```

#### 1.2.6 metadata table count 测试更新

更新 `tests/unit/infrastructure/test_metadata_four_tables.py` 的 `_EXPECTED_TABLES` set，新增：
- `"generation_batches"`
- `"user_stories"`
- `"user_story_versions"`
- `"user_story_source_refs"`

### 1.3 失败测试

```bash
cd "D:/开发/reqpilot-phase10b1"

# 验证 migration 存在且为 head
uv run --locked --default-index https://pypi.org/simple python -m alembic heads

# 验证 migration up → down → up
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/ -k "migration" -x -q

# 验证四张新表可通过 ORM metadata 发现
uv run --locked --default-index https://pypi.org/simple python -c "
from reqpilot.infrastructure.database.models.base import Base
tables = sorted(Base.metadata.tables.keys())
for t in ('generation_batches','user_stories','user_story_versions','user_story_source_refs'):
    assert t in tables, f'Missing table: {t}'
print('OK: 10B1-C tables discovered')
"

# 验证 metadata 四表测试通过
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/unit/infrastructure/test_metadata_four_tables.py -x -q
```

### 1.4 最小实现步骤

1. 追加 10B1-C 枚举到 `domain/enums.py`
2. 追加 10B1-C 错误类到 `domain/errors.py`
3. 创建 Migration 0017（四张表 + adopted_version FK 第 5 步追加）
4. 创建 4 个 ORM Record 文件
5. 更新 `models/__init__.py`
6. 更新 metadata table count 测试
7. 验证 migration up/down/up、constraints、FK、indexes

### 1.5 通过测试的命令

```bash
uv run --locked --default-index https://pypi.org/simple python -m pytest \
  tests/integration/ -k "migration" \
  tests/unit/infrastructure/test_metadata_four_tables.py \
  -x -q
```

### 1.6 精确 git add

```bash
git add alembic/versions/0017_add_user_story_generation_batch_version_tables.py
git add src/reqpilot/domain/enums.py
git add src/reqpilot/domain/errors.py
git add src/reqpilot/infrastructure/database/models/generation_batch.py
git add src/reqpilot/infrastructure/database/models/user_story.py
git add src/reqpilot/infrastructure/database/models/user_story_version.py
git add src/reqpilot/infrastructure/database/models/user_story_source_ref.py
git add src/reqpilot/infrastructure/database/models/__init__.py
git add tests/unit/infrastructure/test_metadata_four_tables.py
```

### 1.7 聚焦 commit message

```
feat: add user story generation and version schema
```

---

## Task 2：User Story Domain、版本规则、Repository 与 Unit of Work

### 2.1 Consumes

- Task 1 ORM models
- `src/reqpilot/domain/brainstorm/entity.py`（`@dataclass(slots=True)` 模式）
- `src/reqpilot/domain/brainstorm/conclusion_entity.py`（`StructuredConclusionItem`）
- `src/reqpilot/domain/brainstorm/source_ref_schemas.py`（SourceRefType 枚举复用）
- `src/reqpilot/domain/brainstorm/conclusion_repository.py`（Protocol 模式参考）
- `src/reqpilot/infrastructure/database/repositories/conclusion_item_repository.py`（`_to_entity` 转换模式）
- `src/reqpilot/infrastructure/database/unit_of_work.py`（UoW 实现）
- `src/reqpilot/application/ports/unit_of_work.py`（UoW Protocol）

### 2.2 Produces

#### 2.2.1 Domain Entity：`src/reqpilot/domain/brainstorm/story_entity.py`

```python
"""User Story 领域实体——GenerationBatch、UserStory、UserStoryVersion、UserStorySourceRef。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

from reqpilot.domain.enums import (
    GenerationBatchStatus,
    GenerationKind,
    StoryChangeSource,
    StoryStatus,
)


@dataclass(slots=True)
class GenerationBatch:
    """一次 User Story 生成批次——不可修改的审计记录。"""

    session_id: UUID
    skill_run_id: UUID
    request_id: UUID
    generation_intent_id: UUID
    batch_number: int
    generation_kind: GenerationKind
    story_count: int

    id: UUID = field(default_factory=uuid4)
    project_id: UUID | None = None
    source_conclusion_snapshot: list[dict[str, object]] = field(default_factory=list)
    unresolved_summary: dict[str, object] = field(default_factory=dict)
    assumptions_acknowledged: bool = False
    status: GenerationBatchStatus = GenerationBatchStatus.COMPLETED
    payload_fingerprint: str = ""
    created_at: datetime | None = None
    created_by: UUID | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.id, UUID):
            raise ValueError("id 必须为 UUID")
        if not isinstance(self.session_id, UUID):
            raise ValueError("session_id 必须为 UUID")
        if not isinstance(self.skill_run_id, UUID):
            raise ValueError("skill_run_id 必须为 UUID")
        if not isinstance(self.generation_kind, GenerationKind):
            raise ValueError(f"generation_kind 必须为 GenerationKind，实际: {type(self.generation_kind).__name__}")
        if not isinstance(self.batch_number, int) or self.batch_number < 1:
            raise ValueError(f"batch_number 必须 >= 1，实际: {self.batch_number}")
        if not isinstance(self.story_count, int) or self.story_count < 1:
            raise ValueError(f"story_count 必须 >= 1，实际: {self.story_count}")


@dataclass(slots=True)
class UserStory:
    """User Story 聚合根——身份和生命周期状态。"""

    session_id: UUID
    origin_batch_id: UUID
    story_number: int

    id: UUID = field(default_factory=uuid4)
    project_id: UUID | None = None
    status: StoryStatus = StoryStatus.DRAFT
    adopted_version_id: UUID | None = None
    row_version: int = 0
    contains_assumptions: bool = False
    created_at: datetime | None = None
    updated_at: datetime | None = None
    discarded_at: datetime | None = None
    created_by: UUID | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.id, UUID):
            raise ValueError("id 必须为 UUID")
        if not isinstance(self.session_id, UUID):
            raise ValueError("session_id 必须为 UUID")
        if not isinstance(self.origin_batch_id, UUID):
            raise ValueError("origin_batch_id 必须为 UUID")
        if not isinstance(self.status, StoryStatus):
            raise ValueError(f"status 必须为 StoryStatus，实际: {type(self.status).__name__}")
        if not isinstance(self.row_version, int) or self.row_version < 0:
            raise ValueError(f"row_version 必须 >= 0，实际: {self.row_version}")
        if not isinstance(self.story_number, int) or self.story_number < 1:
            raise ValueError(f"story_number 必须 >= 1，实际: {self.story_number}")

    def adopt_version(self, version_id: UUID) -> None:
        """显式采用版本——调用前由 service 校验 version 属于此 Story。"""
        if not isinstance(version_id, UUID):
            raise ValueError("version_id 必须为 UUID")
        if self.discarded_at is not None:
            raise ValueError("已废弃 Story 不可 adopt 版本")
        object.__setattr__(self, "adopted_version_id", version_id)
        object.__setattr__(self, "row_version", self.row_version + 1)

    def confirm(self) -> None:
        """确认 Story——要求已存在 adopted version。"""
        if self.adopted_version_id is None:
            raise ValueError("confirm 需要 adopted_version_id")
        if self.status == StoryStatus.DISCARDED:
            raise ValueError("已废弃 Story 不可 confirm")
        if self.status == StoryStatus.CONFIRMED:
            raise ValueError("Story 已确认")
        object.__setattr__(self, "status", StoryStatus.CONFIRMED)

    def discard(self) -> None:
        """软废弃 Story。"""
        if self.discarded_at is not None:
            raise ValueError("Story 已废弃")
        object.__setattr__(self, "discarded_at", datetime.now())
        # status 保留原值


@dataclass(slots=True)
class UserStoryVersion:
    """UserStory 的不可变版本——每次生成、编辑、调整创建新版本。"""

    story_id: UUID
    version_number: int
    title: str
    user_role: str
    goal: str
    business_value: str
    change_source: StoryChangeSource

    id: UUID = field(default_factory=uuid4)
    description: str = ""
    acceptance_criteria: list[str] = field(default_factory=list)
    business_rules: list[str] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)
    dependencies: list[str] = field(default_factory=list)
    risks: list[str] = field(default_factory=list)
    priority: str | None = None
    change_reason: str = ""
    source_batch_id: UUID | None = None
    source_skill_run_id: UUID | None = None
    source_story_ids: list[UUID] | None = None
    created_at: datetime | None = None
    created_by: UUID | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.story_id, UUID):
            raise ValueError("story_id 必须为 UUID")
        if not isinstance(self.version_number, int) or self.version_number < 1:
            raise ValueError(f"version_number 必须 >= 1，实际: {self.version_number}")
        if not self.title.strip():
            raise ValueError("title 不能为空白")
        if not self.user_role.strip():
            raise ValueError("user_role 不能为空白")
        if not self.goal.strip():
            raise ValueError("goal 不能为空白")
        if not self.business_value.strip():
            raise ValueError("business_value 不能为空白")
        if not isinstance(self.change_source, StoryChangeSource):
            raise ValueError(f"change_source 必须为 StoryChangeSource，实际: {type(self.change_source).__name__}")
        if len(self.acceptance_criteria) == 0:
            raise ValueError("acceptance_criteria 至少一条")
        for item in self.acceptance_criteria:
            if not isinstance(item, str) or not item.strip():
                raise ValueError("acceptance_criteria 每项必须为非空字符串")
        for field_name in ("business_rules", "assumptions", "dependencies", "risks"):
            arr = getattr(self, field_name)
            for item in arr:
                if not isinstance(item, str) or not item.strip():
                    raise ValueError(f"{field_name} 每项必须为非空字符串")
```

#### 2.2.2 Domain State：`src/reqpilot/domain/brainstorm/story_state.py`

```python
"""User Story 领域状态规则——纯函数。"""

from __future__ import annotations

from reqpilot.domain.enums import StoryStatus


def can_confirm(story_status: StoryStatus, has_adopted_version: bool) -> bool:
    """是否可以 confirm？draft + 有 adopted version → True。"""
    return story_status == StoryStatus.DRAFT and has_adopted_version


def can_discard(story_status: StoryStatus) -> bool:
    """是否可以 discard？draft 或 confirmed → True。discarded → False。"""
    return story_status in (StoryStatus.DRAFT, StoryStatus.CONFIRMED)


def can_create_new_version(story_status: StoryStatus) -> bool:
    """是否可以为 Story 创建新版本？非 discarded → True。"""
    return story_status != StoryStatus.DISCARDED


def is_version_adopted(version_id: "UUID", story_adopted_version_id: "UUID | None") -> bool:
    """版本是否为当前 adopted version？通过 version.id == story.adopted_version_id 派生。"""
    return story_adopted_version_id is not None and version_id == story_adopted_version_id


def is_version_readonly() -> bool:
    """版本是否为只读？所有版本一旦创建即不可修改——永远返回 True。"""
    return True
```

#### 2.2.3 Repository Protocols：`src/reqpilot/domain/brainstorm/story_repository.py`

```python
"""User Story Repository 协议。"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from reqpilot.domain.brainstorm.story_entity import (
    GenerationBatch,
    UserStory,
    UserStorySourceRef,
    UserStoryVersion,
)


class GenerationBatchRepository(Protocol):
    def create(self, batch: GenerationBatch) -> GenerationBatch: ...
    def get_by_id(self, batch_id: UUID) -> GenerationBatch | None: ...
    def list_by_session(
        self, session_id: UUID, *, project_id: UUID | None = None
    ) -> Sequence[GenerationBatch]: ...
    def find_by_request_id(
        self, session_id: UUID, request_id: UUID
    ) -> GenerationBatch | None: ...
    def get_next_batch_number(self, session_id: UUID) -> int: ...


class UserStoryRepository(Protocol):
    def create(self, story: UserStory) -> UserStory: ...
    def get_by_id(
        self, story_id: UUID, *, project_id: UUID | None = None
    ) -> UserStory | None: ...
    def list_by_session(
        self,
        session_id: UUID,
        *,
        include_discarded: bool = False,
        project_id: UUID | None = None,
    ) -> Sequence[UserStory]: ...
    def update(
        self, story: UserStory, *, expected_row_version: int | None = None
    ) -> UserStory: ...
    def get_next_story_number(self, session_id: UUID) -> int: ...
    def count_by_session(self, session_id: UUID) -> int: ...
    def update_project_id(self, session_id: UUID, project_id: UUID) -> int: ...


class UserStoryVersionRepository(Protocol):
    def create(self, version: UserStoryVersion) -> UserStoryVersion: ...
    def get_by_id(self, version_id: UUID) -> UserStoryVersion | None: ...
    def list_by_story(self, story_id: UUID) -> Sequence[UserStoryVersion]: ...
    def get_by_story_and_number(
        self, story_id: UUID, version_number: int
    ) -> UserStoryVersion | None: ...
    def get_next_version_number(self, story_id: UUID) -> int: ...
    def get_version_for_story(self, story_id: UUID, version_id: UUID) -> UserStoryVersion | None: ...


class UserStorySourceRefRepository(Protocol):
    def create_batch(self, refs: Sequence[UserStorySourceRef]) -> Sequence[UserStorySourceRef]: ...
    def list_by_version(self, story_version_id: UUID) -> Sequence[UserStorySourceRef]: ...
```

#### 2.2.4 Repository 实现（4 个文件）

参考 `SqlAlchemyConclusionItemRepository` 实现模式：
- 构造函数接收 `Session`。
- `_to_entity(record)` 函数将 ORM Record 转换为 domain entity。
- `create` → flush → return entity。
- `update` → select → apply changes → flush → return entity。

**`src/reqpilot/infrastructure/database/repositories/generation_batch_repository.py`**

`SqlAlchemyGenerationBatchRepository`：
- `create`：插入 GenerationBatchRecord，flush。
- `get_by_id`：按 id 查询。
- `list_by_session`：`WHERE session_id = :sid ORDER BY batch_number DESC`。若 project_id 非 None 则追加 project isolation 过滤。
- `find_by_request_id`：`WHERE session_id = :sid AND request_id = :rid`。
- `get_next_batch_number`：`SELECT COALESCE(MAX(batch_number), 0) + 1 FROM generation_batches WHERE session_id = :sid`。

**`src/reqpilot/infrastructure/database/repositories/user_story_repository.py`**

`SqlAlchemyUserStoryRepository`：
- `create`：插入 UserStoryRecord，flush。
- `get_by_id`：按 id 查询，可选 project_id 过滤。
- `list_by_session`：`WHERE session_id = :sid`，默认 `discarded_at IS NULL`，可选 `include_discarded=True`。project_id 非 None 时追加过滤。
- `update`：CAS expected_row_version（非 None 时校验，mismatch → `StoryVersionRowConflictError`），更新后 `row_version += 1`。
- `get_next_story_number`：`SELECT COALESCE(MAX(story_number), 0) + 1 FROM user_stories WHERE session_id = :sid`。
- `count_by_session`：`SELECT COUNT(*) FROM user_stories WHERE session_id = :sid AND discarded_at IS NULL`。
- `update_project_id`：批量更新 `UPDATE user_stories SET project_id = :pid WHERE session_id = :sid AND project_id IS NULL`——用于 Session bind project 后同步 Story 归属。返回 affected row count。

**`src/reqpilot/infrastructure/database/repositories/user_story_version_repository.py`**

`SqlAlchemyUserStoryVersionRepository`：
- `create`：插入 UserStoryVersionRecord，flush。
- `get_by_id`：按 id 查询。
- `list_by_story`：`WHERE story_id = :sid ORDER BY version_number DESC`。
- `get_by_story_and_number`：`WHERE story_id = :sid AND version_number = :vn`。
- `get_next_version_number`：`SELECT COALESCE(MAX(version_number), 0) + 1 FROM user_story_versions WHERE story_id = :sid`。
- `get_version_for_story`：`WHERE story_id = :sid AND id = :vid`——保证版本属于指定 Story。

**`src/reqpilot/infrastructure/database/repositories/user_story_source_ref_repository.py`**

`SqlAlchemyUserStorySourceRefRepository`：
- `create_batch`：`session.add_all(records)` → flush → return entities。
- `list_by_version`：`WHERE story_version_id = :vid`。

#### 2.2.5 Unit of Work 集成

**`src/reqpilot/infrastructure/database/unit_of_work.py`**：追加 4 个 lazy property 和对应的 import、`__enter__` 初始化、`__exit__` 清理。

```python
# imports
from reqpilot.infrastructure.database.repositories.generation_batch_repository import (
    SqlAlchemyGenerationBatchRepository,
)
from reqpilot.infrastructure.database.repositories.user_story_repository import (
    SqlAlchemyUserStoryRepository,
)
from reqpilot.infrastructure.database.repositories.user_story_version_repository import (
    SqlAlchemyUserStoryVersionRepository,
)
from reqpilot.infrastructure.database.repositories.user_story_source_ref_repository import (
    SqlAlchemyUserStorySourceRefRepository,
)

# __init__
self._generation_batches: SqlAlchemyGenerationBatchRepository | None = None
self._user_stories: SqlAlchemyUserStoryRepository | None = None
self._user_story_versions: SqlAlchemyUserStoryVersionRepository | None = None
self._user_story_source_refs: SqlAlchemyUserStorySourceRefRepository | None = None

# __enter__ 初始化
self._generation_batches = SqlAlchemyGenerationBatchRepository(self._session)
self._user_stories = SqlAlchemyUserStoryRepository(self._session)
self._user_story_versions = SqlAlchemyUserStoryVersionRepository(self._session)
self._user_story_source_refs = SqlAlchemyUserStorySourceRefRepository(self._session)

# __exit__ 清理
self._generation_batches = None
self._user_stories = None
self._user_story_versions = None
self._user_story_source_refs = None

# properties
@property
def generation_batches(self) -> SqlAlchemyGenerationBatchRepository: ...

@property
def user_stories(self) -> SqlAlchemyUserStoryRepository: ...

@property
def user_story_versions(self) -> SqlAlchemyUserStoryVersionRepository: ...

@property
def user_story_source_refs(self) -> SqlAlchemyUserStorySourceRefRepository: ...
```

**`src/reqpilot/application/ports/unit_of_work.py`**：追加 4 个 Protocol property。

```python
@property
def generation_batches(self) -> GenerationBatchRepository: ...

@property
def user_stories(self) -> UserStoryRepository: ...

@property
def user_story_versions(self) -> UserStoryVersionRepository: ...

@property
def user_story_source_refs(self) -> UserStorySourceRefRepository: ...
```

### 2.3 失败测试

```bash
cd "D:/开发/reqpilot-phase10b1"

# Domain entity tests
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/unit/domain/brainstorm/test_story_entity.py -x -q

# Domain state tests
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/unit/domain/brainstorm/test_story_state.py -x -q

# Repository integration tests
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_generation_batch_repository.py -x -q
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_user_story_repository.py -x -q
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_user_story_version_repository.py -x -q
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_user_story_source_ref_repository.py -x -q
```

### 2.4 测试覆盖

`tests/unit/domain/brainstorm/test_story_entity.py`：
- 创建 GenerationBatch（字段正确、batch_number >= 1）
- 创建 UserStory（draft、 adopted_version_id=None）
- story_number < 1 → ValueError
- UserStory.adopt_version：设置 adopted_version_id、row_version + 1
- UserStory.confirm：需要 adopted_version_id → StoryStatus.CONFIRMED
- confirm 无 adopted_version_id → ValueError
- confirm discarded → ValueError
- UserStory.discard：设置 discarded_at
- 创建 UserStoryVersion（version_number=1、change_source=ai_generation、field content validated）
- version_number < 1 → ValueError
- title/user_role/goal/business_value 空白 → ValueError
- acceptance_criteria 空 → ValueError
- acceptance_criteria 包含空字符串 → ValueError
- business_rules/assumptions/dependencies/risks 包含空字符串 → ValueError

`tests/unit/domain/brainstorm/test_story_state.py`：
- can_confirm：draft+has_adopted → True、confirmed → False、draft+no_adopted → False
- can_discard：draft → True、confirmed → True、discarded → False
- can_create_new_version：draft → True、confirmed → True、discarded → False
- is_version_adopted：version.id == story.adopted_version_id → True、不匹配 → False

`tests/integration/test_generation_batch_repository.py`：
- create batch（batch_number=1、story_count=3）
- list_by_session（按 batch_number DESC）
- find_by_request_id
- get_next_batch_number（session 内递增）
- (session_id, batch_number) UNIQUE 约束

`tests/integration/test_user_story_repository.py`：
- create story（adopted_version_id=None、row_version=0）
- list_by_session 默认排除 discarded
- list_by_session include_discarded=True
- update with expected_row_version match → row_version + 1
- update with expected_row_version mismatch → StoryVersionRowConflictError
- update_project_id（批量更新 session 内 Story 的 project_id）
- get_next_story_number（session 内递增）
- (session_id, story_number) UNIQUE 约束

`tests/integration/test_user_story_version_repository.py`：
- create version（version_number=1——无 version_status 列）
- list_by_story（按 version_number DESC）
- get_by_story_and_number
- get_next_version_number（story 内递增）
- (story_id, version_number) UNIQUE 约束
- get_version_for_story：校验 version 属于指定 story
- 版本创建后不可修改（content、change_source 等字段执行 UPDATE 被业务层禁止）

`tests/integration/test_user_story_source_ref_repository.py`：
- create_batch（多条 source ref）
- list_by_version
- field_name 约束
- source_type 约束

### 2.5 通过测试的命令

```bash
uv run --locked --default-index https://pypi.org/simple python -m pytest \
  tests/unit/domain/brainstorm/test_story_entity.py \
  tests/unit/domain/brainstorm/test_story_state.py \
  tests/integration/test_generation_batch_repository.py \
  tests/integration/test_user_story_repository.py \
  tests/integration/test_user_story_version_repository.py \
  tests/integration/test_user_story_source_ref_repository.py \
  -x -q
```

### 2.6 精确 git add

```bash
git add src/reqpilot/domain/brainstorm/story_entity.py
git add src/reqpilot/domain/brainstorm/story_repository.py
git add src/reqpilot/domain/brainstorm/story_state.py
git add src/reqpilot/infrastructure/database/repositories/generation_batch_repository.py
git add src/reqpilot/infrastructure/database/repositories/user_story_repository.py
git add src/reqpilot/infrastructure/database/repositories/user_story_version_repository.py
git add src/reqpilot/infrastructure/database/repositories/user_story_source_ref_repository.py
git add src/reqpilot/infrastructure/database/unit_of_work.py
git add src/reqpilot/application/ports/unit_of_work.py
git add tests/unit/domain/brainstorm/test_story_entity.py
git add tests/unit/domain/brainstorm/test_story_state.py
git add tests/integration/test_generation_batch_repository.py
git add tests/integration/test_user_story_repository.py
git add tests/integration/test_user_story_version_repository.py
git add tests/integration/test_user_story_source_ref_repository.py
```

### 2.7 聚焦 commit message

```
feat: persist versioned user stories
```

---

## Task 3：Generation Readiness、Skill 契约与 Story 生成

### 3.1 Consumes

- Task 1、2 所有产物
- `src/reqpilot/ai/skills/definitions.py`（USER_STORY_GENERATION skill——当前为最小 envelope）
- `src/reqpilot/ai/skills/executor.py`（SkillExecutor、SkillExecutionRequest）
- `src/reqpilot/application/services/skill_run_service.py`（SkillRunService 幂等/active/stale 模式）
- `src/reqpilot/application/services/conclusion_service.py`（ConclusionService list_items 复用）
- `src/reqpilot/domain/brainstorm/conclusion_entity.py`（StructuredConclusionItem）
- `tests/fakes/model_gateway.py`（FakeModelGateway）

### 3.2 Produces

#### 3.2.1 user_story_generation 正式 I/O Schema：`src/reqpilot/ai/skills/story_generation_schemas.py`

```python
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

    # selected regeneration 场景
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

    # 来源追溯
    source_refs: list[dict[str, object]] = Field(default_factory=list)

    # split/regenerate 场景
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

    # 模型审计 envelope
    model_provider: str | None = None
    model_name: str | None = None
```

Schema 校验规则（在 service 层执行）：
- `stories` 至少 1 条。
- 每条 StoryCandidate 的 `title`、`user_role`、`goal`、`business_value` 非空。
- `acceptance_criteria` 至少 1 条且每条非空字符串。
- 数组字段（`business_rules`、`assumptions`、`dependencies`、`risks`）元素非空。
- `source_refs` 中每条记录 `source_type` 为合法值。
- `assumptions` 与输入中未确认项一致——service 层交叉校验。

#### 3.2.2 更新 SkillDefinition

修改 `src/reqpilot/ai/skills/definitions.py`：

```python
from reqpilot.ai.skills.story_generation_schemas import (
    StoryGenerationInput,
    StoryGenerationOutput,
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
```

`_StoryGenerationInput` / `_StoryGenerationOutput` 删除。

#### 3.2.3 Generation Readiness Service：`src/reqpilot/application/services/story_generation_service.py`

`StoryGenerationService`——负责 readiness 检查和生成编排。

```python
class StoryGenerationService:
    """User Story 生成服务——readiness 检查 + 生成编排。"""

    def __init__(self, uow_factory: Callable[[], UnitOfWork], executor: SkillExecutor) -> None:
        ...

    def check_readiness(self, session_id: UUID) -> dict[str, object]:
        """检查当前 session 的生成准备度。

        Returns:
            {
                "can_generate": bool,
                "readiness": "ready" | "partial" | "insufficient",
                "confirmed_count": int,
                "ai_suggested_count": int,
                "needs_clarification_count": int,
                "unresolved_items": [...],
                "requires_acknowledgement": bool,
                "blocking_reasons": [...],
            }
        """
        ...

    def generate(
        self,
        session_id: UUID,
        generation_kind: GenerationKind,
        request_id: UUID,
        generation_intent_id: UUID,
        *,
        user_acknowledgment: bool = False,
        selected_story_ids: list[UUID] | None = None,
    ) -> GenerationBatch:
        """执行 User Story 生成——完整事务编排。"""
        ...
```

**check_readiness 逻辑**：

1. 加载 session 所有结论（`uow.conclusion_items.list_by_session(session_id)`）。
2. 统计各状态数量。
3. `confirmed_count == 0` → `can_generate=False`、`readiness=insufficient`、列出 blocking reasons（包含「确认信息不足，至少需要 1 条已确认结论」）。
4. `confirmed_count > 0`：
   - 存在 `ai_suggested` 或 `needs_clarification` → `can_generate=True`、`readiness=partial`、`requires_acknowledgement=True`、返回未确认项摘要。
   - 全部 `confirmed` → `can_generate=True`、`readiness=ready`、`requires_acknowledgement=False`。
5. 不在此阶段调用 LLM。

**generate 流程（事务编排）**：

```text
Phase 1：校验
  → 验证 session 存在 + 未归档
  → readiness 检查：insufficient → StoryGenerationNotReadyError
  → partial + 无 acknowledgment → StoryGenerationAcknowledgementRequiredError
  → 单 session active SkillRun 检查

Phase 2：构建 Skill 输入
  → 结论摘要（confirmed / ai_suggested / needs_clarification 分三组）
  → assumptions 列表
  → 如 regenerate_selected：验证 selected_story_ids 属于 session
  → 如 regenerate_selected：加载 current_story_summaries

Phase 3：Skill 执行（复用 SkillRunService.start_run）
  → skill_run_service.start_run(session_id, 'user_story_generation', ...)
  → FakeModelGateway 返回 StoryGenerationOutput
  → 失败 → SkillRun 记录错误，不创建 Batch

Phase 4：Schema 校验
  → stories 至少 1 条 → 否则 StoryGenerationEmptyResultError
  → 每条 StoryCandidate Pydantic 校验
  → title/user_role/goal/business_value 非空
  → acceptance_criteria 至少 1 条
  → 数组字段元素非空
  → 无效 → StoryGenerationOutputInvalidError，不创建 Batch

Phase 5：数据库事务
  → 创建 GenerationBatch（batch_number = get_next_batch_number）
  → 对每条 StoryCandidate：
    → 创建 UserStory（story_number，draft，origin_batch_id）
    → 创建 UserStoryVersion（version_number=1，change_source=ai_generation；无 version_status 列）
    → 创建 UserStorySourceRefs
  → commit
  → 任何一步失败 → rollback 整个 Batch 写入

Phase 6：返回
  → GenerationBatch（含 story_count）
```

**generate 中 regenerate_all 语义**：
- `generation_kind=REGENERATE_ALL`。
- 创建新 GenerationBatch。
- 创建新 UserStories（新 story_number）。
- 原 Batch 和原 Stories 保留、不修改。

**generate 中 regenerate_selected 语义**：
- `generation_kind=REGENERATE_SELECTED`。
- 对每个 `selected_story_id`：
  - Skill 输出中 `target_story_id` 匹配的 StoryCandidate → 在原 Story 上创建候选新版本（`change_source=ai_regeneration`）。
  - Skill 输出中 `target_story_id=None` 的 StoryCandidate → 创建新 Story（如模型判断需拆分）。
- 创建新 GenerationBatch。
- 未选 Story 不变化。
- 原版本保留。

### 3.3 失败测试

```bash
cd "D:/开发/reqpilot-phase10b1"

uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_story_generation_service.py -x -q
```

### 3.4 测试覆盖

`tests/integration/test_story_generation_service.py`（使用 `db_session` + `FakeModelGateway`）：

- **readiness**：信息充足且全部 confirmed → ready + can_generate
- **readiness**：信息充足但有 ai_suggested → partial + requires_acknowledgement
- **readiness**：信息不足（0 confirmed）→ insufficient + blocking_reasons
- **readiness**：acknowledgement 缺失但 readiness=partial → generate 拒绝
- **generate**：首次生成 → 创建 GenerationBatch + N 条 UserStory + 每条 version 1
- **generate**：initial Story version 1 + change_source=ai_generation + adopted_version_id=NULL
- **generate**：每条 Story 版本 1 的 business fields 与 Skill 输出一致
- **generate**：不自动 adopt
- **generate**：无效输出（空 stories）→ StoryGenerationEmptyResultError + 不创建 Batch
- **generate**：无效输出（title 空白）→ StoryGenerationOutputInvalidError + 不创建 Batch
- **generate**：Skill 失败 → 不创建 Batch + SkillRun 记录失败
- **generate**：request_id 幂等 replay
- **generate**：request_id + 不同 payload → 409
- **generate**：stale generation_intent_id → StaleSkillResultError
- **generate**：project isolation（跨项目 session 拒绝）
- **generate**：temporary session 生成临时 Story（project_id=NULL）
- **generate**：assumptions 从未确认项继承
- **generate**：contains_assumptions=True 当存在未确认项
- **regenerate_all**：创建新 Batch + 新 Stories + 旧 Batch 保留
- **regenerate_all**：旧 Stories 不变
- **regenerate_selected**：仅影响选定 Story（创建候选新版本）
- **regenerate_selected**：未选 Story 不变化
- **regenerate_selected**：model 判断拆分 → 创建新 Story（原 Story 保留）

### 3.5 通过测试的命令

```bash
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_story_generation_service.py -x -q
```

### 3.6 精确 git add

```bash
git add src/reqpilot/ai/skills/story_generation_schemas.py
git add src/reqpilot/ai/skills/definitions.py
git add src/reqpilot/application/services/story_generation_service.py
git add tests/integration/test_story_generation_service.py
```

### 3.7 聚焦 commit message

```
feat: generate user story batches from brainstorm conclusions
```

---

## Task 4：user_story_refinement、人工操作、字段级 Diff

### 4.1 Consumes

- Task 1、2、3 所有产物
- `src/reqpilot/ai/skills/definitions.py`（USER_STORY_REFINEMENT skill——当前为最小 envelope）
- `src/reqpilot/ai/skills/executor.py`（SkillExecutor）
- `src/reqpilot/application/services/skill_run_service.py`（SkillRunService）

### 4.2 Produces

#### 4.2.1 user_story_refinement 正式 I/O Schema：`src/reqpilot/ai/skills/story_refinement_schemas.py`

```python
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

    operation: str  # 'rewrite' | 'supplement' | 'change_role' | 'improve_ac' | 'split' | 'merge' | 'adjust'

    # 操作的 Story
    selected_story_id: UUID
    selected_version_summary: dict[str, object] = Field(default_factory=dict)

    # merge 场景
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

    # 修改单条 Story
    new_candidate_version: RefinementResult | None = None

    # split / merge
    new_candidate_stories: list[RefinementResult] = Field(default_factory=list)

    change_summary: str = ""
    assumptions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    # 模型审计
    model_provider: str | None = None
    model_name: str | None = None
```

#### 4.2.2 更新 SkillDefinition

修改 `src/reqpilot/ai/skills/definitions.py`：

```python
from reqpilot.ai.skills.story_refinement_schemas import (
    StoryRefinementInput,
    StoryRefinementOutput,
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
```

`_StoryRefinementInput` / `_StoryRefinementOutput` 删除。

#### 4.2.3 Story Refinement Service：`src/reqpilot/application/services/story_refinement_service.py`

`StoryRefinementService`——负责 AI refinement、人工编辑、split/merge 和字段级 diff。

```python
class StoryRefinementService:
    """User Story 调整服务——AI refinement、人工编辑、split/merge、版本对比。"""

    def __init__(
        self,
        uow_factory: Callable[[], UnitOfWork],
        executor: SkillExecutor,
        skill_run_service: SkillRunService,
    ) -> None:
        ...

    # ── AI Refinement ──

    def refine(
        self,
        session_id: UUID,
        story_id: UUID,
        operation: str,
        user_instruction: str,
        request_id: UUID,
        generation_intent_id: UUID,
        *,
        related_story_ids: list[UUID] | None = None,
    ) -> dict[str, object]:
        """AI 调整——创建候选新版本或新 Story（split/merge）。"""
        ...

    # ── 人工操作 ──

    def manual_create(
        self,
        session_id: UUID,
        title: str,
        user_role: str,
        goal: str,
        business_value: str,
        *,
        description: str = "",
        acceptance_criteria: list[str] | None = None,
        business_rules: list[str] | None = None,
        assumptions: list[str] | None = None,
        dependencies: list[str] | None = None,
        risks: list[str] | None = None,
        priority: str | None = None,
        adopt_immediately: bool = False,
    ) -> UserStory:
        """人工新增 Story——不调用 LLM。"""
        ...

    def manual_edit(
        self,
        story_id: UUID,
        title: str,
        user_role: str,
        goal: str,
        business_value: str,
        *,
        expected_row_version: int,
        change_reason: str = "",
        adopt_immediately: bool = False,
        **field_overrides,
    ) -> UserStoryVersion:
        """人工编辑——基于当前 adopted version 或最新 candidate 创建新版本。"""
        ...

    # ── 版本比较 ──

    def compare_versions(
        self, story_id: UUID, version_a: int, version_b: int
    ) -> list[dict[str, object]]:
        """字段级 diff——两个版本的字段变化。

        Returns list[FieldDiff]:
            {"field_name": str, "old_value": ..., "new_value": ..., "change_type": str}
        """
        ...
```

**refine 流程**：

1. 验证 story 属于 session、非 discarded。
2. 加载 adopted version 或最新 candidate 作为源版本。
3. 如 merge：验证 related_story_ids 至少 2 条且属于同一 session。
4. SkillRun 执行。
5. 校验输出：
   - 修改单条：`new_candidate_version` 非空 → 创建候选版本（`change_source=ai_refinement`）。
   - split：`new_candidate_stories` 至少 2 条 → 创建新 Story（`change_source=split`、`source_story_ids=[原story_id]`），原 Story 保留。
   - merge：`new_candidate_stories` = 1 条 → 创建新 Story（`change_source=merge`、`source_story_ids=[ids...]`），原 Stories 保留。
6. 创建 source refs。
7. 不自动 adopt、不自动 discard 原 Story。

**manual_create 流程**：

1. 不调用 LLM。
2. 创建 UserStory（draft、`origin_batch_id=special_manual_batch` 或 NULL——使用 NULL，因为手动创建不属于任何 GenerationBatch）。
   - 实际：`origin_batch_id` 设为 NULL（手动创建不属于生成批次）。需调整 user_stories 表：`origin_batch_id` 从 NOT NULL 改为 NULL。Migration 0017 中 `origin_batch_id` 改为 `nullable=True`。
3. 创建 version 1（`change_source=user_created`；无 version_status 列；默认不 adopt）。
4. 如 `adopt_immediately=True`，同时 adopt。

**manual_edit 流程**：

1. 不调用 LLM。
2. 校验 expected_row_version。
3. 创建新 version（`change_source=user_edit`；无 version_status 列；默认不 adopt）。
4. 如 `adopt_immediately=True`，同时 adopt。
5. 原版本保留。

**compare_versions 流程**（字段级 diff）：

1. 加载 version_a 和 version_b。
2. 验证两者属于同一 story。
3. 比较以下字段：`title`、`user_role`、`goal`、`business_value`、`description`、`acceptance_criteria`、`business_rules`、`assumptions`、`dependencies`、`risks`。
4. 对于文本字段：`old_value == new_value` → `unchanged`；不同 → `changed`。
5. 对于数组字段：
   - 空 → 非空：`added` 项。
   - 非空 → 空：`removed` 项。
   - 元素级别按顺序比较（第 N 个元素是否相同），不引入 diff 库。
6. 返回包含所有字段的 diff 列表（含 unchanged）。

### 4.3 失败测试

```bash
cd "D:/开发/reqpilot-phase10b1"

uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_story_refinement_service.py -x -q
```

### 4.4 测试覆盖

`tests/integration/test_story_refinement_service.py`（使用 `db_session` + `FakeModelGateway`）：

- **refine（修改单条）**：创建新版本 + change_source=ai_refinement + 原版本保留 + 不自动 adopt
- **refine（split）**：创建 2+ 新 Story + split source + 原 Story 保留
- **refine（merge）**：创建 1 新 Story + merge source + 原 Stories 保留
- **refine**：不自动 adopt
- **refine**：不自动 discard
- **refine**：无效输出 → StoryRefinementOutputInvalidError
- **manual_create**：不调用 LLM + story + version 1 + change_source=user_created
- **manual_create** + adopt_immediately → story.adopted_version_id = version.id（在同一事务中）
- **manual_edit**：创建新 version + change_source=user_edit + 原版本保留
- **manual_edit** + wrong row_version → StoryVersionRowConflictError
- **compare_versions**：同一 story 两个版本 → field diffs
- **compare_versions**：不同 story → 拒绝
- **compare_versions**：数组字段 added/removed/changed
- **compare_versions**：文本字段 changed/unchanged

### 4.5 通过测试的命令

```bash
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_story_refinement_service.py -x -q
```

### 4.6 精确 git add

```bash
git add src/reqpilot/ai/skills/story_refinement_schemas.py
git add src/reqpilot/ai/skills/definitions.py
git add src/reqpilot/application/services/story_refinement_service.py
git add tests/integration/test_story_refinement_service.py
```

### 4.7 聚焦 commit message

```
feat: refine and compare user story versions
```

---

## Task 5：Explicit Adopt、Confirm/Discard 与项目绑定

### 5.1 Consumes

- Task 1～4 所有产物
- `src/reqpilot/application/services/brainstorm_session_service.py`（`bind_project` 方法）

### 5.2 Produces

#### 5.2.1 Story Lifecycle Service：`src/reqpilot/application/services/story_lifecycle_service.py`

```python
"""StoryLifecycleService——显式 adopt、confirm、discard 与项目绑定。"""

from __future__ import annotations

from collections.abc import Callable
from uuid import UUID

from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.domain.brainstorm.story_entity import UserStory, UserStoryVersion
from reqpilot.domain.brainstorm.story_state import (
    can_confirm,
    can_create_new_version,
    can_discard,
)
from reqpilot.domain.enums import StoryStatus
from reqpilot.domain.errors import (
    StoryAdoptedVersionRequiredError,
    StoryAlreadyConfirmedError,
    StoryDiscardedError,
    StoryNotFoundError,
    StoryVersionAlreadyAdoptedError,
    StoryVersionNotCandidateError,
    StoryVersionRowConflictError,
    StoryVersionWrongStoryError,
)


class StoryLifecycleService:
    """User Story 生命周期服务——adopt、confirm、discard。"""

    def __init__(self, uow_factory: Callable[[], UnitOfWork]) -> None:
        self._uow_factory = uow_factory

    def adopt_version(
        self,
        story_id: UUID,
        version_id: UUID,
        *,
        expected_row_version: int,
    ) -> UserStory:
        """显式采用版本——更新 UserStory.adopted_version_id。不修改 UserStoryVersion。"""
        with self._uow_factory() as uow:
            story = uow.user_stories.get_by_id(story_id)
            if story is None:
                raise StoryNotFoundError(f"UserStory {story_id} 不存在")
            if story.discarded_at is not None:
                raise StoryDiscardedError(f"UserStory {story_id} 已废弃")

            # 使用 get_version_for_story 一次完成 version 存在性 + story 归属校验
            version = uow.user_story_versions.get_version_for_story(story_id, version_id)
            if version is None:
                raise StoryVersionWrongStoryError(
                    f"Version {version_id} 不属于 Story {story_id} 或不存在"
                )

            # 已是当前 adopted version → 幂等 no-op（row_version 不变化）
            if story.adopted_version_id == version_id:
                uow.commit()
                return story

            # CAS：expected_row_version
            if story.row_version != expected_row_version:
                raise StoryVersionRowConflictError(
                    f"Story {story_id} row_version {story.row_version} != expected {expected_row_version}"
                )

            # 更新 story——仅修改 adopted_version_id 和 row_version
            # 不修改旧 adopted version（旧版本内容不变、不写 superseded）
            story.adopt_version(version_id)
            updated_story = uow.user_stories.update(story, expected_row_version=expected_row_version)

            uow.commit()
            return updated_story

    def confirm_story(self, story_id: UUID, *, expected_row_version: int) -> UserStory:
        """确认 Story——需要存在 adopted version。"""
        with self._uow_factory() as uow:
            story = uow.user_stories.get_by_id(story_id)
            if story is None:
                raise StoryNotFoundError(f"UserStory {story_id} 不存在")
            if story.adopted_version_id is None:
                raise StoryAdoptedVersionRequiredError(f"UserStory {story_id} 无 adopted version")
            if not can_confirm(story.status, has_adopted_version=True):
                raise StoryAlreadyConfirmedError(f"UserStory {story_id} 状态为 {story.status.value}，不可 confirm")
            if story.row_version != expected_row_version:
                raise StoryVersionRowConflictError(
                    f"Story {story_id} row_version {story.row_version} != expected {expected_row_version}"
                )

            story.confirm()
            updated = uow.user_stories.update(story, expected_row_version=expected_row_version)
            uow.commit()
            return updated

    def discard_story(self, story_id: UUID, *, expected_row_version: int) -> UserStory:
        """软废弃 Story——历史版本保留。"""
        with self._uow_factory() as uow:
            story = uow.user_stories.get_by_id(story_id)
            if story is None:
                raise StoryNotFoundError(f"UserStory {story_id} 不存在")
            if not can_discard(story.status):
                raise StoryDiscardedError(f"UserStory {story_id} 状态为 {story.status.value}，不可 discard")
            if story.row_version != expected_row_version:
                raise StoryVersionRowConflictError(
                    f"Story {story_id} row_version {story.row_version} != expected {expected_row_version}"
                )

            story.discard()
            updated = uow.user_stories.update(story, expected_row_version=expected_row_version)
            uow.commit()
            return updated
```

#### 5.2.2 Session bind_project 扩展

在 `BrainstormSessionService.bind_project` 中扩展：
- Session bind 成功后，在同一事务中调用 `uow.user_stories.update_project_id(session_id, project_id)` 同步该 session 下所有 `project_id IS NULL` 的 Story 的 project_id。
- 临时会话的 Story `project_id=NULL`。
- Session bind project 后，所有历史临时 Story 获得项目归属。
- Story 不能单独切换项目。
- API 不接受前端传入的 project_id 覆盖服务端归属。

修改 `BrainstormSessionService.bind_project`：

```python
def bind_project(self, session_id: UUID, project_id: UUID) -> BrainstormSession:
    """一次性绑定项目——同时更新该 session 下临时 Story 的项目归属。"""
    with self._uow_factory() as uow:
        project = uow.projects.get_by_id(project_id)
        if project is None or project.is_deleted:
            raise NotFoundError(f"Project {project_id} 不存在")

        session = uow.brainstorm_sessions.get_by_id_any(session_id)
        if session is None:
            raise SessionNotFoundError(f"BrainstormSession {session_id} 不存在")

        session.bind_project(project_id)
        updated = uow.brainstorm_sessions.update(session)

        # 同步 Story 项目归属
        uow.user_stories.update_project_id(session_id, project_id)

        uow.commit()
        return updated
```

### 5.3 失败测试

```bash
cd "D:/开发/reqpilot-phase10b1"

uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_story_lifecycle_service.py -x -q
```

### 5.4 测试覆盖

`tests/integration/test_story_lifecycle_service.py`（使用 `db_session`）：

- **adopt**：更新 story.adopted_version_id + row_version + 1 + 不修改 version
- **adopt**：旧 adopted version 内容保留、不写 superseded
- **adopt**：wrong-story version → StoryVersionWrongStoryError（通过 get_version_for_story 校验）
- **adopt**：重复采用同一 version（version.id == story.adopted_version_id）→ 幂等 no-op（row_version 不变）
- **adopt**：discarded story → StoryDiscardedError
- **adopt**：optimistic concurrency（row_version mismatch）→ StoryVersionRowConflictError
- **confirm**：draft + has adopted → confirmed
- **confirm**：no adopted version → StoryAdoptedVersionRequiredError
- **confirm**：already confirmed → StoryAlreadyConfirmedError
- **discard**：draft → discarded_at set + list_by_session 默认不返回
- **discard**：写操作拒绝（discarded story → adopt/confirm 失败）
- **discard**：history 仍可读
- **bind_project**：临时 session → bind → session Stories project_id 更新
- **bind_project**：Story 归属与 session 一致
- **bind_project**：跨项目 Story 访问拒绝

### 5.5 通过测试的命令

```bash
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_story_lifecycle_service.py -x -q
```

### 5.6 精确 git add

```bash
git add src/reqpilot/application/services/story_lifecycle_service.py
git add src/reqpilot/application/services/brainstorm_session_service.py
git add tests/integration/test_story_lifecycle_service.py
```

### 5.7 聚焦 commit message

```
feat: support explicit story version adoption
```

---

## Task 6：FastAPI 端点、契约文档与最终质量门

### 6.1 Consumes

- Task 1～5 所有产物
- `apps/api/schemas/brainstorm.py`（现有 schemas——追加 10B1-C schemas）
- `apps/api/dependencies.py`（现有依赖注入——追加 10B1-C factories）
- `apps/api/main.py`（router 注册）
- `apps/api/routers/brainstorm.py`（API router 风格参考）
- `tests/fakes/model_gateway.py`（FakeModelGateway）

### 6.2 Produces

#### 6.2.1 API Schemas（追加到 `apps/api/schemas/brainstorm.py`）

在现有 10B1-B schemas 末尾追加 `# Phase 10B1-C：User Story` 区块：

```python
# Phase 10B1-C：User Story

class GenerationReadinessResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    can_generate: bool
    readiness: str  # 'ready' | 'partial' | 'insufficient'
    confirmed_count: int
    ai_suggested_count: int
    needs_clarification_count: int
    unresolved_items: list[dict[str, object]] = Field(default_factory=list)
    requires_acknowledgement: bool
    blocking_reasons: list[str] = Field(default_factory=list)


class StoryGenerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    generation_kind: str  # 'initial' | 'regenerate_all' | 'regenerate_selected'
    request_id: UUID
    generation_intent_id: UUID
    user_acknowledgment: bool = False
    selected_story_ids: list[UUID] = Field(default_factory=list)


class GenerationBatchRead(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    session_id: UUID
    project_id: UUID | None
    skill_run_id: UUID
    batch_number: int
    generation_kind: str
    story_count: int
    status: str
    assumptions_acknowledged: bool
    created_at: datetime


class StoryVersionRead(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    story_id: UUID
    version_number: int
    title: str
    user_role: str
    goal: str
    business_value: str
    description: str
    acceptance_criteria: list[str] = Field(default_factory=list)
    business_rules: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    priority: str | None
    change_source: str
    change_reason: str
    source_batch_id: UUID | None
    source_skill_run_id: UUID | None
    source_story_ids: list[UUID] | None
    created_at: datetime
    # 以下为派生字段（不从数据库读取，由 response mapper 从 story.adopted_version_id 计算）
    is_adopted: bool
    is_candidate: bool


class StorySourceRefRead(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    story_version_id: UUID
    field_name: str
    source_type: str
    source_id: UUID
    source_version_id: UUID | None
    message_id: UUID | None
    conclusion_item_id: UUID | None
    conclusion_revision_id: UUID | None
    display_label: str
    locator: str | None
    is_inference: bool
    created_at: datetime


class UserStoryRead(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    session_id: UUID
    project_id: UUID | None
    origin_batch_id: UUID | None
    story_number: int
    status: str
    adopted_version_id: UUID | None
    row_version: int
    contains_assumptions: bool
    created_at: datetime
    updated_at: datetime
    discarded_at: datetime | None


class StoryRefineRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: str  # 'rewrite' | 'supplement' | 'change_role' | 'improve_ac' | 'split' | 'merge' | 'adjust'
    request_id: UUID
    generation_intent_id: UUID
    user_instruction: str = ""
    related_story_ids: list[UUID] = Field(default_factory=list)


class StoryManualCreateRequest(BaseModel):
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
    adopt_immediately: bool = False


class StoryManualEditRequest(BaseModel):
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
    expected_row_version: int
    change_reason: str = ""
    adopt_immediately: bool = False


class StoryConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_row_version: int


class StoryAdoptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_row_version: int


class FieldDiffRead(BaseModel):
    model_config = ConfigDict(extra="forbid")
    field_name: str
    old_value: object | None = None
    new_value: object | None = None
    change_type: str  # 'added' | 'removed' | 'changed' | 'unchanged'
    # 以下为派生字段（由 story.adopted_version_id 计算，不依赖版本持久化状态）
    left_is_adopted: bool
    right_is_adopted: bool


class StoryRefinementRead(BaseModel):
    """Refinement 操作结果——包含新版本或新 Story 信息。"""
    model_config = ConfigDict(extra="forbid")
    skill_run_id: UUID
    operation: str
    new_version: StoryVersionRead | None = None
    new_stories: list[UserStoryRead] = Field(default_factory=list)
    change_summary: str = ""
    warnings: list[str] = Field(default_factory=list)
```

#### 6.2.2 API Router（新建 `apps/api/routers/user_stories.py`）

```python
"""User Story API Router——Phase 10B1-C 生成、版本管理、adopt、refine。"""

from __future__ import annotations

from typing import Annotated, Any, cast
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

router = APIRouter(prefix="/brainstorm", tags=["user-stories"])

# ── Generation Readiness ──

@router.get(
    "/sessions/{session_id}/story-generation-readiness",
    response_model=GenerationReadinessResponse,
)
def get_generation_readiness(
    session_id: UUID,
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> GenerationReadinessResponse:
    ...

# ── Generation Batch ──

@router.post(
    "/sessions/{session_id}/stories/generate",
    response_model=GenerationBatchRead,
    status_code=201,
)
def generate_stories(
    session_id: UUID,
    body: StoryGenerateRequest,
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> GenerationBatchRead:
    ...

@router.get(
    "/sessions/{session_id}/batches",
    response_model=list[GenerationBatchRead],
)
def list_batches(
    session_id: UUID,
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> list[GenerationBatchRead]:
    ...

@router.get(
    "/sessions/{session_id}/batches/{batch_id}",
    response_model=GenerationBatchRead,
)
def get_batch(
    session_id: UUID,
    batch_id: UUID,
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> GenerationBatchRead:
    ...

# ── Story ──

@router.get(
    "/sessions/{session_id}/stories",
    response_model=list[UserStoryRead],
)
def list_stories(
    session_id: UUID,
    include_discarded: Annotated[bool, Depends(lambda: False)] = False,
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> list[UserStoryRead]:
    ...

@router.get(
    "/sessions/{session_id}/stories/{story_id}",
    response_model=UserStoryRead,
)
def get_story(
    session_id: UUID,
    story_id: UUID,
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> UserStoryRead:
    ...

@router.post(
    "/sessions/{session_id}/stories",
    response_model=UserStoryRead,
    status_code=201,
)
def manual_create_story(
    session_id: UUID,
    body: StoryManualCreateRequest,
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> UserStoryRead:
    ...

@router.post(
    "/sessions/{session_id}/stories/{story_id}/confirm",
    response_model=UserStoryRead,
)
def confirm_story(
    session_id: UUID,
    story_id: UUID,
    body: StoryConfirmRequest,
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> UserStoryRead:
    ...

@router.delete(
    "/sessions/{session_id}/stories/{story_id}",
    response_model=UserStoryRead,
)
def discard_story(
    session_id: UUID,
    story_id: UUID,
    body: StoryConfirmRequest,
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> UserStoryRead:
    ...

# ── Refinement ──

@router.post(
    "/sessions/{session_id}/stories/{story_id}/refine",
    response_model=StoryRefinementRead,
    status_code=201,
)
def refine_story(
    session_id: UUID,
    story_id: UUID,
    body: StoryRefineRequest,
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> StoryRefinementRead:
    ...

# ── Version ──

@router.get(
    "/sessions/{session_id}/stories/{story_id}/versions",
    response_model=list[StoryVersionRead],
)
def list_versions(
    session_id: UUID,
    story_id: UUID,
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> list[StoryVersionRead]:
    ...

@router.get(
    "/sessions/{session_id}/stories/{story_id}/versions/{version_id}",
    response_model=StoryVersionRead,
)
def get_version(
    session_id: UUID,
    story_id: UUID,
    version_id: UUID,
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> StoryVersionRead:
    ...

@router.post(
    "/sessions/{session_id}/stories/{story_id}/versions/{version_id}/adopt",
    response_model=UserStoryRead,
)
def adopt_version(
    session_id: UUID,
    story_id: UUID,
    version_id: UUID,
    body: StoryAdoptRequest,
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> UserStoryRead:
    ...

@router.get(
    "/sessions/{session_id}/stories/{story_id}/versions/compare",
    response_model=list[FieldDiffRead],
)
def compare_versions(
    session_id: UUID,
    story_id: UUID,
    version_a: Annotated[int, Depends(lambda v: int(v))],
    version_b: Annotated[int, Depends(lambda v: int(v))],
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> list[FieldDiffRead]:
    ...

@router.patch(
    "/sessions/{session_id}/stories/{story_id}",
    response_model=StoryVersionRead,
)
def manual_edit_story(
    session_id: UUID,
    story_id: UUID,
    body: StoryManualEditRequest,
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> StoryVersionRead:
    ...

# ── Source Refs ──

@router.get(
    "/sessions/{session_id}/stories/{story_id}/versions/{version_id}/source-refs",
    response_model=list[StorySourceRefRead],
)
def list_source_refs(
    session_id: UUID,
    story_id: UUID,
    version_id: UUID,
    uow_factory: Annotated[Any, Depends(get_uow_factory)] = None,
) -> list[StorySourceRefRead]:
    ...
```

API 路径前缀为 `/brainstorm`，与现有 brainstorm router 共用前缀。新路由文件独立。

全部端点错误处理：
- `StoryNotFoundError` → 404
- `StoryBatchNotFoundError` → 404
- `StoryVersionNotFoundError` → 404
- `StoryGenerationNotReadyError` → 422
- `StoryGenerationAcknowledgementRequiredError` → 422
- `StoryGenerationOutputInvalidError` → 422
- `StoryGenerationEmptyResultError` → 422
- `StoryRefinementOutputInvalidError` → 422
- `StorySplitInvalidError` → 422
- `StoryMergeRequiresMultipleStoriesError` → 422
- `StoryDiscardedError` → 409
- `StoryAlreadyConfirmedError` → 409
- `StoryAdoptedVersionRequiredError` → 409
- `StoryVersionNotCandidateError` → 409
- `StoryVersionAlreadyAdoptedError` → 409
- `StoryVersionRowConflictError` → 409
- `StoryVersionWrongStoryError` → 409
- `StoryProjectMismatchError` → 403
- `StorySessionMismatchError` → 403
- `SessionNotFoundError` → 404
- `SkillRunAlreadyActiveError` → 409
- `StaleSkillResultError` → 409
- `RequestIdPayloadConflictError` → 409

所有 response 使用明确的 Pydantic model，不返回 generic dict。

#### 6.2.3 Dependencies（追加到 `apps/api/dependencies.py`）

```python
# Phase 10B1-C：User Story Services


def get_story_generation_service(
    uow_factory: Annotated[Callable[[], UnitOfWork], Depends(get_uow_factory)],
) -> Any:
    """构造 StoryGenerationService——10B1-C 生成准备度和 batch 生成。"""
    from reqpilot.ai.skills.executor import SkillExecutor
    from reqpilot.ai.skills.registry import create_default_registry
    from reqpilot.application.services.story_generation_service import StoryGenerationService
    from tests.fakes.model_gateway import FakeModelGateway

    from reqpilot.ai.skills.story_generation_schemas import StoryGenerationOutput

    registry = create_default_registry()
    fake_output = StoryGenerationOutput(
        batch_summary="fake batch",
        stories=[
            {
                "title": "Fake Story",
                "user_role": "测试用户",
                "goal": "测试目标",
                "business_value": "测试价值",
                "description": "测试描述",
                "acceptance_criteria": ["验收标准 1"],
                "business_rules": [],
                "assumptions": [],
                "dependencies": [],
                "risks": [],
                "source_refs": [],
            }
        ],
        assumptions=[],
        warnings=[],
        model_provider="fake",
        model_name="stub",
    )
    gateway = FakeModelGateway(result=fake_output)
    executor = SkillExecutor(registry, gateway)
    return StoryGenerationService(uow_factory, executor)


def get_story_refinement_service(
    uow_factory: Annotated[Callable[[], UnitOfWork], Depends(get_uow_factory)],
) -> Any:
    """构造 StoryRefinementService——10B1-C AI 调整、人工编辑、版本比较。"""
    from reqpilot.ai.skills.executor import SkillExecutor
    from reqpilot.ai.skills.registry import create_default_registry
    from reqpilot.application.services.skill_run_service import SkillRunService
    from reqpilot.application.services.story_refinement_service import StoryRefinementService
    from tests.fakes.model_gateway import FakeModelGateway

    from reqpilot.ai.skills.story_refinement_schemas import StoryRefinementOutput

    registry = create_default_registry()
    fake_output = StoryRefinementOutput(
        new_candidate_version={
            "title": "Fake Refined",
            "user_role": "测试用户",
            "goal": "测试目标",
            "business_value": "测试价值",
            "description": "调整后描述",
            "acceptance_criteria": ["验收标准 1"],
            "business_rules": [],
            "assumptions": [],
            "dependencies": [],
            "risks": [],
            "change_summary": "fake refinement",
            "source_refs": [],
        },
        change_summary="fake refinement",
        assumptions=[],
        warnings=[],
        model_provider="fake",
        model_name="stub",
    )
    gateway = FakeModelGateway(result=fake_output)
    executor = SkillExecutor(registry, gateway)
    skill_run_service = SkillRunService(uow_factory, executor)
    return StoryRefinementService(uow_factory, executor, skill_run_service)


def get_story_lifecycle_service(
    uow_factory: Annotated[Callable[[], UnitOfWork], Depends(get_uow_factory)],
) -> Any:
    """构造 StoryLifecycleService——10B1-C adopt、confirm、discard。"""
    from reqpilot.application.services.story_lifecycle_service import StoryLifecycleService

    return StoryLifecycleService(uow_factory)
```

#### 6.2.4 main.py 注册

在 `apps/api/main.py` 中追加：

```python
from apps.api.routers.user_stories import router as user_stories_router
app.include_router(user_stories_router)
```

### 6.3 失败测试

```bash
cd "D:/开发/reqpilot-phase10b1"

uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_user_story_api.py -x -q
```

### 6.4 测试覆盖

`tests/integration/test_user_story_api.py`（使用 `TestClient` + 真实 PostgreSQL + FakeModelGateway）：

- `GET /brainstorm/sessions/{id}/story-generation-readiness` → 200 + readiness data
- `POST /brainstorm/sessions/{id}/stories/generate` → 201 + GenerationBatch
- `GET /brainstorm/sessions/{id}/batches` → 200 + list
- `GET /brainstorm/sessions/{id}/batches/{bid}` → 200
- `GET /brainstorm/sessions/{id}/stories` → 200 + list
- `GET /brainstorm/sessions/{id}/stories/{sid}` → 200
- `POST /brainstorm/sessions/{id}/stories` → 201（manual create）
- `POST /brainstorm/sessions/{id}/stories/{sid}/confirm` → 200
- `DELETE /brainstorm/sessions/{id}/stories/{sid}` → 200（discard）
- `POST /brainstorm/sessions/{id}/stories/{sid}/refine` → 201
- `GET /brainstorm/sessions/{id}/stories/{sid}/versions` → 200
- `GET /brainstorm/sessions/{id}/stories/{sid}/versions/{vid}` → 200 + is_adopted/is_candidate 派生字段
- `POST /brainstorm/sessions/{id}/stories/{sid}/versions/{vid}/adopt` → 200
- `GET /brainstorm/sessions/{id}/stories/{sid}/versions/compare` → 200 + field diffs
- `PATCH /brainstorm/sessions/{id}/stories/{sid}` → 200（manual edit）
- `GET /brainstorm/sessions/{id}/stories/{sid}/versions/{vid}/source-refs` → 200

错误情况：
- 不存在 session → 404
- 不存在 story → 404
- 不存在 version → 404
- wrong row_version → 409
- discarded story write → 409
- cross-project access → 403
- 临时 session 生成 → 201（project_id=NULL）
- 10B1-B brainstorm API smoke
- Phase 10A WorkOrder API smoke

### 6.5 通过测试的命令

```bash
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_user_story_api.py -x -q
```

### 6.6 精确 git add

```bash
git add apps/api/schemas/brainstorm.py
git add apps/api/routers/user_stories.py
git add apps/api/dependencies.py
git add apps/api/main.py
git add tests/integration/test_user_story_api.py
```

### 6.7 聚焦 commit message

```
feat: expose user story generation APIs
```

---

## 10B1-C Final Quality Gate

Task 6 完成后执行一次最终质量门（仅在 10B1-C 封板时执行一次）：

```bash
cd "D:/开发/reqpilot-phase10b1"

# 1. Alembic single-head
uv run --locked --default-index https://pypi.org/simple python -m alembic heads
# Expected: single head = 0017

# 2. Alembic current
uv run --locked --default-index https://pypi.org/simple python -m alembic current
# Expected: 0017 (head)

# 3. 0016 → 0017 upgrade
uv run --locked --default-index https://pypi.org/simple python -m alembic upgrade head

# 4. Ruff Check
uv run --locked --default-index https://pypi.org/simple ruff check .

# 5. Ruff Format Check
uv run --locked --default-index https://pypi.org/simple ruff format --check .

# 6. 10B1-C 新增测试集合
uv run --locked --default-index https://pypi.org/simple python -m pytest \
  tests/unit/domain/brainstorm/test_story_entity.py \
  tests/unit/domain/brainstorm/test_story_state.py \
  tests/integration/test_generation_batch_repository.py \
  tests/integration/test_user_story_repository.py \
  tests/integration/test_user_story_version_repository.py \
  tests/integration/test_user_story_source_ref_repository.py \
  tests/integration/test_story_generation_service.py \
  tests/integration/test_story_refinement_service.py \
  tests/integration/test_story_lifecycle_service.py \
  tests/integration/test_user_story_api.py \
  -x -q

# 7. 10B1-A/B 相关回归
uv run --locked --default-index https://pypi.org/simple python -m pytest \
  tests/integration/test_brainstorm_api.py \
  tests/integration/test_brainstorm_conclusion_api.py \
  tests/integration/test_brainstorm_turn_service.py \
  tests/integration/test_conclusion_service.py \
  -x -q

# 8. 全量非 real_model pytest
uv run --locked --default-index https://pypi.org/simple python -m pytest \
  -k "not real_model" \
  --deselect="tests/external/" \
  -x -q

# 9. mypy（新增和修改的 Python 文件）
uv run --locked --default-index https://pypi.org/simple mypy \
  src/reqpilot/domain/enums.py \
  src/reqpilot/domain/errors.py \
  src/reqpilot/domain/brainstorm/story_entity.py \
  src/reqpilot/domain/brainstorm/story_repository.py \
  src/reqpilot/domain/brainstorm/story_state.py \
  src/reqpilot/ai/skills/story_generation_schemas.py \
  src/reqpilot/ai/skills/story_refinement_schemas.py \
  src/reqpilot/ai/skills/definitions.py \
  src/reqpilot/infrastructure/database/models/generation_batch.py \
  src/reqpilot/infrastructure/database/models/user_story.py \
  src/reqpilot/infrastructure/database/models/user_story_version.py \
  src/reqpilot/infrastructure/database/models/user_story_source_ref.py \
  src/reqpilot/infrastructure/database/models/__init__.py \
  src/reqpilot/infrastructure/database/repositories/generation_batch_repository.py \
  src/reqpilot/infrastructure/database/repositories/user_story_repository.py \
  src/reqpilot/infrastructure/database/repositories/user_story_version_repository.py \
  src/reqpilot/infrastructure/database/repositories/user_story_source_ref_repository.py \
  src/reqpilot/infrastructure/database/unit_of_work.py \
  src/reqpilot/application/ports/unit_of_work.py \
  src/reqpilot/application/services/story_generation_service.py \
  src/reqpilot/application/services/story_refinement_service.py \
  src/reqpilot/application/services/story_lifecycle_service.py \
  src/reqpilot/application/services/brainstorm_session_service.py \
  apps/api/schemas/brainstorm.py \
  apps/api/routers/user_stories.py \
  apps/api/dependencies.py \
  apps/api/main.py

# mypy 必须 exit code 0——新增代码不允许引入新错误

# 10. FastAPI / OpenAPI smoke
uv run --locked --default-index https://pypi.org/simple python -c "
from apps.api.main import app
routes = sorted(route.path for route in app.routes if hasattr(route, 'path'))
story_routes = [r for r in routes if 'story' in r.lower()]
print('User Story routes:', story_routes)
assert any('stories' in r for r in story_routes)
assert any('batches' in r for r in story_routes)
assert any('adopt' in r for r in story_routes)
assert any('compare' in r for r in story_routes)
print('OK: 10B1-C routes registered')
"

# 11. 10B1-B brainstorm API smoke
uv run --locked --default-index https://pypi.org/simple python -m pytest \
  tests/integration/test_brainstorm_api.py -x -q

# 12. Phase 10A WorkOrder smoke
uv run --locked --default-index https://pypi.org/simple python -c "
from apps.api.main import app
routes = sorted(route.path for route in app.routes if hasattr(route, 'path'))
work_order_routes = [r for r in routes if 'work-order' in r.lower()]
assert any('work-order' in r for r in work_order_routes)
print('OK: Phase 10A WorkOrder routes intact')
"

# 13. uv.lock 无变化
git diff -- uv.lock
# Expected: no output
```

---

## 最小可演示闭环

实施完成后通过 API 或直接测试证明：

1. 创建或使用一个 BrainstormSession；
2. 存在足够的结构化结论；
3. 查询生成准备度（`story-generation-readiness`）；
4. 用户显式确认未解决项（acknowledgment）；
5. 调用 `user_story_generation`；
6. 成功创建 GenerationBatch；
7. 创建多条 User Story；
8. 每条 Story 有 version 1，adopted_version_id=NULL；
9. 查看 Story 和版本；
10. 用户显式采用版本（adopt）；
11. 用户确认 Story（confirm）；
12. 人工编辑创建新版本，旧版本不变（manual_edit）；
13. AI refinement 创建新版本，旧版本不变（refine）；
14. 旧 adopted version 保留且内容不变（不写 superseded）；
15. 比较两个版本的字段差异（compare）；
16. regenerate all 创建新 batch + 新 Stories + 旧 batch 保留；
17. selected regenerate 不影响未选 Story；
18. split 保留原 Story + 创建新 Stories；
19. merge 保留原 Stories + 创建新 Story；
20. discard Story 后历史仍可查看；
21. 临时 Session 可以生成临时 Story（project_id=NULL）；
22. Session 绑定项目后 Story 归属正确；
23. 跨项目 Story 访问被拒绝；
24. 10B1-B brainstorm API 正常；
25. Phase 10A WorkOrder API 正常。

---

## Commit Summary

| # | Commit Message | Files Changed |
|---|---------------|---------------|
| 1 | `feat: add user story generation and version schema` | Migration 0017 + enums + errors + 4 ORM models + models/__init__ + metadata test |
| 2 | `feat: persist versioned user stories` | 3 domain entities + 1 state + 4 repository protocols + 4 repository implementations + UoW + UoW Protocol + unit tests + integration tests |
| 3 | `feat: generate user story batches from brainstorm conclusions` | story_generation_schemas + definitions update + generation service + integration tests |
| 4 | `feat: refine and compare user story versions` | story_refinement_schemas + definitions update + refinement service + integration tests |
| 5 | `feat: support explicit story version adoption` | lifecycle service + brainstorm_session_service extend + integration tests |
| 6 | `feat: expose user story generation APIs` | API schemas + user_stories router + dependencies + main.py + API integration tests + quality gate |

6 个 task，6 个聚焦 commit。

---

## 文档自检

- [x] 与已批准设计 `2026-07-31-phase-10b1-ai-requirement-assistant-design.md` v1.1 逐项核对
- [x] 只覆盖 10B1-C
- [x] 不包含导出
- [x] 不包含 WorkOrder relation
- [x] 不包含 WorkOrder snapshot
- [x] 不包含 React
- [x] 只规划四张新表（generation_batches、user_stories、user_story_versions、user_story_source_refs）
- [x] Migration 基于 0016（down_revision='0016'）
- [x] User Story 必须显式生成（用户点击按钮）
- [x] 软门槛规则完整（readiness check + acknowledgment）
- [x] 无效输出不创建空 batch（StoryGenerationEmptyResultError）
- [x] 重新生成不覆盖旧 batch（regenerate_all 创建新 batch + 旧 batch 保留）
- [x] AI 调整不覆盖旧版本（创建 candidate 新版本）
- [x] 人工编辑创建新版本（manual_edit creates new version）
- [x] 版本采用必须显式（adopt_version API）
- [x] 未采用版本不能进入正式动作（StoryAdoptedVersionRequiredError）
- [x] 版本不持久化采用状态（version 没有 status 列，采用由 Story.adopted_version_id 派生）
- [x] confirmed 与 adopted 不混淆（confirm requires adopted_version，adopt 不自动 confirm，confirmed Story 可继续创建新版本）
- [x] adopted_version 循环 FK 方案明确（Migration 分 5 步 + use_alter=True；ORM __table_args__ 声明同一 FK；Migration 与 ORM metadata 一致）
- [x] split / merge 保留原 Story（原 Story 不自动 discard）
- [x] source refs 属于具体版本和字段（UserStorySourceRef → UserStoryVersion + field_name CHECK）
- [x] 临时 Session 规则明确（project_id=NULL，可生成临时 Story）
- [x] Session bind 后 Story 归属明确（同一事务中 update_project_id）
- [x] project isolation 服务端强制（repository list queries 包含 project_id 过滤）
- [x] request_id 幂等明确（SkillRunService 和 GenerationBatchRepository.find_by_request_id）
- [x] generation_intent stale rejection 明确（SkillRunService.find_newer_intent）
- [x] 事务失败不产生半成品（整批事务）
- [x] user_story_generation 契约完整（StoryGenerationInput/Output schemas）
- [x] user_story_refinement 契约完整（StoryRefinementInput/Output schemas）
- [x] 所有文件路径来自真实仓库
- [x] 所有函数和类型前后一致
- [x] 每个 Task 有 Consumes / Produces
- [x] 每个测试有精确命令
- [x] 每个实现步骤有具体代码或接口
- [x] 每个 Task 有精确 git add
- [x] 没有 git add .
- [x] 新增和修改文件 mypy 要求为 0
- [x] 全量测试只在最终质量门一次
- [x] 没有真实模型（全部使用 FakeModelGateway）
- [x] 没有依赖升级
- [x] 没有 uv.lock 修改
- [x] 没有 TBD
- [x] 没有 TODO
- [x] 没有占位符
- [x] 没有「适当处理」「类似前面」等模糊语言
- [x] UserStoryVersion 完全不可变（content/change_source 不执行 UPDATE）
- [x] adopted_version_id 是唯一持久化采用事实源
- [x] API is_adopted/is_candidate 为派生字段（由 response mapper 从 story.adopted_version_id 计算）
- [x] Adopt 不修改 UserStoryVersion（仅更新 UserStory.adopted_version_id + row_version）
- [x] ORM 声明 adopted_version_id ForeignKey（Migration 与 ORM metadata 一致）
- [x] wrong-story adopt 被服务层阻断（get_version_for_story + StoryVersionWrongStoryError）
- [x] 旧 adopted version 不写 superseded（旧版本内容不变）
- [x] 所有新版本默认不自动 adopt（adopted_version_id 初始 NULL）
- [x] 任何内容变化都创建新版本（不执行 UPDATE 现有版本）
- [x] confirmed Story 可以继续产生新的未采用版本
- [x] 没有 version_status 列、CHECK constraint 或 persisted 采用状态
- [x] 没有 superseded/mark_adopted/mark_superseded/reject 等版本状态变更操作
- [x] Task 数量为 6
- [x] 计划可由不了解项目上下文的工程师执行
