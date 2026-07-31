# Phase 10B1-B Brainstorm Conclusions Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在 10B1-A Foundation 上实现每轮强制经过 requirement_brainstorm Skill 的消息处理、自然语言回复、结构化结论增量、字段级确认和受控上下文选择，同时保持 AI 助手独立于 Phase 10A 主流程。

**Architecture:** PostgreSQL 继续作为唯一事实源；新增会话上下文选择、结构化结论条目和结论修订实体。每轮消息通过现有 SkillRun 与 Model Gateway 执行，聊天回复与结构化增量独立校验和持久化，只有完整 Schema 校验通过后才原子更新结构化结论。

**Tech Stack:** Python 3.12、FastAPI、SQLAlchemy、Alembic、Pydantic、PostgreSQL、现有 Model Gateway、现有 SkillRun orchestration、pytest、Ruff。

---

## Global Constraints

- 仅实现 10B1-B；
- PostgreSQL 是唯一事实源；
- AI 助手是辅助流程；
- 不修改 Phase 10A WorkOrder 主流程；
- 每轮用户消息必须经过 requirement_brainstorm Skill；
- Skill 只能通过 Model Gateway；
- 不允许绕过 Skill 调用通用 LLM；
- 模型 provider 和 model name 由服务端配置；
- 测试使用 fake/stub；
- 不调用真实模型；
- 对话回复与结构化结论独立保存；
- 结构化结论完整校验后原子更新；
- 已确认结论不得被 AI 静默覆盖；
- 临时会话不得读取项目资产；
- 项目会话只能读取受控选择且有权限的资料；
- 不实现 User Story；
- 不实现 GenerationBatch；
- 不实现 Story Version；
- 不实现导出；
- 不实现 WorkOrder 快照；
- 不实现 React UI；
- 不升级依赖；
- 不修改 uv.lock；
- 不治理历史 mypy 基线；
- 严禁过度测试。

---

## File Map

基于仓库实际结构（`src/reqpilot/`）。

### New Files（Create）

```
# Migration
alembic/versions/0016_add_session_context_selection_conclusion_tables.py

# Domain entities
src/reqpilot/domain/brainstorm/conclusion_entity.py
src/reqpilot/domain/brainstorm/conclusion_repository.py
src/reqpilot/domain/brainstorm/conclusion_state.py
src/reqpilot/domain/brainstorm/source_ref_schemas.py
src/reqpilot/domain/brainstorm/context_entity.py
src/reqpilot/domain/brainstorm/context_repository.py

# ORM models
src/reqpilot/infrastructure/database/models/session_context_selection.py
src/reqpilot/infrastructure/database/models/structured_conclusion_item.py
src/reqpilot/infrastructure/database/models/structured_conclusion_revision.py

# Repository implementations
src/reqpilot/infrastructure/database/repositories/session_context_selection_repository.py
src/reqpilot/infrastructure/database/repositories/conclusion_item_repository.py
src/reqpilot/infrastructure/database/repositories/conclusion_revision_repository.py

# AI Skill schemas（扩展）
src/reqpilot/ai/skills/brainstorm_schemas.py

# Application services
src/reqpilot/application/services/brainstorm_turn_service.py
src/reqpilot/application/services/conclusion_service.py
src/reqpilot/application/services/context_service.py

# Tests
tests/unit/domain/brainstorm/test_conclusion_entity.py
tests/unit/domain/brainstorm/test_conclusion_state.py
tests/integration/test_conclusion_item_repository.py
tests/integration/test_conclusion_revision_repository.py
tests/integration/test_session_context_selection_repository.py
tests/integration/test_conclusion_service.py
tests/integration/test_brainstorm_turn_service.py
tests/integration/test_context_service.py
tests/integration/test_brainstorm_conclusion_api.py
```

### Existing Files Modified（Modify）

```
src/reqpilot/domain/enums.py                                                  — append 10B1-B enums
src/reqpilot/domain/errors.py                                                 — append 10B1-B error classes
src/reqpilot/ai/skills/definitions.py                                         — expand requirement_brainstorm schemas
src/reqpilot/infrastructure/database/unit_of_work.py                          — add 3 repository properties
apps/api/schemas/brainstorm.py                                                — append 10B1-B schemas
apps/api/routers/brainstorm.py                                                — append 10B1-B endpoints
apps/api/dependencies.py                                                      — append 10B1-B dependencies
```

---

## Task 1：Migration 0016、枚举与 SQLAlchemy 模型

### 1.1 Consumes

- `alembic/versions/0015_add_brainstorm_session_message_skill_run.py`（当前 head）
- `src/reqpilot/domain/enums.py`（现有 StrEnum 模式，含 10B1-A 枚举）
- `src/reqpilot/domain/errors.py`（现有错误基类和 10B1-A 错误类）
- `src/reqpilot/infrastructure/database/models/brainstorm_session.py`（ORM 风格参考）
- `src/reqpilot/infrastructure/database/models/base.py`（Base）

### 1.2 Produces

#### 1.2.1 Enums（追加到 `src/reqpilot/domain/enums.py`）

在现有 `# Phase 10B1：AI 需求助手枚举` 区块末尾追加：

```python
# Phase 10B1-B：结构化结论与上下文枚举

class ConclusionCategory(StrEnum):
    """结构化结论维度。"""
    USER_ROLE = "user_role"
    USER_GOAL = "user_goal"
    BUSINESS_VALUE = "business_value"
    SCENARIO = "scenario"
    IN_SCOPE = "in_scope"
    OUT_OF_SCOPE = "out_of_scope"
    BUSINESS_RULE = "business_rule"
    EXCEPTION_PATH = "exception_path"
    CONSTRAINT = "constraint"
    DEPENDENCY = "dependency"
    RISK = "risk"
    ASSUMPTION = "assumption"
    CLARIFICATION_QUESTION = "clarification_question"
    DISCUSSION_CONCLUSION = "discussion_conclusion"
    STORY_READINESS = "story_readiness"


class ConclusionItemStatus(StrEnum):
    """结构化结论条目状态。"""
    CONFIRMED = "confirmed"
    AI_SUGGESTED = "ai_suggested"
    NEEDS_CLARIFICATION = "needs_clarification"


class ConclusionRevisionStatus(StrEnum):
    """结构化结论修订状态——proposed 待采纳、adopted 已采纳、rejected 已拒绝。"""
    PROPOSED = "proposed"
    ADOPTED = "adopted"
    REJECTED = "rejected"


class StructuredUpdateStatus(StrEnum):
    """一轮结构化增量应用结果。"""
    PENDING = "pending"
    APPLIED = "applied"
    FAILED = "failed"
    SKIPPED = "skipped"


class ConclusionDeltaAction(StrEnum):
    """单条结论增量操作类型。"""
    ADD = "add"
    PROPOSE_UPDATE = "propose_update"
    PROPOSE_DELETE = "propose_delete"
    MARK_CLARIFICATION = "mark_clarification"
    RESOLVE_CLARIFICATION = "resolve_clarification"
    NO_CHANGE = "no_change"


class ChangeSource(StrEnum):
    """结论修订来源。"""
    AI_EXTRACTION = "ai_extraction"
    USER_EDIT = "user_edit"
    USER_CONFIRMATION = "user_confirmation"
    USER_DISCARD = "user_discard"
    CLARIFICATION_RESOLUTION = "clarification_resolution"
    RETRY_EXTRACTION = "retry_extraction"


class ContextResourceType(StrEnum):
    """上下文资源类型。"""
    PROJECT_DOCUMENT = "project_document"
    REQUIREMENT_VERSION = "requirement_version"


class ContextSelectionStatus(StrEnum):
    """上下文选择状态。"""
    ACTIVE = "active"
    REMOVED = "removed"


class SourceRefType(StrEnum):
    """来源引用类型。"""
    USER_MESSAGE = "user_message"
    PROJECT_DOCUMENT = "project_document"
    REQUIREMENT_VERSION = "requirement_version"
    AI_INFERENCE = "ai_inference"
```

#### 1.2.2 Domain Errors（追加到 `src/reqpilot/domain/errors.py`）

在现有 `# Phase 10B1：AI 需求助手错误` 区块末尾追加：

```python
# Phase 10B1-B：结构化结论与上下文错误

class TemporarySessionContextForbiddenError(BrainstormError):
    """临时会话禁止添加项目上下文。"""


class ContextResourceNotFoundError(BrainstormError):
    """上下文资源不存在或无权访问。"""


class ContextResourceProjectMismatchError(BrainstormError):
    """上下文资源不属于会话绑定项目。"""


class ContextAlreadySelectedError(BrainstormError):
    """同一资源已被选择为默认上下文。"""


class ContextNotSelectedError(BrainstormError):
    """尝试移除未选择的上下文资源。"""


class StructuredOutputInvalidError(BrainstormError):
    """模型输出的结构化增量 Schema 或业务规则校验失败。"""


class StructuredRetryNotAllowedError(BrainstormError):
    """当前状态不允许结构化整理重试。"""


class ConclusionNotFoundError(BrainstormError):
    """结构化结论条目不存在。"""


class ConclusionRevisionNotFoundError(BrainstormError):
    """结论修订记录不存在。"""


class ConfirmedConclusionOverwriteForbiddenError(BrainstormError):
    """AI 不能直接覆盖已确认结论。"""


class ConclusionRowVersionConflictError(BrainstormError):
    """乐观锁冲突——并发修改检测到 row_version 不匹配。"""


class RevisionAlreadyResolvedError(BrainstormError):
    """修订记录已被采纳或拒绝，不可重复操作。"""


class MessageRequestIdConflictError(BrainstormError):
    """相同 request_id 但消息负载指纹不同。"""
```

#### 1.2.3 Migration `alembic/versions/0016_add_session_context_selection_conclusion_tables.py`

`down_revision = '0015'`。三张表。

**session_context_selections**

| Column | Type | Constraints |
|--------|------|------------|
| id | UUID | PK |
| session_id | UUID | NOT NULL，FK → brainstorm_sessions.id |
| project_id | UUID | NOT NULL |
| resource_type | VARCHAR(32) | NOT NULL，CHECK IN ('project_document','requirement_version') |
| resource_id | UUID | NOT NULL |
| resource_version_id | UUID | NULL（RequirementVersion 场景非空） |
| display_label | VARCHAR(300) | NOT NULL，DEFAULT '' |
| status | VARCHAR(16) | NOT NULL，CHECK IN ('active','removed')，DEFAULT 'active' |
| created_at | TIMESTAMPTZ | NOT NULL，server_default=func.current_timestamp() |
| removed_at | TIMESTAMPTZ | NULL |
| created_by | UUID | NULL |

约束：
- `sccs_resource_type_check`：CHECK resource_type
- `sccs_status_check`：CHECK status
- `sccs_session_id_fkey`：FK → brainstorm_sessions.id
- `sccs_project_id_fkey`：FK → projects.id
- `sccs_session_resource_unique`：Partial unique index——`CREATE UNIQUE INDEX ON session_context_selections (session_id, resource_type, resource_id) WHERE status = 'active'`
- `sccs_session_id_idx`：Index on session_id

说明：
- `display_label` 是资源展示名称的快照（如文档标题），避免每次查询都 join 资源表。
- `resource_version_id`：文档场景可为 NULL（当前未实现版本选择时）；RequirementVersion 场景必须非空（app 层校验）。
- 临时会话的 `project_id=None` 不允许创建记录（service 层硬阻断）。
- 重复添加已 active 的同资源：幂等返回已有记录。
- 添加已 removed 的同资源：将 status 切回 active，更新 display_label 和 removed_at=NULL。
- 移除：设置 status='removed' + removed_at=now()，不物理删除。

**structured_conclusion_items**

| Column | Type | Constraints |
|--------|------|------------|
| id | UUID | PK |
| session_id | UUID | NOT NULL，FK → brainstorm_sessions.id |
| category | VARCHAR(32) | NOT NULL，CHECK（15 dimension values） |
| content | TEXT | NOT NULL |
| status | VARCHAR(32) | NOT NULL，CHECK IN ('confirmed','ai_suggested','needs_clarification')，DEFAULT 'ai_suggested' |
| source_refs | JSONB | NOT NULL，DEFAULT '[]' |
| assumptions_marker | BOOLEAN | NOT NULL，DEFAULT false |
| current_revision_number | INTEGER | NOT NULL，DEFAULT 0 |
| row_version | INTEGER | NOT NULL，DEFAULT 0 |
| sort_order | INTEGER | NOT NULL，DEFAULT 0 |
| created_at | TIMESTAMPTZ | NOT NULL，server_default=func.current_timestamp() |
| updated_at | TIMESTAMPTZ | NOT NULL，server_default=func.current_timestamp() |
| discarded_at | TIMESTAMPTZ | NULL |

约束：
- `scci_category_check`：CHECK category IN (...)
- `scci_status_check`：CHECK status
- `scci_session_id_fkey`：FK → brainstorm_sessions.id
- `scci_session_id_idx`：Index on session_id
- `scci_category_idx`：Index on category
- `scci_row_version_idx`：Index on (id, row_version)——辅助乐观锁查询

说明：
- 不使用 `discarded` status Enum——废弃通过 `discarded_at IS NOT NULL` 表达；status 保持原值。API 列表默认过滤 `discarded_at IS NULL`。
- `current_revision_number = 0` 表示尚未创建任何 revision（初始化状态，首次 AI 建议写入时创建 revision 1）。
- `row_version`：每次更新递增，用于 optimistic concurrency。前端/API 传入预期的 `row_version`，不匹配时返回 409。
- `source_refs` 使用 JSONB，存储 `SourceRef[]` 数组。Pydantic 校验在 domain/service 层执行，数据库层不做 JSON schema 约束。不得将完整文档内容写入此字段。
- `assumptions_marker`：AI 标记此项为推断/假设，不等于 `needs_clarification`——后者是待用户确认，前者是 AI 已明确标记为假设。
- 每个 `(session_id, category)` 允许多条记录。列表排序默认 `sort_order ASC, created_at ASC`。
- 已确认（confirmed）条目：AI 产生的 `propose_update` / `propose_delete` 只能写入 Revision 表，不能直接修改 current item。

**structured_conclusion_revisions**

| Column | Type | Constraints |
|--------|------|------------|
| id | UUID | PK |
| item_id | UUID | NOT NULL，FK → structured_conclusion_items.id |
| revision_number | INTEGER | NOT NULL |
| previous_revision_id | UUID | NULL（首个 revision 为 NULL） |
| content_snapshot | TEXT | NOT NULL |
| status_snapshot | VARCHAR(32) | NOT NULL |
| source_refs_snapshot | JSONB | NOT NULL，DEFAULT '[]' |
| change_source | VARCHAR(32) | NOT NULL，CHECK（see ChangeSource enum） |
| change_reason | TEXT | NOT NULL，DEFAULT '' |
| resolution_status | VARCHAR(16) | NOT NULL，CHECK IN ('proposed','adopted','rejected')，DEFAULT 'proposed' |
| proposed_by | VARCHAR(16) | NOT NULL，CHECK IN ('ai','user') |
| created_at | TIMESTAMPTZ | NOT NULL，server_default=func.current_timestamp() |
| adopted_at | TIMESTAMPTZ | NULL |
| rejected_at | TIMESTAMPTZ | NULL |

约束：
- `sccr_item_fkey`：FK → structured_conclusion_items.id
- `sccr_item_revision_unique`：UNIQUE(item_id, revision_number)
- `sccr_revision_number_check`：CHECK (revision_number >= 1)
- `sccr_change_source_check`：CHECK change_source
- `sccr_resolution_status_check`：CHECK resolution_status
- `sccr_proposed_by_check`：CHECK proposed_by
- `sccr_item_id_idx`：Index on item_id
- `sccr_item_revision_idx`：Index on (item_id, revision_number DESC)

说明：
- 无循环 FK：`item.current_revision_number` 为 integer，不是 FK 到 revision 表。查询当前修订内容时通过 `(item_id, current_revision_number)` join。Revision 表的 `item_id` FK 指向 item 表。Migration 创建顺序：先建 item 表，再建 revision 表（FK 单向），无循环依赖。
- `previous_revision_id` 是 optional self-referencing FK → `structured_conclusion_revisions.id`，用于构建修订链。可为 NULL（首个修订）。
- 变更历史不可变：revision 一旦创建，content/status/source_refs 不可修改。只有 `resolution_status` 可以从 `proposed` → `adopted` 或 `proposed` → `rejected`。
- `adopted_at` / `rejected_at` 在状态变更时设置。
- 不实现完整审批流——proposed → adopted/rejected 是唯一允许的状态转换。

downgrade：删除三张表（`DROP TABLE structured_conclusion_revisions; DROP TABLE structured_conclusion_items; DROP TABLE session_context_selections;`）。

#### 1.2.4 SQLAlchemy ORM Models

三个文件，遵循现有 `*Record` 后缀和 `__table_args__` 约束命名风格。

**`src/reqpilot/infrastructure/database/models/session_context_selection.py`**

```python
"""SessionContextSelection ORM Model。"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    String,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from reqpilot.infrastructure.database.models.base import Base

_RESOURCE_TYPE_VALUES = "'project_document','requirement_version'"
_STATUS_VALUES = "'active','removed'"


class SessionContextSelectionRecord(Base):
    __tablename__ = "session_context_selections"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    session_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    project_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    resource_type: Mapped[str] = mapped_column(String(32), nullable=False)
    resource_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    resource_version_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    display_label: Mapped[str] = mapped_column(
        String(300), nullable=False, default="", server_default=""
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="active", server_default="active"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)

    __table_args__ = (
        CheckConstraint(
            f"resource_type IN ({_RESOURCE_TYPE_VALUES})",
            name="sccs_resource_type_check",
        ),
        CheckConstraint(f"status IN ({_STATUS_VALUES})", name="sccs_status_check"),
        ForeignKeyConstraint(["session_id"], ["brainstorm_sessions.id"], name="sccs_session_id_fkey"),
        ForeignKeyConstraint(["project_id"], ["projects.id"], name="sccs_project_id_fkey"),
        Index(
            "sccs_session_resource_unique",
            "session_id",
            "resource_type",
            "resource_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
        Index("sccs_session_id_idx", "session_id"),
    )
```

**`src/reqpilot/infrastructure/database/models/structured_conclusion_item.py`**

```python
"""StructuredConclusionItem ORM Model。"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from reqpilot.infrastructure.database.models.base import Base

_CATEGORY_VALUES = (
    "'user_role','user_goal','business_value','scenario',"
    "'in_scope','out_of_scope','business_rule','exception_path',"
    "'constraint','dependency','risk','assumption',"
    "'clarification_question','discussion_conclusion','story_readiness'"
)
_STATUS_VALUES = "'confirmed','ai_suggested','needs_clarification'"


class StructuredConclusionItemRecord(Base):
    __tablename__ = "structured_conclusion_items"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    session_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="ai_suggested", server_default="ai_suggested"
    )
    source_refs: Mapped[object] = mapped_column(JSONB, nullable=False, default=lambda: [])
    assumptions_marker: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    current_revision_number: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    row_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    sort_order: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
    discarded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        CheckConstraint(f"category IN ({_CATEGORY_VALUES})", name="scci_category_check"),
        CheckConstraint(f"status IN ({_STATUS_VALUES})", name="scci_status_check"),
        ForeignKeyConstraint(["session_id"], ["brainstorm_sessions.id"], name="scci_session_id_fkey"),
        Index("scci_session_id_idx", "session_id"),
        Index("scci_category_idx", "category"),
        Index("scci_row_version_idx", "id", "row_version"),
    )
```

**`src/reqpilot/infrastructure/database/models/structured_conclusion_revision.py`**

```python
"""StructuredConclusionRevision ORM Model。"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from reqpilot.infrastructure.database.models.base import Base

_CHANGE_SOURCE_VALUES = (
    "'ai_extraction','user_edit','user_confirmation',"
    "'user_discard','clarification_resolution','retry_extraction'"
)
_RESOLUTION_STATUS_VALUES = "'proposed','adopted','rejected'"
_PROPOSED_BY_VALUES = "'ai','user'"


class StructuredConclusionRevisionRecord(Base):
    __tablename__ = "structured_conclusion_revisions"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    item_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    revision_number: Mapped[int] = mapped_column(Integer, nullable=False)
    previous_revision_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    content_snapshot: Mapped[str] = mapped_column(Text, nullable=False)
    status_snapshot: Mapped[str] = mapped_column(String(32), nullable=False)
    source_refs_snapshot: Mapped[object] = mapped_column(JSONB, nullable=False, default=lambda: [])
    change_source: Mapped[str] = mapped_column(String(32), nullable=False)
    change_reason: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    resolution_status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="proposed", server_default="proposed"
    )
    proposed_by: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
    adopted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        CheckConstraint(
            f"change_source IN ({_CHANGE_SOURCE_VALUES})",
            name="sccr_change_source_check",
        ),
        CheckConstraint(
            f"resolution_status IN ({_RESOLUTION_STATUS_VALUES})",
            name="sccr_resolution_status_check",
        ),
        CheckConstraint(
            f"proposed_by IN ({_PROPOSED_BY_VALUES})",
            name="sccr_proposed_by_check",
        ),
        CheckConstraint("revision_number >= 1", name="sccr_revision_number_check"),
        ForeignKeyConstraint(
            ["item_id"],
            ["structured_conclusion_items.id"],
            name="sccr_item_fkey",
        ),
        ForeignKeyConstraint(
            ["previous_revision_id"],
            ["structured_conclusion_revisions.id"],
            name="sccr_previous_revision_fkey",
        ),
        UniqueConstraint("item_id", "revision_number", name="sccr_item_revision_unique"),
        Index("sccr_item_id_idx", "item_id"),
        Index("sccr_item_revision_idx", "item_id", "revision_number"),
    )
```

### 1.3 失败测试

```bash
cd "D:/开发/reqpilot-phase10b1"

# 验证 migration 存在且为 head
uv run --locked --default-index https://pypi.org/simple python -m alembic heads

# 验证 migration up
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/ -k "migration" -x -q

# 验证三张新表可通过 ORM metadata 发现
uv run --locked --default-index https://pypi.org/simple python -c "
from reqpilot.infrastructure.database.models.base import Base
tables = sorted(Base.metadata.tables.keys())
assert 'session_context_selections' in tables
assert 'structured_conclusion_items' in tables
assert 'structured_conclusion_revisions' in tables
print('OK:', [t for t in tables if 'context' in t or 'conclusion' in t])
"
```

### 1.4 最小实现步骤

1. 追加枚举到 `domain/enums.py`（10B1-B 区块）
2. 追加错误类到 `domain/errors.py`（10B1-B 区块）
3. 创建 `alembic/versions/0016_add_session_context_selection_conclusion_tables.py`
4. 创建 `SessionContextSelectionRecord`、`StructuredConclusionItemRecord`、`StructuredConclusionRevisionRecord`
5. 验证 migration up/down/up、check constraints、unique constraints、foreign keys、partial unique index

### 1.5 通过测试的命令

```bash
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/ -k "migration" -x -q
```

### 1.6 精确 git add

```bash
git add alembic/versions/0016_add_session_context_selection_conclusion_tables.py
git add src/reqpilot/domain/enums.py
git add src/reqpilot/domain/errors.py
git add src/reqpilot/infrastructure/database/models/session_context_selection.py
git add src/reqpilot/infrastructure/database/models/structured_conclusion_item.py
git add src/reqpilot/infrastructure/database/models/structured_conclusion_revision.py
```

### 1.7 聚焦 commit message

```
feat: add structured brainstorm conclusion schema
```

---

## Task 2：结构化结论 Domain、Revision State 与 Repository

### 2.1 Consumes

- Task 1 ORM models
- `src/reqpilot/domain/brainstorm/entity.py`（`@dataclass(slots=True)` 模式）
- `src/reqpilot/domain/brainstorm/state.py`（状态规则模式）
- `src/reqpilot/domain/brainstorm/repository.py`（Protocol 模式）
- `src/reqpilot/infrastructure/database/repositories/brainstorm_session_repository.py`（`_to_entity` 转换模式）

### 2.2 Produces

#### 2.2.1 source_refs Pydantic Schema：`src/reqpilot/domain/brainstorm/source_ref_schemas.py`

```python
"""SourceRef discriminated union——字段级来源追溯的严格 Schema。"""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class UserMessageSourceRef(BaseModel):
    """用户消息来源。"""
    model_config = ConfigDict(extra="forbid")
    source_type: Literal["user_message"] = "user_message"
    message_id: UUID
    display_label: str = ""


class ProjectDocumentSourceRef(BaseModel):
    """项目文档来源。"""
    model_config = ConfigDict(extra="forbid")
    source_type: Literal["project_document"] = "project_document"
    document_id: UUID
    version_id: UUID | None = None
    locator: str | None = Field(default=None, description="页码/段落位置引用")
    display_label: str = ""


class RequirementVersionSourceRef(BaseModel):
    """正式需求版本来源。"""
    model_config = ConfigDict(extra="forbid")
    source_type: Literal["requirement_version"] = "requirement_version"
    requirement_id: UUID
    version_id: UUID
    display_label: str = ""


class AIInferenceSourceRef(BaseModel):
    """AI 推断来源——必须显式标记 inference。"""
    model_config = ConfigDict(extra="forbid")
    source_type: Literal["ai_inference"] = "ai_inference"
    skill_run_id: UUID
    display_label: str = ""


SourceRef = (
    UserMessageSourceRef
    | ProjectDocumentSourceRef
    | RequirementVersionSourceRef
    | AIInferenceSourceRef
)


def validate_source_refs(raw: list[dict[str, object]]) -> list[SourceRef]:
    """校验并解析 JSONB 中的 source_refs 数组为强类型 SourceRef 列表。

    使用 Pydantic discriminated union：按 source_type 字段自动路由到正确的子类型。
    """
    from pydantic import TypeAdapter

    adapter = TypeAdapter(list[SourceRef])  # type: ignore[type-arg]
    return adapter.validate_python(raw)
```

#### 2.2.2 Domain Entity：`src/reqpilot/domain/brainstorm/conclusion_entity.py`

```python
"""结构化结论领域实体——StructuredConclusionItem 与 StructuredConclusionRevision。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

from reqpilot.domain.brainstorm.source_ref_schemas import SourceRef
from reqpilot.domain.enums import (
    ChangeSource,
    ConclusionCategory,
    ConclusionItemStatus,
    ConclusionRevisionStatus,
)


@dataclass(slots=True)
class StructuredConclusionItem:
    """当前有效的结构化结论条目。

    current_revision_number=0 表示尚未创建任何 revision。
    row_version 用于乐观并发控制。
    discarded_at 非 None 表示已废弃（软删除）。
    """
    session_id: UUID
    category: ConclusionCategory
    content: str

    id: UUID = field(default_factory=uuid4)
    status: ConclusionItemStatus = ConclusionItemStatus.AI_SUGGESTED
    source_refs: list[SourceRef] = field(default_factory=list)
    assumptions_marker: bool = False
    current_revision_number: int = 0
    row_version: int = 0
    sort_order: int = 0
    created_at: datetime | None = None
    updated_at: datetime | None = None
    discarded_at: datetime | None = None


@dataclass(slots=True)
class StructuredConclusionRevision:
    """结构化结论的不可变修订记录。

    revision_number >= 1。
    previous_revision_id=NULL 表示首个修订。
    resolution_status: proposed → adopted 或 proposed → rejected。
    """
    item_id: UUID
    revision_number: int
    content_snapshot: str
    status_snapshot: ConclusionItemStatus
    change_source: ChangeSource
    proposed_by: str  # 'ai' | 'user'

    id: UUID = field(default_factory=uuid4)
    source_refs_snapshot: list[SourceRef] = field(default_factory=list)
    change_reason: str = ""
    previous_revision_id: UUID | None = None
    resolution_status: ConclusionRevisionStatus = ConclusionRevisionStatus.PROPOSED
    created_at: datetime | None = None
    adopted_at: datetime | None = None
    rejected_at: datetime | None = None
```

校验规则（`__post_init__`）：
- `session_id`、`item_id` 必须为 UUID
- `category` 必须为 `ConclusionCategory` 枚举成员
- `content` / `content_snapshot` 不能为空白
- `status` / `status_snapshot` 必须为 `ConclusionItemStatus` 枚举成员
- `current_revision_number >= 0`
- `revision_number >= 1`
- `row_version >= 0`
- `proposed_by` 必须为 `'ai'` 或 `'user'`
- `change_source` 必须为 `ChangeSource` 枚举成员
- `resolution_status` 必须为 `ConclusionRevisionStatus` 枚举成员
- `discarded_at` 非 None 时 item 视为已废弃

#### 2.2.3 Domain State：`src/reqpilot/domain/brainstorm/conclusion_state.py`

```python
"""结构化结论领域状态规则——纯函数。"""

from __future__ import annotations

from reqpilot.domain.enums import ConclusionItemStatus


def can_ai_overwrite(status: ConclusionItemStatus) -> bool:
    """AI 能否直接覆盖当前条目？

    confirmed → False（只能创建 proposal）
    ai_suggested → True（可更新但仍需 revision 记录）
    needs_clarification → False（只能产生 resolution proposal）
    """
    return status == ConclusionItemStatus.AI_SUGGESTED


def can_confirm(status: ConclusionItemStatus) -> bool:
    """是否可以确认？ai_suggested 或 needs_clarification → confirmed。"""
    return status in (ConclusionItemStatus.AI_SUGGESTED, ConclusionItemStatus.NEEDS_CLARIFICATION)


def can_user_edit(status: ConclusionItemStatus) -> bool:
    """用户是否可以直接编辑？所有非废弃状态均可。"""
    return True  # 即使 confirmed 也可以编辑（产生新的 user_edit revision）


def can_discard(status: ConclusionItemStatus) -> bool:
    """是否可以废弃？所有状态均可，包括 confirmed（产生 user_discard revision）。"""
    return True
```

#### 2.2.4 Repository Protocols：`src/reqpilot/domain/brainstorm/conclusion_repository.py`

```python
"""结构化结论 Repository 协议。"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from reqpilot.domain.brainstorm.conclusion_entity import (
    StructuredConclusionItem,
    StructuredConclusionRevision,
)


class ConclusionItemRepository(Protocol):
    def create(self, item: StructuredConclusionItem) -> StructuredConclusionItem: ...
    def get_by_id(self, item_id: UUID) -> StructuredConclusionItem | None: ...
    def list_by_session(self, session_id: UUID, *, include_discarded: bool = False) -> Sequence[StructuredConclusionItem]: ...
    def update(self, item: StructuredConclusionItem, *, expected_row_version: int | None = None) -> StructuredConclusionItem: ...
    # expected_row_version 为 None 时跳过 CAS 校验；非 None 时 mismatch 抛 ConclusionRowVersionConflictError


class ConclusionRevisionRepository(Protocol):
    def create(self, revision: StructuredConclusionRevision) -> StructuredConclusionRevision: ...
    def list_by_item(self, item_id: UUID) -> Sequence[StructuredConclusionRevision]: ...
    def get_by_item_and_number(self, item_id: UUID, revision_number: int) -> StructuredConclusionRevision | None: ...
    def update_resolution(self, revision: StructuredConclusionRevision) -> StructuredConclusionRevision: ...
```

#### 2.2.5 Repository 实现（3 个文件）

**`src/reqpilot/infrastructure/database/repositories/conclusion_item_repository.py`**

`SqlAlchemyConclusionItemRepository`——参考 `SqlAlchemyBrainstormSessionRepository` 实现模式。
关键差异：
- `update` 支持 `expected_row_version` CAS：先 check `row_version == expected_row_version`，更新后 `row_version += 1`。不匹配时抛 `ConclusionRowVersionConflictError`。
- `list_by_session`：`WHERE session_id = :sid AND discarded_at IS NULL`（默认）+ `ORDER BY sort_order ASC, created_at ASC`。
- `create`：`current_revision_number = 0`、`row_version = 0`。

**`src/reqpilot/infrastructure/database/repositories/conclusion_revision_repository.py`**

`SqlAlchemyConclusionRevisionRepository`：
- `create`：按 `(item_id, revision_number)` UNIQUE 约束写入。
- `update_resolution`：仅更新 `resolution_status`、`adopted_at`/`rejected_at`。若当前 `resolution_status != PROPOSED` 抛 `RevisionAlreadyResolvedError`。
- `list_by_item`：`WHERE item_id = :iid ORDER BY revision_number ASC`。

**`src/reqpilot/infrastructure/database/repositories/session_context_selection_repository.py`**

``SqlAlchemySessionContextSelectionRepository`：
- `create`：先检查 `find_active(session_id, resource_type, resource_id)`——存在且 active → 幂等返回；存在但 removed → reactivate（status=active, removed_at=NULL）；不存在 → 创建。
- `list_active(session_id)`：`WHERE session_id = :sid AND status = 'active'`。
- `remove`：设置 `status='removed'`、`removed_at=now()`。
- `find_active`：用于幂等检查和重复添加检测。

#### 2.2.6 Unit of Work 集成

`src/reqpilot/infrastructure/database/unit_of_work.py` 中追加 3 个 lazy property：

```python
@property
def conclusion_items(self) -> SqlAlchemyConclusionItemRepository: ...
@property
def conclusion_revisions(self) -> SqlAlchemyConclusionRevisionRepository: ...
@property
def session_context_selections(self) -> SqlAlchemySessionContextSelectionRepository: ...
```

同步更新 `__enter__`（初始化）和 `__exit__`（清理）中的对应字段。

### 2.3 失败测试

```bash
cd "D:/开发/reqpilot-phase10b1"

# Domain entity tests
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/unit/domain/brainstorm/test_conclusion_entity.py -x -q
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/unit/domain/brainstorm/test_conclusion_state.py -x -q

# Repository integration tests
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_conclusion_item_repository.py -x -q
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_conclusion_revision_repository.py -x -q
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_session_context_selection_repository.py -x -q
```

### 2.4 测试覆盖

`tests/unit/domain/brainstorm/test_conclusion_entity.py`：
- 创建 item（ai_suggested），字段正确
- 创建 revision（revision_number=1，proposed_by='ai'）
- revision_number < 1 → ValueError
- content 空白 → ValueError
- category 非法值 → ValueError
- source_refs 通过 `validate_source_refs` 解析 JSONB 为 SourceRef 列表
- 四种 SourceRef 类型各自校验

`tests/unit/domain/brainstorm/test_conclusion_state.py`：
- can_ai_overwrite：ai_suggested → True，confirmed → False，needs_clarification → False
- can_confirm：ai_suggested → True，needs_clarification → True，confirmed → False
- can_user_edit：所有状态 → True
- can_discard：所有状态 → True

`tests/integration/test_conclusion_item_repository.py`：
- create item（current_revision_number=0，row_version=0）
- list_by_session 默认排除 discarded
- update with expected_row_version match → row_version 递增
- update with expected_row_version mismatch → ConclusionRowVersionConflictError
- update without CAS（expected_row_version=None）→ 成功

`tests/integration/test_conclusion_revision_repository.py`：
- create revision（revision_number=1）
- list_by_item 按 revision_number ASC
- get_by_item_and_number
- update_resolution：proposed → adopted
- update_resolution already adopted → RevisionAlreadyResolvedError
- (item_id, revision_number) UNIQUE 约束

`tests/integration/test_session_context_selection_repository.py`：
- create active selection
- 重复添加已 active 同资源 → 幂等返回
- 添加已 removed 同资源 → reactivate
- remove（status → removed）
- list_active 只返回 active
- 跨 session 同名资源不冲突

### 2.5 通过测试的命令

```bash
uv run --locked --default-index https://pypi.org/simple python -m pytest \
  tests/unit/domain/brainstorm/test_conclusion_entity.py \
  tests/unit/domain/brainstorm/test_conclusion_state.py \
  tests/integration/test_conclusion_item_repository.py \
  tests/integration/test_conclusion_revision_repository.py \
  tests/integration/test_session_context_selection_repository.py \
  -x -q
```

### 2.6 精确 git add

```bash
git add src/reqpilot/domain/brainstorm/source_ref_schemas.py
git add src/reqpilot/domain/brainstorm/conclusion_entity.py
git add src/reqpilot/domain/brainstorm/conclusion_repository.py
git add src/reqpilot/domain/brainstorm/conclusion_state.py
git add src/reqpilot/infrastructure/database/repositories/conclusion_item_repository.py
git add src/reqpilot/infrastructure/database/repositories/conclusion_revision_repository.py
git add src/reqpilot/infrastructure/database/repositories/session_context_selection_repository.py
git add src/reqpilot/infrastructure/database/unit_of_work.py
git add tests/unit/domain/brainstorm/test_conclusion_entity.py
git add tests/unit/domain/brainstorm/test_conclusion_state.py
git add tests/integration/test_conclusion_item_repository.py
git add tests/integration/test_conclusion_revision_repository.py
git add tests/integration/test_session_context_selection_repository.py
```

### 2.7 聚焦 commit message

```
feat: persist versioned brainstorm conclusions
```

---

## Task 3：受控上下文选择与资源加载

### 3.1 Consumes

- Task 1 `SessionContextSelectionRecord` ORM model
- Task 2 `SqlAlchemySessionContextSelectionRepository`
- `src/reqpilot/domain/brainstorm/entity.py`（`BrainstormSession`）
- `src/reqpilot/infrastructure/database/models/document.py`（`DocumentRecord`）
- `src/reqpilot/infrastructure/database/models/requirement_version.py`（`RequirementVersionRecord`）
- `src/reqpilot/infrastructure/database/repositories/brainstorm_session_repository.py`（session 查询）
- `src/reqpilot/infrastructure/database/unit_of_work.py`（UoW 接口）
- `src/reqpilot/application/services/brainstorm_session_service.py`（session service 模式）

### 3.2 Produces

#### 3.2.1 Domain Entity：`src/reqpilot/domain/brainstorm/context_entity.py`

```python
"""会话上下文选择领域实体。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

from reqpilot.domain.enums import ContextResourceType, ContextSelectionStatus


@dataclass(slots=True)
class SessionContextSelection:
    """会话默认上下文选择——记录用户选择的具体项目资源。"""
    session_id: UUID
    project_id: UUID
    resource_type: ContextResourceType
    resource_id: UUID

    id: UUID = field(default_factory=uuid4)
    resource_version_id: UUID | None = None
    display_label: str = ""
    status: ContextSelectionStatus = ContextSelectionStatus.ACTIVE
    created_at: datetime | None = None
    removed_at: datetime | None = None
    created_by: UUID | None = None
```

校验规则（`__post_init__`）：
- `session_id`、`project_id`、`resource_id` 必须为 UUID
- `resource_type` 必须为 `ContextResourceType` 枚举成员
- `resource_type == REQUIREMENT_VERSION` 时 `resource_version_id` 必须非空（app 层校验）
- `display_label` 最大 300 chars
- `status` 必须为 `ContextSelectionStatus` 枚举成员

#### 3.2.2 Repository Protocol：`src/reqpilot/domain/brainstorm/context_repository.py`

```python
"""会话上下文选择 Repository 协议。"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from reqpilot.domain.brainstorm.context_entity import SessionContextSelection


class SessionContextSelectionRepository(Protocol):
    def create(self, selection: SessionContextSelection) -> SessionContextSelection: ...
    def list_active(self, session_id: UUID) -> Sequence[SessionContextSelection]: ...
    def find_active(self, session_id: UUID, resource_type: str, resource_id: UUID) -> SessionContextSelection | None: ...
    def remove(self, selection_id: UUID) -> SessionContextSelection: ...
```

Repository 实现 `SqlAlchemySessionContextSelectionRepository` 已在 Task 2 创建。

#### 3.2.3 Context Service：`src/reqpilot/application/services/context_service.py`

```python
"""ContextService——会话上下文选择、资源加载、单轮临时上下文解析。"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from uuid import UUID

from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.domain.brainstorm.context_entity import SessionContextSelection
from reqpilot.domain.brainstorm.entity import BrainstormSession
from reqpilot.domain.enums import ContextResourceType
from reqpilot.domain.errors import (
    ContextAlreadySelectedError,
    ContextResourceNotFoundError,
    ContextResourceProjectMismatchError,
    SessionNotFoundError,
    TemporarySessionContextForbiddenError,
)


class ContextService:
    """会话上下文选择与资源加载服务。"""

    def __init__(self, uow_factory: Callable[[], UnitOfWork]) -> None:
        self._uow_factory = uow_factory

    def add_context(
        self,
        session_id: UUID,
        *,
        resource_type: ContextResourceType,
        resource_id: UUID,
        resource_version_id: UUID | None = None,
        display_label: str = "",
    ) -> SessionContextSelection: ...

    def remove_context(self, session_id: UUID, selection_id: UUID) -> SessionContextSelection: ...

    def list_active_context(self, session_id: UUID) -> Sequence[SessionContextSelection]: ...

    def resolve_default_context(
        self, session: BrainstormSession
    ) -> tuple[list[SessionContextSelection], bool]:
        """解析会话默认上下文，返回 (selections, has_project_access)。
        临时会话返回空列表 + has_project_access=False。
        """
        ...

    def load_context_excerpts(
        self, selections: list[SessionContextSelection]
    ) -> list[dict[str, object]]:
        """加载上下文资源的文本摘要——供 Skill 输入使用。
        不在此阶段做 Qdrant 检索、不做语义搜索。
        文档 excerpt：读取最新 DocumentVersion 的前 N 字符。
        RequirementVersion：读取 title + description。
        """
        ...
```

关键行为：

- **add_context**：
  1. 验证 session 存在
  2. 临时会话（project_id=None）→ `TemporarySessionContextForbiddenError`
  3. 验证资源存在且属于 session.project_id → 否则 `ContextResourceNotFoundError` 或 `ContextResourceProjectMismatchError`
  4. 幂等：已 active 同资源 → 返回已有；已 removed → reactivate
  5. 创建或 reactivate `SessionContextSelection`

- **resolve_default_context**：
  - 临时会话 → `([], False)`
  - 项目会话 → 调用 `list_active_context(session_id)`，返回 selections + `has_project_access=True`

- **load_context_excerpts**：
  - `resource_type=project_document`：通过 `uow.document_versions` 查找最新版本，读取 text 前 2000 字符作为 excerpt。
  - `resource_type=requirement_version`：通过 `uow.requirements` 查找对应 RequirementVersion，读取 title + description。
  - 如果实际文档实体无法安全提供文本 excerpt（如某些文档类型未解析），返回 `{"unavailable": true, "reason": "..."}`，不虚构内容。
  - 不做 Qdrant 检索、不做语义搜索、不做全项目 RAG。

- **单轮临时上下文**（`resolve_turn_context` 独立方法）：
  - 接收 `turn_context_additions: list[dict]` 和 `turn_context_exclusions: list[UUID]`
  - additions 经过服务端权限校验（资源存在 + 属于会话项目）
  - exclusions 仅标记本轮排除的默认上下文资源 ID
  - 返回 `(effective_context, excluded_ids)`，不写入数据库

### 3.3 失败测试

```bash
cd "D:/开发/reqpilot-phase10b1"

uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_context_service.py -x -q
```

### 3.4 测试覆盖

`tests/integration/test_context_service.py`（使用 `db_session` + 真实 PostgreSQL）：
- 项目会话添加合法文档 → 成功
- 项目会话添加合法 RequirementVersion → 成功
- 临时会话添加上下文 → TemporarySessionContextForbiddenError
- 跨项目资源 → ContextResourceProjectMismatchError
- 不存在的资源 → ContextResourceNotFoundError
- 重复添加同资源 → 幂等返回已 active
- 添加已 removed 资源 → reactivate
- 移除上下文 → status=removed
- list_active 只返回 active 条目
- resolve_default_context：临时会话返回空列表
- resolve_default_context：项目会话返回已选列表
- 单轮临时追加不影响数据库
- 单轮临时排除不影响数据库

### 3.5 通过测试的命令

```bash
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_context_service.py -x -q
```

### 3.6 精确 git add

```bash
git add src/reqpilot/domain/brainstorm/context_entity.py
git add src/reqpilot/domain/brainstorm/context_repository.py
git add src/reqpilot/application/services/context_service.py
git add tests/integration/test_context_service.py
```

### 3.7 聚焦 commit message

```
feat: add controlled brainstorm context selection
```

---

## Task 4：requirement_brainstorm 正式契约与 Turn Orchestration

### 4.1 Consumes

- Task 1～3 所有产物
- `src/reqpilot/ai/skills/definitions.py`（SkillDefinition、现有最小 envelope）
- `src/reqpilot/ai/skills/executor.py`（SkillExecutor、SkillExecutionRequest）
- `src/reqpilot/application/services/skill_run_service.py`（SkillRunService 模式）
- `src/reqpilot/application/ports/model_gateway.py`（ModelGateway Protocol）
- `src/reqpilot/domain/modeling/types.py`（ModelRole、ModelMessage、ModelCallContext）
- `tests/fakes/model_gateway.py`（FakeModelGateway）
- `apps/api/dependencies.py`（get_skill_run_service——fake gateway 依赖模式）

### 4.2 Produces

#### 4.2.1 requirement_brainstorm 正式 I/O Schema：`src/reqpilot/ai/skills/brainstorm_schemas.py`

```python
"""requirement_brainstorm Skill 正式输入输出 Schema。"""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from reqpilot.domain.enums import ConclusionCategory, ConclusionDeltaAction, ConclusionItemStatus


# ── 输入 ──


class BrainstormContextRef(BaseModel):
    """单个上下文引用。"""
    model_config = ConfigDict(extra="forbid")
    resource_type: str
    resource_id: UUID
    resource_version_id: UUID | None = None
    display_label: str = ""
    excerpt: str | None = None  # 资源文本摘要（受控加载）


class ProjectBasicInfo(BaseModel):
    """项目基础信息摘要。"""
    model_config = ConfigDict(extra="forbid")
    project_id: UUID
    project_name: str = ""
    project_description: str | None = None


class ConclusionSummary(BaseModel):
    """当前结论摘要——Skill 输入中使用的精简版。"""
    model_config = ConfigDict(extra="forbid")
    item_id: UUID
    category: str
    content: str
    status: str


class RecentMessageSummary(BaseModel):
    """最近消息摘要。"""
    model_config = ConfigDict(extra="forbid")
    role: str
    content: str


class RequirementBrainstormInput(BaseModel):
    """requirement_brainstorm Skill 正式输入 Schema。"""
    model_config = ConfigDict(extra="forbid")

    session_id: UUID
    session_mode: str  # 'exploratory' | 'project_bound'
    bound_project_id: UUID | None = None

    current_user_message: str = Field(min_length=1)
    recent_message_history: list[RecentMessageSummary] = Field(
        default_factory=list,
        max_length=20,
        description="最近 N 条消息，最多 20 条"
    )
    current_conclusions: list[ConclusionSummary] = Field(default_factory=list)

    default_context_refs: list[BrainstormContextRef] = Field(default_factory=list)
    turn_context_additions: list[BrainstormContextRef] = Field(default_factory=list)
    turn_context_exclusions: list[UUID] = Field(default_factory=list)

    project_basic_info: ProjectBasicInfo | None = None
    selected_document_excerpts: list[str] = Field(default_factory=list)
    selected_requirement_snapshots: list[str] = Field(default_factory=list)

    skill_version: str
    prompt_version: str
    generation_intent_id: UUID

    # 上下文边界控制
    message_history_max_chars: int = Field(default=8000, description="消息历史最大总字符数")
    document_excerpt_max_chars: int = Field(default=3000, description="单文档 excerpt 最大字符数")


# ── 输出 ──


class ConclusionDeltaItem(BaseModel):
    """单条结构化结论增量。"""
    model_config = ConfigDict(extra="forbid")

    action: ConclusionDeltaAction
    category: ConclusionCategory
    content: str = ""
    status: ConclusionItemStatus = ConclusionItemStatus.AI_SUGGESTED
    target_item_id: UUID | None = Field(
        default=None,
        description="update/delete/clarification 动作的操作目标"
    )
    assumptions_marker: bool = False
    reason: str = Field(default="", description="变更理由")


class SourceRefItem(BaseModel):
    """输出中的来源引用——与 SourceRef discriminated union 对齐。"""
    model_config = ConfigDict(extra="forbid")

    source_type: str  # user_message | project_document | requirement_version | ai_inference
    source_id: UUID
    version_id: UUID | None = None
    message_id: UUID | None = None
    display_label: str = ""
    locator: str | None = None
    inference: bool = False


class StructuredDelta(BaseModel):
    """本轮结构化增量——actions + source_refs + assumptions。"""
    model_config = ConfigDict(extra="forbid")

    actions: list[ConclusionDeltaItem] = Field(default_factory=list)
    source_refs: list[SourceRefItem] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    readiness: str = Field(default="insufficient", description="ready | partial | insufficient")


class RequirementBrainstormOutput(BaseModel):
    """requirement_brainstorm Skill 正式输出 Schema。"""
    model_config = ConfigDict(extra="forbid")

    assistant_reply: str = Field(min_length=1, description="自然语言回复")
    follow_up_needed: bool = False
    follow_up_questions: list[str] = Field(default_factory=list)
    structured_delta: StructuredDelta
    readiness: str = Field(default="insufficient")
    assumptions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    # 模型审计 envelope
    model_provider: str | None = None
    model_name: str | None = None
```

#### 4.2.2 更新 SkillDefinition（修改 `src/reqpilot/ai/skills/definitions.py`）

将 `_BrainstormInput` / `_BrainstormOutput` 替换为使用 `brainstorm_schemas.py` 中的正式 Schema：

```python
# Replace existing _BrainstormInput / _BrainstormOutput in definitions.py
from reqpilot.ai.skills.brainstorm_schemas import (
    RequirementBrainstormInput,
    RequirementBrainstormOutput,
)

REQUIREMENT_BRAINSTORM = SkillDefinition(
    name="requirement_brainstorm",
    version="1.0.0",
    description="头脑风暴对话——每轮用户输入必经",
    model_role=ModelRole.STANDARD,
    input_schema=RequirementBrainstormInput,
    output_schema=RequirementBrainstormOutput,
    timeout_seconds=60,
)
```

#### 4.2.3 BrainstormTurnService：`src/reqpilot/application/services/brainstorm_turn_service.py`

```python
"""BrainstormTurnService——每轮头脑风暴消息处理编排。"""

from __future__ import annotations

from collections.abc import Callable
from uuid import UUID

from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.application.services.context_service import ContextService
from reqpilot.application.services.skill_run_service import SkillRunService
from reqpilot.domain.brainstorm.conclusion_entity import StructuredConclusionItem
from reqpilot.domain.brainstorm.entity import BrainstormMessage, SkillRun
from reqpilot.domain.enums import (
    BrainstormMessageRole,
    ConclusionItemStatus,
    SkillRunResultStatus,
    SkillRunStatus,
    StructuredUpdateStatus,
)
from reqpilot.domain.errors import SessionArchivedError, SessionNotFoundError


class BrainstormTurnService:
    """每轮头脑风暴消息处理编排——强制经过 requirement_brainstorm Skill。"""

    def __init__(
        self,
        uow_factory: Callable[[], UnitOfWork],
        skill_run_service: SkillRunService,
        context_service: ContextService,
    ) -> None:
        ...

    def execute_turn(
        self,
        session_id: UUID,
        user_content: str,
        request_id: UUID,
        generation_intent_id: UUID,
        *,
        turn_context_additions: list[dict[str, object]] | None = None,
        turn_context_exclusions: list[UUID] | None = None,
    ) -> dict[str, object]:
        """执行完整一轮头脑风暴 turn。

        Returns:
            {
                "user_message": BrainstormMessage,
                "assistant_message": BrainstormMessage | None,
                "skill_run": SkillRun,
                "structured_update_status": StructuredUpdateStatus,
                "conclusion_updates": list[dict]  # 本轮 applied 的 revision 摘要
            }
        """
        ...

    def retry_structured_extraction(
        self,
        session_id: UUID,
        original_run_id: UUID,
        request_id: UUID,
        generation_intent_id: UUID,
    ) -> dict[str, object]:
        """结构化整理单独重试——不重复 user message、不重复 assistant message。"""
        ...

    def cancel_turn(self, session_id: UUID, run_id: UUID) -> SkillRun:
        """取消当前 SkillRun——复用 10B1-A SkillRunService.cancel_run。"""
        ...
```

**execute_turn 事务边界和流程**：

```text
Phase 1：校验（快速失败，新 UoW）
  → 校验 Session 存在 + 可写 + 未归档
  → 临时会话阻断：turn_context_additions 非空 → TEMPORARY_SESSION_CONTEXT_FORBIDDEN

Phase 2：持久化用户消息（新 UoW，commit）
  → 生成 sequence = uow.brainstorm_sessions.get_next_sequence(session_id)
  → 创建 BrainstormMessage(role=USER, content=..., request_id=...)
  → uow.brainstorm_messages.create → commit
  → 幂等：相同 request_id + 相同 fingerprint → 返回已有

Phase 3：解析上下文
  → context_service.resolve_default_context(session)
  → context_service.resolve_turn_context(additions, exclusions)
  → context_service.load_context_excerpts(effective_context)

Phase 4：构建 Skill 输入
  → 构建 RequirementBrainstormInput
  → 包含：消息历史（最近 20 条）、当前结论、上下文 excerpts、项目信息

Phase 5：SkillRun 执行（复用 SkillRunService.start_run）
  → skill_run_service.start_run(session_id, 'requirement_brainstorm', ...)
  → 内部：幂等检查 → active check → SkillExecutor.execute → 更新 SkillRun
  → 使用 FakeModelGateway 返回 RequirementBrainstormOutput

Phase 6：持久化 assistant message（新 UoW，commit）
  → 提取 assistant_reply
  → 创建 BrainstormMessage(role=ASSISTANT, content=assistant_reply, request_id=new_request_id)
  → assistant message 独立于 structured_delta 成功
  → 相同 run 重试时：已存在 assistant message → 不重复创建

Phase 7：校验 structured_delta
  → Pydantic 校验 RequirementBrainstormOutput
  → 业务规则校验：
    - confirmed item 的 action 只能为 propose_update / propose_delete / resolve_clarification
    - ai_suggested item 可以为 add / propose_update / propose_delete / mark_clarification
    - no_change 不产生 revision
    - 每个 delta action 的 target_item_id 对应已存在 item（add 除外）
    - source_refs 通过 validate_source_refs 校验
  → 校验失败 → structured_update_status=FAILED，保留 assistant message，不修改结论

Phase 8：原子应用结论修订（新 UoW，commit）
  → 对于每个 delta action：
    - add：创建 item + revision（revision_number=1, change_source=ai_extraction）
    - propose_update（target is ai_suggested）：更新 item + 创建 revision
    - propose_update（target is confirmed）：只创建 revision（resolution_status=proposed），不修改 item
    - propose_delete：创建 revision（proposed），不立即修改 item
    - mark_clarification：更新 item.status → needs_clarification + 创建 revision
    - resolve_clarification：创建 revision（proposed resolution），不立即修改 item
  → 全部成功 → commit → structured_update_status=APPLIED
  → 部分失败 → rollback → structured_update_status=FAILED

Phase 9：返回结果
  → { user_message, assistant_message, skill_run, structured_update_status, conclusion_updates }
```

**retry_structured_extraction 流程**：

```text
1. 校验 original_run：存在 + 状态为 SUCCEEDED + result_status != STALE
2. 已存在 assistant message → 复用，不重复创建
3. 已存在 user message → 复用，不重复创建
4. 构建 Skill 输入：复用原 user message、原 assistant reply、当前 context、当前 conclusions
5. 新 request_id + 新 generation_intent_id（或 derived intent）
6. 幂等检查：相同 retry request_id → 返回已有结果
7. 执行 SkillRun
8. 校验 structured_delta（Phase 7 同上）
9. 原子应用（Phase 8 同上）
10. 旧 retry 迟到结果 → 通过 generation_intent_id 判断 → StaleSkillResultError
```

**自动修复**：最多自动修复 1 次——第一次 Schema 失败 → 重试一次 structured extraction。第二次失败 → 交给用户手动 retry。

### 4.3 失败测试

```bash
cd "D:/开发/reqpilot-phase10b1"

uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_brainstorm_turn_service.py -x -q
```

### 4.4 测试覆盖

`tests/integration/test_brainstorm_turn_service.py`（使用 `db_session` + `FakeModelGateway`）：

- execute_turn：用户消息持久化 + assistant message 持久化
- 每轮调用 requirement_brainstorm Skill（验证 SkillRun.skill_name='requirement_brainstorm'）
- 用户消息 request_id 幂等（相同 request_id → 返回已有）
- structured delta 原子应用（AI suggested 结论写入）
- assistant reply 保存独立于 structured delta 成功
- structured delta 校验失败 → reply 保留、conclusions 不变、structured_update_status=failed
- confirmed item 不被 AI 覆盖（AI propose_update → only revision，item unchanged）
- ai_suggested item 可被新 AI 结果更新（创建 new revision）
- 同会话 active run 冲突 → SkillRunAlreadyActiveError
- stale result 拒绝（generation_intent_id 不匹配 → StaleSkillResultError）
- 临时会话 turn_context_additions 非空 → TemporarySessionContextForbiddenError
- 归档会话拒绝写 → SessionArchivedError
- source_refs 校验：非法 source_type → StructuredOutputInvalidError
- structured extraction retry：不重复 user message、不重复 assistant message
- retry 成功后只应用一次 revision
- retry request_id 幂等
- stale retry 拒绝
- 第二次 Schema 失败后 structured_update_status=failed + 不可自动重试
- 不读取未选择项目资源（验证 Skill 输入中 context refs 仅包含已选资源）

### 4.5 通过测试的命令

```bash
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_brainstorm_turn_service.py -x -q
```

### 4.6 精确 git add

```bash
git add src/reqpilot/ai/skills/brainstorm_schemas.py
git add src/reqpilot/ai/skills/definitions.py
git add src/reqpilot/application/services/brainstorm_turn_service.py
git add tests/integration/test_brainstorm_turn_service.py
```

### 4.7 聚焦 commit message

```
feat: process requirement brainstorm turns
```

---

## Task 5：人工确认、编辑、废弃、修订采用与结构化重试

### 5.1 Consumes

- Task 2～4 所有产物
- `src/reqpilot/application/services/brainstorm_turn_service.py`（retry 方法已在 Task 4 实现）
- `src/reqpilot/application/services/conclusion_service.py`（新建，本 Task 实现）

### 5.2 Produces

#### 5.2.1 ConclusionService：`src/reqpilot/application/services/conclusion_service.py`

```python
"""ConclusionService——人工确认、编辑、废弃、修订采用与澄清解决。"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from uuid import UUID

from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.domain.brainstorm.conclusion_entity import (
    StructuredConclusionItem,
    StructuredConclusionRevision,
)
from reqpilot.domain.brainstorm.conclusion_state import (
    can_ai_overwrite,
    can_confirm,
    can_discard,
    can_user_edit,
)
from reqpilot.domain.enums import (
    ChangeSource,
    ConclusionItemStatus,
    ConclusionRevisionStatus,
)
from reqpilot.domain.errors import (
    ConclusionNotFoundError,
    ConclusionRevisionNotFoundError,
    ConclusionRowVersionConflictError,
    ConfirmedConclusionOverwriteForbiddenError,
    RevisionAlreadyResolvedError,
)


class ConclusionService:
    """结构化结论人工操作服务。"""

    def __init__(self, uow_factory: Callable[[], UnitOfWork]) -> None:
        self._uow_factory = uow_factory

    # ── 查询 ──

    def list_items(self, session_id: UUID, *, include_discarded: bool = False) -> Sequence[StructuredConclusionItem]:
        """获取当前结论列表。默认排除已废弃条目。"""
        ...

    def get_item(self, item_id: UUID) -> StructuredConclusionItem:
        """获取单条结论。"""
        ...

    def get_revisions(self, item_id: UUID) -> Sequence[StructuredConclusionRevision]:
        """获取单条结论的完整修订历史。"""
        ...

    # ── 用户操作 ──

    def confirm_item(self, item_id: UUID, *, expected_row_version: int) -> StructuredConclusionItem:
        """用户确认 AI 建议 → creates user_confirmation revision + item.status → confirmed。"""
        ...

    def edit_item(
        self,
        item_id: UUID,
        *,
        content: str,
        category: str | None = None,
        expected_row_version: int,
        change_reason: str = "",
    ) -> StructuredConclusionItem:
        """用户编辑结论 → creates user_edit revision + updates item。
        结果默认保持当前 status（如原为 confirmed → 编辑后仍为 confirmed）。
        """
        ...

    def discard_item(self, item_id: UUID, *, expected_row_version: int) -> StructuredConclusionItem:
        """用户废弃结论 → 设置 discarded_at + creates user_discard revision。
        不物理删除 item 或 revision。
        """
        ...

    def adopt_revision(self, revision_id: UUID, *, item_expected_row_version: int) -> StructuredConclusionItem:
        """用户采用候选修订 → revision.resolution_status → adopted + 更新 item content/status/source_refs
        + item.current_revision_number 更新。
        """
        ...

    def reject_revision(self, revision_id: UUID) -> StructuredConclusionRevision:
        """用户拒绝候选修订 → revision.resolution_status → rejected。"""
        ...

    def resolve_clarification(
        self,
        item_id: UUID,
        *,
        resolution_content: str,
        expected_row_version: int,
    ) -> StructuredConclusionItem:
        """用户解决待澄清项 → item.status → confirmed + creates clarification_resolution revision。
        """
        ...
```

关键行为细节：

**confirm_item**：
1. 获取 item，校验 `can_confirm(item.status)` → 否则 `ConclusionNotFoundError` 或已有状态冲突
2. CAS：`update(item, expected_row_version)` → mismatch → `ConclusionRowVersionConflictError`
3. 创建 revision：`change_source=USER_CONFIRMATION`、`proposed_by='user'`、`resolution_status=ADOPTED`
4. 更新 item：`status → CONFIRMED`、`current_revision_number = revision.revision_number`

**edit_item**：
1. 获取 item，校验非 discarded
2. CAS 校验
3. 创建 revision：`change_source=USER_EDIT`、`content_snapshot=新 content`、`status_snapshot=item.status`（保持）
4. 更新 item：`content → 新值`、`category → 新值（如提供）`、`current_revision_number = revision.revision_number`
5. 编辑后状态不变（confirmed 保持 confirmed，ai_suggested 保持 ai_suggested）

**discard_item**：
1. 获取 item
2. CAS 校验
3. 创建 revision：`change_source=USER_DISCARD`、`content_snapshot=item.content`、`status_snapshot=item.status`
4. 设置 `item.discarded_at = now()`——不修改 item.content/status
5. API 列表默认不返回 discarded 条目

**adopt_revision**：
1. 获取 revision，校验 `resolution_status == PROPOSED` → 否则 `RevisionAlreadyResolvedError`
2. 获取 item，CAS 校验（`item_expected_row_version`）
3. 将 revision 的 `content_snapshot`、`status_snapshot`、`source_refs_snapshot` 应用到 item
4. 更新 revision：`resolution_status → ADOPTED`、`adopted_at = now()`
5. 更新 item：`current_revision_number = revision.revision_number`

**reject_revision**：
1. 获取 revision，校验 `resolution_status == PROPOSED`
2. 更新 revision：`resolution_status → REJECTED`、`rejected_at = now()`
3. 不修改 item

**resolve_clarification**：
1. 获取 item，校验 `item.status == NEEDS_CLARIFICATION`
2. CAS 校验
3. 创建 revision：`change_source=CLARIFICATION_RESOLUTION`、`content_snapshot=resolution_content`、`resolution_status=ADOPTED`
4. 更新 item：`status → CONFIRMED`、`content → resolution_content`、`current_revision_number = revision.revision_number`

### 5.3 失败测试

```bash
cd "D:/开发/reqpilot-phase10b1"

uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_conclusion_service.py -x -q
```

### 5.4 测试覆盖

`tests/integration/test_conclusion_service.py`（使用 `db_session`）：

- add AI suggestion → item status=ai_suggested + revision_number=1
- confirm item：ai_suggested → confirmed + user_confirmation revision
- confirm already confirmed → error（状态不可确认）
- user edit：content 更新 + user_edit revision 创建 + status 保持不变
- user edit with row_version mismatch → ConclusionRowVersionConflictError
- AI propose_update on confirmed → only revision created（proposed），item unchanged
- user adopt proposed revision → item updated + revision → adopted
- user reject proposed revision → revision → rejected，item unchanged
- adopt already adopted revision → RevisionAlreadyResolvedError
- discard item：discarded_at 设置 + user_discard revision + list_items 默认不返回
- resolve clarification：needs_clarification → confirmed + clarification_resolution revision
- AI 对 confirmed item 执行非 propose_update/delete → ConfirmedConclusionOverwriteForbiddenError
- 获取 revision history（list by item 按 revision_number ASC）
- new AI result 更新 ai_suggested item（覆盖旧内容 + 新 revision）
- optimistic concurrency：并发编辑 → row_version mismatch → 409
- same request_id replay → 幂等
- stale update → 409（row_version 已变更）

### 5.5 通过测试的命令

```bash
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_conclusion_service.py -x -q
```

### 5.6 精确 git add

```bash
git add src/reqpilot/application/services/conclusion_service.py
git add tests/integration/test_conclusion_service.py
```

### 5.7 聚焦 commit message

```
feat: support conclusion decisions and extraction retry
```

---

## Task 6：FastAPI 端点、契约文档与最终质量门

### 6.1 Consumes

- Task 2～5 所有产物
- `apps/api/routers/brainstorm.py`（现有 10B1-A 端点）
- `apps/api/schemas/brainstorm.py`（现有 10B1-A schemas）
- `apps/api/dependencies.py`（现有依赖注入）
- `apps/api/main.py`（router 注册——10B1-A 已注册 `/brainstorm`）
- `tests/fakes/model_gateway.py`（FakeModelGateway——需更新支持 10B1-B output schema）

### 6.2 Produces

#### 6.2.1 API Schemas（追加到 `apps/api/schemas/brainstorm.py`）

```python
# Phase 10B1-B：头脑风暴 turn、结论、上下文

class BrainstormTurnRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: str = Field(min_length=1)
    request_id: UUID
    generation_intent_id: UUID
    turn_context_additions: list[dict] = Field(default_factory=list)  # type: ignore[type-arg]
    turn_context_exclusions: list[UUID] = Field(default_factory=list)


class BrainstormTurnResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_message: BrainstormMessageRead
    assistant_message: BrainstormMessageRead | None
    skill_run: SkillRunRead
    structured_update_status: str  # StructuredUpdateStatus value
    conclusion_updates: list[dict]  # type: ignore[type-arg]


class StructuredRetryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID
    generation_intent_id: UUID


class ConclusionItemRead(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    session_id: UUID
    category: str
    content: str
    status: str
    source_refs: list[dict]  # type: ignore[type-arg]
    assumptions_marker: bool
    current_revision_number: int
    row_version: int
    sort_order: int
    created_at: datetime
    updated_at: datetime
    discarded_at: datetime | None


class ConclusionRevisionRead(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    item_id: UUID
    revision_number: int
    previous_revision_id: UUID | None
    content_snapshot: str
    status_snapshot: str
    source_refs_snapshot: list[dict]  # type: ignore[type-arg]
    change_source: str
    change_reason: str
    resolution_status: str
    proposed_by: str
    created_at: datetime
    adopted_at: datetime | None
    rejected_at: datetime | None


class ConclusionConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_row_version: int


class ConclusionEditRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: str = Field(min_length=1)
    category: str | None = None
    expected_row_version: int
    change_reason: str = ""


class ConclusionResolveClarificationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    resolution_content: str = Field(min_length=1)
    expected_row_version: int


class ContextAddRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    resource_type: str  # 'project_document' | 'requirement_version'
    resource_id: UUID
    resource_version_id: UUID | None = None
    display_label: str = ""


class ContextSelectionRead(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    session_id: UUID
    project_id: UUID
    resource_type: str
    resource_id: UUID
    resource_version_id: UUID | None
    display_label: str
    status: str
    created_at: datetime
    removed_at: datetime | None
```

#### 6.2.2 API Router（追加到 `apps/api/routers/brainstorm.py`）

```python
# ── 消息与头脑风暴 turn ──

@router.post(
    "/sessions/{session_id}/brainstorm-turn",
    response_model=BrainstormTurnResponse,
    status_code=201,
)
def execute_brainstorm_turn(
    session_id: UUID,
    body: BrainstormTurnRequest,
    turn_service: Annotated[BrainstormTurnService, Depends(get_brainstorm_turn_service)] = None,  # type: ignore[assignment]
) -> BrainstormTurnResponse:
    try:
        result = turn_service.execute_turn(
            session_id=session_id,
            user_content=body.content,
            request_id=body.request_id,
            generation_intent_id=body.generation_intent_id,
            turn_context_additions=body.turn_context_additions if body.turn_context_additions else None,
            turn_context_exclusions=body.turn_context_exclusions if body.turn_context_exclusions else None,
        )
    except SessionNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except SessionArchivedError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except TemporarySessionContextForbiddenError as e:
        raise HTTPException(status_code=403, detail=str(e)) from e
    except SkillRunAlreadyActiveError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except StaleSkillResultError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except StructuredOutputInvalidError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    return _turn_to_response(result)


@router.post(
    "/sessions/{session_id}/skill-runs/{run_id}/retry-structured",
    response_model=BrainstormTurnResponse,
)
def retry_structured_extraction(
    session_id: UUID,
    run_id: UUID,
    body: StructuredRetryRequest,
    turn_service: Annotated[BrainstormTurnService, Depends(get_brainstorm_turn_service)] = None,  # type: ignore[assignment]
) -> BrainstormTurnResponse:
    try:
        result = turn_service.retry_structured_extraction(
            session_id=session_id,
            original_run_id=run_id,
            request_id=body.request_id,
            generation_intent_id=body.generation_intent_id,
        )
    except SkillRunNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except StructuredRetryNotAllowedError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except StaleSkillResultError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except StructuredOutputInvalidError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    return _turn_to_response(result)


# ── 结构化结论 ──

@router.get(
    "/sessions/{session_id}/conclusions",
    response_model=list[ConclusionItemRead],
)
def list_conclusions(
    session_id: UUID,
    conclusion_service: Annotated[ConclusionService, Depends(get_conclusion_service)] = None,  # type: ignore[assignment]
) -> list[ConclusionItemRead]:
    items = conclusion_service.list_items(session_id)
    return [_item_to_read(i) for i in items]


@router.get(
    "/sessions/{session_id}/conclusions/{item_id}",
    response_model=ConclusionItemRead,
)
def get_conclusion(
    session_id: UUID,
    item_id: UUID,
    conclusion_service: Annotated[ConclusionService, Depends(get_conclusion_service)] = None,  # type: ignore[assignment]
) -> ConclusionItemRead:
    try:
        item = conclusion_service.get_item(item_id)
    except ConclusionNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return _item_to_read(item)


@router.get(
    "/sessions/{session_id}/conclusions/{item_id}/revisions",
    response_model=list[ConclusionRevisionRead],
)
def list_revisions(
    session_id: UUID,
    item_id: UUID,
    conclusion_service: Annotated[ConclusionService, Depends(get_conclusion_service)] = None,  # type: ignore[assignment]
) -> list[ConclusionRevisionRead]:
    revisions = conclusion_service.get_revisions(item_id)
    return [_revision_to_read(r) for r in revisions]


@router.post(
    "/sessions/{session_id}/conclusions/{item_id}/confirm",
    response_model=ConclusionItemRead,
)
def confirm_conclusion(
    session_id: UUID,
    item_id: UUID,
    body: ConclusionConfirmRequest,
    conclusion_service: Annotated[ConclusionService, Depends(get_conclusion_service)] = None,  # type: ignore[assignment]
) -> ConclusionItemRead:
    try:
        item = conclusion_service.confirm_item(item_id, expected_row_version=body.expected_row_version)
    except ConclusionNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ConclusionRowVersionConflictError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    return _item_to_read(item)


@router.patch(
    "/sessions/{session_id}/conclusions/{item_id}",
    response_model=ConclusionItemRead,
)
def edit_conclusion(
    session_id: UUID,
    item_id: UUID,
    body: ConclusionEditRequest,
    conclusion_service: Annotated[ConclusionService, Depends(get_conclusion_service)] = None,  # type: ignore[assignment]
) -> ConclusionItemRead:
    try:
        item = conclusion_service.edit_item(
            item_id,
            content=body.content,
            category=body.category,
            expected_row_version=body.expected_row_version,
            change_reason=body.change_reason,
        )
    except ConclusionNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ConclusionRowVersionConflictError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    return _item_to_read(item)


@router.delete(
    "/sessions/{session_id}/conclusions/{item_id}",
    response_model=ConclusionItemRead,
)
def discard_conclusion(
    session_id: UUID,
    item_id: UUID,
    body: ConclusionConfirmRequest,
    conclusion_service: Annotated[ConclusionService, Depends(get_conclusion_service)] = None,  # type: ignore[assignment]
) -> ConclusionItemRead:
    try:
        item = conclusion_service.discard_item(item_id, expected_row_version=body.expected_row_version)
    except ConclusionNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ConclusionRowVersionConflictError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    return _item_to_read(item)


@router.post(
    "/sessions/{session_id}/conclusions/{item_id}/revisions/{revision_id}/adopt",
    response_model=ConclusionItemRead,
)
def adopt_revision(
    session_id: UUID,
    item_id: UUID,
    revision_id: UUID,
    body: ConclusionConfirmRequest,
    conclusion_service: Annotated[ConclusionService, Depends(get_conclusion_service)] = None,  # type: ignore[assignment]
) -> ConclusionItemRead:
    try:
        item = conclusion_service.adopt_revision(
            revision_id, item_expected_row_version=body.expected_row_version
        )
    except ConclusionRevisionNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except RevisionAlreadyResolvedError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except ConclusionRowVersionConflictError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    return _item_to_read(item)


@router.post(
    "/sessions/{session_id}/conclusions/{item_id}/revisions/{revision_id}/reject",
    response_model=ConclusionRevisionRead,
)
def reject_revision(
    session_id: UUID,
    item_id: UUID,
    revision_id: UUID,
    conclusion_service: Annotated[ConclusionService, Depends(get_conclusion_service)] = None,  # type: ignore[assignment]
) -> ConclusionRevisionRead:
    try:
        revision = conclusion_service.reject_revision(revision_id)
    except ConclusionRevisionNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except RevisionAlreadyResolvedError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    return _revision_to_read(revision)


@router.post(
    "/sessions/{session_id}/conclusions/{item_id}/resolve-clarification",
    response_model=ConclusionItemRead,
)
def resolve_clarification(
    session_id: UUID,
    item_id: UUID,
    body: ConclusionResolveClarificationRequest,
    conclusion_service: Annotated[ConclusionService, Depends(get_conclusion_service)] = None,  # type: ignore[assignment]
) -> ConclusionItemRead:
    try:
        item = conclusion_service.resolve_clarification(
            item_id,
            resolution_content=body.resolution_content,
            expected_row_version=body.expected_row_version,
        )
    except ConclusionNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ConclusionRowVersionConflictError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    return _item_to_read(item)


# ── 会话默认上下文 ──

@router.get(
    "/sessions/{session_id}/context-selections",
    response_model=list[ContextSelectionRead],
)
def list_context_selections(
    session_id: UUID,
    context_service: Annotated[ContextService, Depends(get_context_service)] = None,  # type: ignore[assignment]
) -> list[ContextSelectionRead]:
    selections = context_service.list_active_context(session_id)
    return [_context_to_read(s) for s in selections]


@router.post(
    "/sessions/{session_id}/context-selections",
    response_model=ContextSelectionRead,
    status_code=201,
)
def add_context_selection(
    session_id: UUID,
    body: ContextAddRequest,
    context_service: Annotated[ContextService, Depends(get_context_service)] = None,  # type: ignore[assignment]
) -> ContextSelectionRead:
    from reqpilot.domain.enums import ContextResourceType

    try:
        selection = context_service.add_context(
            session_id,
            resource_type=ContextResourceType(body.resource_type),
            resource_id=body.resource_id,
            resource_version_id=body.resource_version_id,
            display_label=body.display_label,
        )
    except SessionNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except TemporarySessionContextForbiddenError as e:
        raise HTTPException(status_code=403, detail=str(e)) from e
    except ContextResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ContextResourceProjectMismatchError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    return _context_to_read(selection)


@router.delete(
    "/sessions/{session_id}/context-selections/{selection_id}",
    response_model=ContextSelectionRead,
)
def remove_context_selection(
    session_id: UUID,
    selection_id: UUID,
    context_service: Annotated[ContextService, Depends(get_context_service)] = None,  # type: ignore[assignment]
) -> ContextSelectionRead:
    try:
        selection = context_service.remove_context(session_id, selection_id)
    except ContextNotSelectedError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return _context_to_read(selection)
```

#### 6.2.3 Dependencies（追加到 `apps/api/dependencies.py`）

```python
# Phase 10B1-B：Brainstorm Turn、Conclusion、Context Services


def get_context_service(
    uow_factory: Annotated[Callable[[], UnitOfWork], Depends(get_uow_factory)],
) -> Any:
    """构造 ContextService——Phase 10B1-B 上下文选择与资源加载。"""
    from reqpilot.application.services.context_service import ContextService

    return ContextService(uow_factory)


def get_conclusion_service(
    uow_factory: Annotated[Callable[[], UnitOfWork], Depends(get_uow_factory)],
) -> Any:
    """构造 ConclusionService——Phase 10B1-B 结构化结论人工操作。"""
    from reqpilot.application.services.conclusion_service import ConclusionService

    return ConclusionService(uow_factory)


def get_brainstorm_turn_service(
    uow_factory: Annotated[Callable[[], UnitOfWork], Depends(get_uow_factory)],
) -> Any:
    """构造 BrainstormTurnService——Phase 10B1-B 头脑风暴 turn 编排。

    10B1-B 使用 FakeModelGateway；后续批次替换为真实 ModelGateway。
    """
    from uuid import uuid4

    from reqpilot.ai.skills.brainstorm_schemas import (
        RequirementBrainstormOutput,
        StructuredDelta,
    )
    from reqpilot.ai.skills.executor import SkillExecutor
    from reqpilot.ai.skills.registry import create_default_registry
    from reqpilot.application.services.brainstorm_turn_service import (
        BrainstormTurnService,
    )
    from reqpilot.application.services.context_service import ContextService
    from reqpilot.application.services.skill_run_service import SkillRunService
    from reqpilot.domain.enums import ConclusionCategory, ConclusionDeltaAction, ConclusionItemStatus
    from tests.fakes.model_gateway import FakeModelGateway

    registry = create_default_registry()

    # 构造 fake output——自然语言回复 + 结构化增量
    fake_output = RequirementBrainstormOutput(
        assistant_reply="这是一个 fake 回复，用于测试头脑风暴 turn 编排。",
        follow_up_needed=False,
        follow_up_questions=[],
        structured_delta=StructuredDelta(
            actions=[
                {
                    "action": ConclusionDeltaAction.ADD.value,
                    "category": ConclusionCategory.USER_ROLE.value,
                    "content": "测试用户角色",
                    "status": ConclusionItemStatus.AI_SUGGESTED.value,
                    "target_item_id": None,
                    "assumptions_marker": False,
                    "reason": "fake extraction",
                },
                {
                    "action": ConclusionDeltaAction.ADD.value,
                    "category": ConclusionCategory.USER_GOAL.value,
                    "content": "测试用户目标",
                    "status": ConclusionItemStatus.AI_SUGGESTED.value,
                    "target_item_id": None,
                    "assumptions_marker": False,
                    "reason": "fake extraction",
                },
            ],
            source_refs=[],
            assumptions=[],
            readiness="partial",
        ),
        readiness="partial",
        assumptions=[],
        warnings=[],
        model_provider="fake",
        model_name="stub",
    )

    gateway = FakeModelGateway(result=fake_output)
    executor = SkillExecutor(registry, gateway)
    skill_run_service = SkillRunService(uow_factory, executor)
    context_service = ContextService(uow_factory)

    return BrainstormTurnService(
        uow_factory=uow_factory,
        skill_run_service=skill_run_service,
        context_service=context_service,
    )
```

#### 6.2.4 FakeModelGateway 更新（`tests/fakes/model_gateway.py`）

确保 `FakeModelGateway` 可以返回 `RequirementBrainstormOutput` 格式的结果。现有实现已接受 `result: BaseModel` 参数，`RequirementBrainstormOutput` 继承 `BaseModel`，无需修改。

### 6.3 失败测试

```bash
cd "D:/开发/reqpilot-phase10b1"

uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_brainstorm_conclusion_api.py -x -q
```

### 6.4 测试覆盖

`tests/integration/test_brainstorm_conclusion_api.py`（使用 `TestClient` + 真实 PostgreSQL + FakeModelGateway）：

**Brainstorm turn**：
- `POST /brainstorm/sessions/{id}/brainstorm-turn` → 201 + user message + assistant message + skill_run + applied
- 相同 request_id → 200（幂等）
- 相同 request_id + 不同 content → 409
- 临时会话 turn_context_additions → 403
- 归档会话 → 409

**结构化结论**：
- `GET /sessions/{id}/conclusions` → 200 + list
- `GET /sessions/{id}/conclusions/{item_id}` → 200
- `POST /sessions/{id}/conclusions/{item_id}/confirm` → 200 + status=confirmed
- `PATCH /sessions/{id}/conclusions/{item_id}` → 200（content 更新）
- `PATCH` with wrong row_version → 409
- `DELETE /sessions/{id}/conclusions/{item_id}` → 200（discarded_at 设置）
- `GET /sessions/{id}/conclusions/{item_id}/revisions` → 200 + revision history
- `POST /sessions/{id}/conclusions/{item_id}/revisions/{rid}/adopt` → 200（item updated）
- `POST /sessions/{id}/conclusions/{item_id}/revisions/{rid}/reject` → 200（revision rejected）
- `POST /sessions/{id}/conclusions/{item_id}/resolve-clarification` → 200

**上下文**：
- `GET /sessions/{id}/context-selections` → 200
- `POST /sessions/{id}/context-selections` → 201
- `DELETE /sessions/{id}/context-selections/{sid}` → 200
- 临时会话 `POST` context → 403
- 跨项目资源 → 422

**结构化重试**：
- `POST /sessions/{id}/skill-runs/{rid}/retry-structured` → 200

**10B1-A API smoke（不改动 10B1-A 端点）**：
- `POST /brainstorm/sessions` → 201
- `GET /brainstorm/sessions` → 200
- `POST /brainstorm/sessions/{id}/skill-runs` → 201
- Phase 10A WorkOrder API → 200

### 6.5 通过测试的命令

```bash
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_brainstorm_conclusion_api.py -x -q
```

### 6.6 精确 git add

```bash
git add apps/api/schemas/brainstorm.py
git add apps/api/routers/brainstorm.py
git add apps/api/dependencies.py
git add tests/fakes/model_gateway.py
git add tests/integration/test_brainstorm_conclusion_api.py
```

### 6.7 聚焦 commit message

```
feat: expose brainstorm conclusion APIs
```

---

## 10B1-B Final Quality Gate

Task 6 完成后执行一次最终质量门（仅在 10B1-B 封板时执行一次）：

```bash
cd "D:/开发/reqpilot-phase10b1"

# 1. Alembic single-head
uv run --locked --default-index https://pypi.org/simple python -m alembic heads
# Expected: single head = 0016

# 2. Alembic current
uv run --locked --default-index https://pypi.org/simple python -m alembic current
# Expected: 0016 (head)

# 3. uv sync
uv sync --locked --default-index https://pypi.org/simple

# 4. Ruff Check
uv run --locked --default-index https://pypi.org/simple ruff check .

# 5. Ruff Format Check
uv run --locked --default-index https://pypi.org/simple ruff format --check .

# 6. 10B1-B 新增测试集合
uv run --locked --default-index https://pypi.org/simple python -m pytest \
  tests/unit/domain/brainstorm/test_conclusion_entity.py \
  tests/unit/domain/brainstorm/test_conclusion_state.py \
  tests/integration/test_conclusion_item_repository.py \
  tests/integration/test_conclusion_revision_repository.py \
  tests/integration/test_session_context_selection_repository.py \
  tests/integration/test_context_service.py \
  tests/integration/test_conclusion_service.py \
  tests/integration/test_brainstorm_turn_service.py \
  tests/integration/test_brainstorm_conclusion_api.py \
  -x -q

# 7. 全量非 real_model 回归（包括 10B1-A 测试）
uv run --locked --default-index https://pypi.org/simple python -m pytest \
  -k "not real_model" \
  --deselect="tests/external/" \
  -x -q

# 8. mypy（新增代码路径）
uv run --locked --default-index https://pypi.org/simple mypy \
  src/reqpilot/domain/brainstorm/conclusion_entity.py \
  src/reqpilot/domain/brainstorm/conclusion_state.py \
  src/reqpilot/domain/brainstorm/conclusion_repository.py \
  src/reqpilot/domain/brainstorm/source_ref_schemas.py \
  src/reqpilot/domain/brainstorm/context_entity.py \
  src/reqpilot/domain/brainstorm/context_repository.py \
  src/reqpilot/domain/enums.py \
  src/reqpilot/domain/errors.py \
  src/reqpilot/ai/skills/brainstorm_schemas.py \
  src/reqpilot/ai/skills/definitions.py \
  src/reqpilot/infrastructure/database/models/session_context_selection.py \
  src/reqpilot/infrastructure/database/models/structured_conclusion_item.py \
  src/reqpilot/infrastructure/database/models/structured_conclusion_revision.py \
  src/reqpilot/infrastructure/database/repositories/conclusion_item_repository.py \
  src/reqpilot/infrastructure/database/repositories/conclusion_revision_repository.py \
  src/reqpilot/infrastructure/database/repositories/session_context_selection_repository.py \
  src/reqpilot/infrastructure/database/unit_of_work.py \
  src/reqpilot/application/services/brainstorm_turn_service.py \
  src/reqpilot/application/services/conclusion_service.py \
  src/reqpilot/application/services/context_service.py \
  apps/api/schemas/brainstorm.py \
  apps/api/routers/brainstorm.py \
  apps/api/dependencies.py

# 不治理历史 mypy 基线

# 9. FastAPI/OpenAPI smoke
uv run --locked --default-index https://pypi.org/simple python -c "
from apps.api.main import app
# 验证 router 注册成功，不抛异常
routes = sorted(route.path for route in app.routes if hasattr(route, 'path'))
brainstorm_routes = [r for r in routes if 'brainstorm' in r]
print('Brainstorm routes:', brainstorm_routes)
assert any('brainstorm-turn' in r for r in brainstorm_routes)
assert any('conclusions' in r for r in brainstorm_routes)
assert any('context-selections' in r for r in brainstorm_routes)
print('OK: 10B1-B routes registered')
"

# 10. Phase 10A WorkOrder smoke
uv run --locked --default-index https://pypi.org/simple python -m pytest \
  tests/integration/test_brainstorm_api.py -x -q
# 验证 10B1-A 端点仍正常
```

---

## 10B1-B 最小可演示闭环

实施完成后通过 API 或测试证明：

1. 创建项目 BrainstormSession → `POST /brainstorm/sessions` → 201
2. 添加一个文档到默认上下文 → `POST /brainstorm/sessions/{id}/context-selections` → 201
3. 发送用户消息 → `POST /brainstorm/sessions/{id}/brainstorm-turn` → 201
4. 消息强制经过 requirement_brainstorm Skill → SkillRun.skill_name='requirement_brainstorm'
5. FakeModelGateway 返回自然语言回复和结构化增量 → assistant_reply + structured_delta
6. assistant message 被保存 → BrainstormMessageRead 中 role='assistant'
7. AI 建议结论被原子写入 → conclusion_updates 包含 applied item（status=ai_suggested）
8. 用户确认一条结论 → `POST /sessions/{id}/conclusions/{item_id}/confirm` → status=confirmed
9. 用户编辑一条结论 → `PATCH /sessions/{id}/conclusions/{item_id}` → content 更新
10. AI 尝试修改 confirmed item 时只产生候选 Revision → revision resolution_status=proposed，item unchanged
11. 用户采用候选 Revision → `POST /.../revisions/{rid}/adopt` → item updated
12. 用户拒绝候选 Revision → `POST /.../revisions/{rid}/reject` → revision → rejected
13. 用户解决一条待澄清结论 → `POST /.../resolve-clarification` → status=confirmed
14. 获取当前结论和完整 revision history → `GET /conclusions` + `GET /.../revisions`
15. structured output 失败时回复保留、结论不变 → reply saved, structured_update_status=failed
16. 单独 retry 后成功应用 → `POST /.../retry-structured` → applied
17. 临时 Session 无法添加项目上下文 → 403
18. 跨项目上下文读取被拒绝 → 422
19. Phase 10A WorkOrder API 仍正常 → `GET /projects/{pid}/work-orders` → 200
20. 10B1-A 端点仍正常 → `POST /brainstorm/sessions` → 201

---

## Commit Summary

| # | Commit Message | Files Changed |
|---|---------------|---------------|
| 1 | `feat: add structured brainstorm conclusion schema` | Migration 0016 + enums + errors + 3 ORM models |
| 2 | `feat: persist versioned brainstorm conclusions` | 3 domain entities + 3 repository protocols + source_ref schemas + conclusion state + 3 repository implementations + UoW + unit tests + integration tests |
| 3 | `feat: add controlled brainstorm context selection` | context entity + context repository protocol + context service + integration tests |
| 4 | `feat: process requirement brainstorm turns` | brainstorm schemas + definitions update + brainstorm turn service + integration tests |
| 5 | `feat: support conclusion decisions and extraction retry` | conclusion service + integration tests |
| 6 | `feat: expose brainstorm conclusion APIs` | API schemas + router + dependencies + fake gateway update + API integration tests + quality gate |

6 个 task，6 个聚焦 commit。

---

## 文档自检

- [x] 与已批准设计 `2026-07-31-phase-10b1-ai-requirement-assistant-design.md` v1.1 逐项核对
- [x] 只覆盖 10B1-B
- [x] 不包含 User Story
- [x] 不包含导出
- [x] 不包含 WorkOrder 快照
- [x] 不包含 React
- [x] 只规划三张新表（session_context_selections、structured_conclusion_items、structured_conclusion_revisions）
- [x] Migration 基于 0015（down_revision='0015'）
- [x] requirement_brainstorm 每轮强制执行（BrainstormTurnService.execute_turn 唯一路径）
- [x] assistant reply 与 structured delta 分离（独立 message + 独立 delta 校验和原子应用）
- [x] structured delta 原子更新（Phase 8 全量成功 commit / 失败 rollback）
- [x] confirmed item 不被 AI 静默覆盖（can_ai_overwrite=False → only proposal）
- [x] structured retry 不重复消息（retry_structured_extraction 复用已有 user/assistant messages）
- [x] default context 与 turn context 区分（SessionContextSelection + turn_context_additions/exclusions）
- [x] 临时 Session 不得读取项目资料（TemporarySessionContextForbiddenError → 403）
- [x] project isolation 后端强制（ContextService 验证资源归属）
- [x] source_refs 使用严格 Schema（Pydantic discriminated union，4 种子类型）
- [x] 所有接口和文件名来自真实代码
- [x] 所有类型和函数名一致
- [x] 每个任务都有 Consumes / Produces
- [x] 每个测试有准确命令
- [x] 每个实现步骤有准确代码或接口示例
- [x] 每个 Task 有精确 git add
- [x] 没有 git add .
- [x] 没有真实模型（全部使用 FakeModelGateway）
- [x] 没有固定 GLM-5.2（model_provider='fake'、model_name='stub'）
- [x] 没有依赖升级
- [x] 没有 uv.lock 修改
- [x] 没有 TBD
- [x] 没有 TODO
- [x] 没有占位符
- [x] 没有 "适当处理"、"类似前面" 等模糊语言
- [x] 任务数量 6 个
- [x] 全量测试只在最终质量门执行一次
- [x] 计划可由不了解上下文的工程师逐步执行
- [x] Migration 无循环 FK（current_revision_number 为 integer，非 FK）
- [x] downgrade 完整（DROP TABLE 三张表）
- [x] 不使用 streaming（10B1-B 为同步 API；streaming 留到 10B1-F）
- [x] JSONB 使用有边界（source_refs 仅存储 SourceRef[]，不存储完整文档内容）
- [x] 不自动检索 Qdrant（第一批不做自动检索/语义搜索/全项目 RAG）
- [x] partial unique index 约束已定义（session_context_selections 的 active resource 唯一性）
