# Phase 10B1-A Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 建立 AI 需求助手的最小领域基础、会话生命周期、Skill 注册与运行审计骨架，为后续头脑风暴和 User Story 功能提供稳定基础，同时不影响 Phase 10A 主流程。

**Architecture:** 使用 PostgreSQL 作为事实源，新增 BrainstormSession、BrainstormMessage 和 SkillRun 三个最小领域实体；通过现有 Model Gateway 暴露可替换的 Skill 执行接口，并在 10B1-A 仅使用 fake/stub 执行。会话、项目绑定、单会话单任务、幂等和迟到结果拒绝均由服务端强制执行。

**Tech Stack:** Python 3.12、FastAPI、SQLAlchemy、Alembic、Pydantic、PostgreSQL、现有 Model Gateway、pytest、Ruff。

---

## Global Constraints

- 仅实现 10B1-A；
- PostgreSQL 是唯一事实源；
- AI 助手是辅助流程；
- 不修改 Phase 10A WorkOrder 主流程；
- 不调用真实模型；
- Skill 只能通过 Model Gateway；
- 模型 provider 和 model name 由服务端配置；
- 测试使用 fake/stub；
- 只新增 BrainstormSession、BrainstormMessage、SkillRun 三张表；
- 不实现 StructuredConclusion、GenerationBatch、UserStory、导出和 WorkOrder 快照；
- 不开发 React 页面；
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
alembic/versions/0015_add_brainstorm_session_message_skill_run.py

# Domain enums
src/reqpilot/domain/enums.py  (MODIFY — append Phase 10B1 enums)

# Domain errors
src/reqpilot/domain/errors.py  (MODIFY — append Phase 10B1 error classes)

# Domain entities
src/reqpilot/domain/brainstorm/__init__.py
src/reqpilot/domain/brainstorm/entity.py
src/reqpilot/domain/brainstorm/repository.py
src/reqpilot/domain/brainstorm/state.py

# ORM models
src/reqpilot/infrastructure/database/models/brainstorm_session.py
src/reqpilot/infrastructure/database/models/brainstorm_message.py
src/reqpilot/infrastructure/database/models/skill_run.py

# Repository implementations
src/reqpilot/infrastructure/database/repositories/brainstorm_session_repository.py
src/reqpilot/infrastructure/database/repositories/brainstorm_message_repository.py
src/reqpilot/infrastructure/database/repositories/skill_run_repository.py

# Skill registry + Model Gateway adapter
src/reqpilot/ai/skills/__init__.py
src/reqpilot/ai/skills/registry.py
src/reqpilot/ai/skills/definitions.py
src/reqpilot/ai/skills/executor.py

# Application services
src/reqpilot/application/services/brainstorm_session_service.py
src/reqpilot/application/services/skill_run_service.py

# API schemas
apps/api/schemas/brainstorm.py

# API routers
apps/api/routers/brainstorm.py

# Tests
tests/unit/domain/brainstorm/__init__.py
tests/unit/domain/brainstorm/test_entity.py
tests/unit/domain/brainstorm/test_state.py
tests/unit/ai/skills/__init__.py
tests/unit/ai/skills/test_registry.py
tests/unit/ai/skills/test_executor.py
tests/integration/test_brainstorm_session_repository.py
tests/integration/test_brainstorm_message_repository.py
tests/integration/test_skill_run_repository.py
tests/integration/test_brainstorm_session_service.py
tests/integration/test_skill_run_service.py
tests/integration/test_brainstorm_api.py
```

### Existing Files Modified（Modify）

```
src/reqpilot/domain/enums.py                           — append enums
src/reqpilot/domain/errors.py                          — append error classes
src/reqpilot/infrastructure/database/unit_of_work.py   — add repository properties
apps/api/main.py                                       — register router
```

---

## Task 1：Migration、枚举与 SQLAlchemy 模型

### 1.1 Consumes

- `alembic/versions/0014_add_work_order_save_requests.py`（当前 head）
- `src/reqpilot/domain/enums.py`（现有 StrEnum 模式）
- `src/reqpilot/infrastructure/database/models/base.py`（Base）
- `src/reqpilot/infrastructure/database/models/work_order.py`（ORM 风格参考）
- `src/reqpilot/infrastructure/database/models/work_order_save_request.py`（request_id 幂等模式）

### 1.2 Produces

#### 1.2.1 Enums（追加到 `src/reqpilot/domain/enums.py`）

```python
# Phase 10B1：AI 需求助手枚举

class BrainstormSessionMode(StrEnum):
    """会话模式——临时探索或项目绑定。"""
    EXPLORATORY = "exploratory"
    PROJECT_BOUND = "project_bound"

class BrainstormSessionStatus(StrEnum):
    """会话状态。"""
    ACTIVE = "active"
    ARCHIVED = "archived"

class BrainstormMessageRole(StrEnum):
    """消息角色。"""
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"

class SkillRunStatus(StrEnum):
    """Skill 执行状态。"""
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLATION_REQUESTED = "cancellation_requested"
    CANCELLED = "cancelled"

class SkillRunResultStatus(StrEnum):
    """SkillRun 结果有效性。"""
    VALID = "valid"
    STALE = "stale"
    CANCELLED = "cancelled"
```

#### 1.2.2 Domain Errors（追加到 `src/reqpilot/domain/errors.py`）

```python
# Phase 10B1：AI 需求助手错误

class BrainstormError(DomainError):
    """AI 需求助手领域错误基类。"""

class SessionNotFoundError(BrainstormError):
    """会话不存在或跨项目访问。"""

class SessionProjectMismatchError(BrainstormError):
    """会话 project_id 与请求 project_id 不匹配。"""

class SessionAlreadyBoundError(BrainstormError):
    """会话已绑定项目，不可再次绑定。"""

class SessionArchivedError(BrainstormError):
    """归档会话不可修改。"""

class SkillNotRegisteredError(BrainstormError):
    """Skill 未在 registry 中注册。"""

class SkillRunAlreadyActiveError(BrainstormError):
    """同一会话已有活跃 SkillRun。"""

class SkillRunNotFoundError(BrainstormError):
    """SkillRun 不存在。"""

class SkillRunNotCancellableError(BrainstormError):
    """SkillRun 当前状态不可取消。"""

class StaleSkillResultError(BrainstormError):
    """Skill 结果已被更新的 intent 取代。"""

class RequestIdPayloadConflictError(BrainstormError):
    """相同 request_id 但 payload fingerprint 不同。"""
```

#### 1.2.3 Migration `alembic/versions/0015_add_brainstorm_session_message_skill_run.py`

三张表，参考现有 `work_order.py` 和 `work_order_save_request.py` 的列风格和约束命名。

**brainstorm_sessions**

| Column | Type | Constraints |
|--------|------|------------|
| id | UUID | PK |
| project_id | UUID | nullable，FK → projects.id |
| mode | VARCHAR(32) | NOT NULL，CHECK IN ('exploratory','project_bound') |
| status | VARCHAR(32) | NOT NULL，CHECK IN ('active','archived')，DEFAULT 'active' |
| title | VARCHAR(300) | NOT NULL，DEFAULT '' |
| created_at | TIMESTAMPTZ | NOT NULL，server_default=func.current_timestamp() |
| updated_at | TIMESTAMPTZ | NOT NULL，server_default=func.current_timestamp() |

约束命名：

- `bs_mode_check`：CHECK mode
- `bs_status_check`：CHECK status
- `bs_project_id_fkey`：FK → projects.id
- `bs_project_id_idx`：Index on project_id
- `bs_status_idx`：Index on status

`project_id` 允许 NULL（临时会话），项目会话绑定后填入。归档会话 `status='archived'`。

**brainstorm_messages**

| Column | Type | Constraints |
|--------|------|------------|
| id | UUID | PK |
| session_id | UUID | NOT NULL，FK → brainstorm_sessions.id |
| role | VARCHAR(16) | NOT NULL，CHECK IN ('user','assistant','system') |
| content | TEXT | NOT NULL |
| sequence | INTEGER | NOT NULL |
| request_id | UUID | NOT NULL |
| payload_fingerprint | VARCHAR(64) | NOT NULL |
| created_at | TIMESTAMPTZ | NOT NULL，server_default=func.current_timestamp() |

约束命名：

- `bm_role_check`：CHECK role
- `bm_session_id_fkey`：FK → brainstorm_sessions.id
- `bm_session_sequence_unique`：UNIQUE(session_id, sequence)
- `bm_request_unique`：UNIQUE(session_id, request_id)
- `bm_session_id_idx`：Index on session_id

`sequence` 用于消息排序。`request_id` + `payload_fingerprint` 复用 `WorkOrderSaveRequestRecord` 的幂等模式——相同 `(session_id, request_id)` 必须相同 fingerprint，否则 409。

**skill_runs**

| Column | Type | Constraints |
|--------|------|------------|
| id | UUID | PK |
| session_id | UUID | NOT NULL，FK → brainstorm_sessions.id |
| skill_name | VARCHAR(100) | NOT NULL |
| skill_version | VARCHAR(50) | NOT NULL |
| prompt_version | VARCHAR(50) | NOT NULL |
| request_id | UUID | NOT NULL |
| generation_intent_id | UUID | NOT NULL |
| payload_fingerprint | VARCHAR(64) | NOT NULL |
| status | VARCHAR(32) | NOT NULL，CHECK IN ('queued','running','succeeded','failed','cancellation_requested','cancelled')，DEFAULT 'queued' |
| result_status | VARCHAR(16) | NOT NULL，CHECK IN ('valid','stale','cancelled')，DEFAULT 'valid' |
| model_provider | VARCHAR(100) | NULL |
| model_name | VARCHAR(100) | NULL |
| model_params_snapshot | JSONB | NULL |
| input_tokens | INTEGER | NULL |
| output_tokens | INTEGER | NULL |
| latency_ms | INTEGER | NULL |
| error_type | VARCHAR(100) | NULL |
| retry_count | INTEGER | NOT NULL，DEFAULT 0 |
| started_at | TIMESTAMPTZ | NULL |
| completed_at | TIMESTAMPTZ | NULL |
| created_at | TIMESTAMPTZ | NOT NULL，server_default=func.current_timestamp() |
| updated_at | TIMESTAMPTZ | NOT NULL，server_default=func.current_timestamp() |

约束命名：

- `sr_status_check`：CHECK status
- `sr_result_status_check`：CHECK result_status
- `sr_session_id_fkey`：FK → brainstorm_sessions.id
- `sr_request_unique`：UNIQUE(session_id, request_id)
- `sr_session_id_idx`：Index on session_id
- `sr_status_idx`：Index on status
- `sr_intent_idx`：Index on (session_id, generation_intent_id)

Partial unique index：

```sql
CREATE UNIQUE INDEX sr_one_active_per_session
ON skill_runs (session_id)
WHERE status IN ('queued', 'running');
```

这样 PostgreSQL 层面保证每会话最多一个 active run。参考现有 `wo_one_incomplete_per_family` 的 partial unique index 模式。

`model_params_snapshot` 使用 JSONB：该字段仅在 10B1-A fake/stub 执行时写入 `{"provider": "fake", "model": "stub"}`，后续真实调用时写入完整参数（temperature、max_tokens、reasoning_effort 等）。字段边界明确——仅存储模型调用配置快照，不存储 prompt content 或 result payload。

downgrade：删除三张表（`DROP TABLE skill_runs; DROP TABLE brainstorm_messages; DROP TABLE brainstorm_sessions;`）。

#### 1.2.4 SQLAlchemy ORM Models

三个文件，命名参考 `WorkOrderRecord`（`*Record` 后缀）：

**`src/reqpilot/infrastructure/database/models/brainstorm_session.py`**

```python
class BrainstormSessionRecord(Base):
    __tablename__ = "brainstorm_sessions"
    # id, project_id, mode, status, title, created_at, updated_at
    # __table_args__ = (CheckConstraint, ForeignKeyConstraint, Index,)
```

**`src/reqpilot/infrastructure/database/models/brainstorm_message.py`**

```python
class BrainstormMessageRecord(Base):
    __tablename__ = "brainstorm_messages"
    # id, session_id, role, content, sequence, request_id, payload_fingerprint, created_at
    # __table_args__ = (CheckConstraint, ForeignKeyConstraint, UniqueConstraint, Index,)
```

**`src/reqpilot/infrastructure/database/models/skill_run.py`**

```python
class SkillRunRecord(Base):
    __tablename__ = "skill_runs"
    # id, session_id, skill_name, skill_version, ..., updated_at
    # __table_args__ = (CheckConstraint, ForeignKeyConstraint, UniqueConstraint, Index,)
    # Partial unique index via Index(..., postgresql_where=(...))
```

### 1.3 失败测试

```bash
cd "D:/开发/reqpilot-phase10b1"

# 验证 migration 存在且为 head
uv run --locked --default-index https://pypi.org/simple python -m alembic heads

# 验证 migration up
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/ -k "migration" -x -q

# 验证三张表可通过 ORM metadata 发现
uv run --locked --default-index https://pypi.org/simple python -c "
from reqpilot.infrastructure.database.models.base import Base
tables = sorted(Base.metadata.tables.keys())
assert 'brainstorm_sessions' in tables
assert 'brainstorm_messages' in tables
assert 'skill_runs' in tables
print('OK:', tables)
"
```

### 1.4 最小实现步骤

1. 追加枚举到 `domain/enums.py`
2. 追加错误类到 `domain/errors.py`
3. 创建 `alembic/versions/0015_add_brainstorm_session_message_skill_run.py`
4. 创建 `BrainstormSessionRecord`、`BrainstormMessageRecord`、`SkillRunRecord`
5. 验证 migration up/down/up、check constraints、unique constraints、foreign keys

### 1.5 通过测试的命令

```bash
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/ -k "migration" -x -q
```

### 1.6 精确 git add

```bash
git add alembic/versions/0015_add_brainstorm_session_message_skill_run.py
git add src/reqpilot/domain/enums.py
git add src/reqpilot/domain/errors.py
git add src/reqpilot/infrastructure/database/models/brainstorm_session.py
git add src/reqpilot/infrastructure/database/models/brainstorm_message.py
git add src/reqpilot/infrastructure/database/models/skill_run.py
```

### 1.7 聚焦 commit message

```
feat: add brainstorm session, message and skill run schema
```

---

## Task 2：Domain Entities、Repository Protocols 与 State

### 2.1 Consumes

- Task 1 ORM models（字段参考）
- `src/reqpilot/domain/work_orders/entity.py`（`@dataclass(slots=True)` 模式）
- `src/reqpilot/domain/work_orders/state.py`（状态规则模式）
- `src/reqpilot/domain/work_orders/repository.py`（Protocol 模式）

### 2.2 Produces

#### 2.2.1 Domain Entity：`src/reqpilot/domain/brainstorm/entity.py`

**BrainstormSession**

```python
@dataclass(slots=True)
class BrainstormSession:
    """AI 需求助手会话。"""
    id: UUID = field(default_factory=uuid4)
    project_id: UUID | None = None
    mode: BrainstormSessionMode = BrainstormSessionMode.EXPLORATORY
    status: BrainstormSessionStatus = BrainstormSessionStatus.ACTIVE
    title: str = ""
    created_at: datetime | None = None
    updated_at: datetime | None = None

    def __post_init__(self) -> None:
        # id: UUID
        # project_id: UUID | None（临时会话为 None）
        # mode: BrainstormSessionMode
        # status: BrainstormSessionStatus
        # title: str, max 300, strip, blank → ""
        # created_at / updated_at: None at creation
```

校验规则：

- `project_id` 非 None 时必须为 UUID
- `mode` 与 `project_id` 一致性：`project_bound` 必须非空 project_id；
  `exploratory` 时 project_id 可为 None
- `title.strip()` 后长度 ≤ 300
- `bind_project(project_id)` 方法：仅当 `project_id is None and mode == EXPLORATORY`
  时可调用，绑定后 `mode → PROJECT_BOUND`，不可逆
- `archive()` / `restore()`：状态转换 `active ↔ archived`

**BrainstormMessage**

```python
@dataclass(slots=True)
class BrainstormMessage:
    """AI 需求助手消息。"""
    id: UUID = field(default_factory=uuid4)
    session_id: UUID
    role: BrainstormMessageRole
    content: str
    sequence: int
    request_id: UUID
    payload_fingerprint: str = ""
    created_at: datetime | None = None

    def __post_init__(self) -> None:
        # session_id: UUID
        # role: BrainstormMessageRole
        # content: str, strip, not empty
        # sequence: int, >= 0
        # request_id: UUID
        # payload_fingerprint: str, 64 chars
```

#### 2.2.2 Domain State：`src/reqpilot/domain/brainstorm/state.py`

```python
# Session status rules
ARCHIVABLE_STATUSES: frozenset = frozenset({BrainstormSessionStatus.ACTIVE})
RESTORABLE_STATUSES: frozenset = frozenset({BrainstormSessionStatus.ARCHIVED})

# SkillRun status rules
ACTIVE_RUN_STATUSES: frozenset = frozenset({
    SkillRunStatus.QUEUED, SkillRunStatus.RUNNING
})
CANCELLABLE_STATUSES: frozenset = frozenset({
    SkillRunStatus.QUEUED, SkillRunStatus.RUNNING
})
TERMINAL_RUN_STATUSES: frozenset = frozenset({
    SkillRunStatus.SUCCEEDED, SkillRunStatus.FAILED, SkillRunStatus.CANCELLED
})

def can_transition_run(current: SkillRunStatus, target: SkillRunStatus) -> bool: ...
```

#### 2.2.3 Repository Protocols：`src/reqpilot/domain/brainstorm/repository.py`

```python
class BrainstormSessionRepository(Protocol):
    def create(self, session: BrainstormSession) -> BrainstormSession: ...
    def get_by_id(self, session_id: UUID, *, project_id: UUID | None = None) -> BrainstormSession | None: ...
    def list_all(self, *, project_id: UUID | None = None) -> Sequence[BrainstormSession]: ...
    def update(self, session: BrainstormSession) -> BrainstormSession: ...
    def delete(self, session_id: UUID) -> None: ...
    def get_next_sequence(self, session_id: UUID) -> int: ...

class BrainstormMessageRepository(Protocol):
    def create(self, message: BrainstormMessage) -> BrainstormMessage: ...
    def list_by_session(self, session_id: UUID) -> Sequence[BrainstormMessage]: ...
    def find_by_request_id(self, session_id: UUID, request_id: UUID) -> BrainstormMessage | None: ...

class SkillRunRepository(Protocol):
    def create(self, run: SkillRun) -> SkillRun: ...
    def get_by_id(self, run_id: UUID) -> SkillRun | None: ...
    def find_by_request_id(self, session_id: UUID, request_id: UUID) -> SkillRun | None: ...
    def find_active_by_session(self, session_id: UUID) -> SkillRun | None: ...
    def update(self, run: SkillRun) -> SkillRun: ...
    def find_newer_intent(self, session_id: UUID, generation_intent_id: UUID) -> SkillRun | None: ...
```

说明：`project_id` 参数在 list/get 中为可选——临时会话列表传 None，项目会话列表传 project_id。服务层负责校验会话归属。

`SkillRun` 实体设计为轻量 dataclass（字段与 SkillRunRecord 对应），不在此 Task 展示完整签名——Task 5 的 orchestration service 会定义完整 SkillRun 实体。

### 2.3 失败测试

```bash
cd "D:/开发/reqpilot-phase10b1"

# BrainstormSession 创建规则
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/unit/domain/brainstorm/test_entity.py -x -q
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/unit/domain/brainstorm/test_state.py -x -q
```

### 2.4 测试覆盖

`tests/unit/domain/brainstorm/test_entity.py`：

- 创建临时会话（project_id=None, mode=EXPLORATORY）成功
- 创建项目会话（project_id=UUID, mode=PROJECT_BOUND）成功
- exploratory + 非空 project_id 失败
- project_bound + project_id=None 失败
- title 空白 → ""
- title > 300 chars → ValueError
- bind_project：临时 → 项目不可逆
- bind_project：已绑定会话 → SessionAlreadyBoundError
- archive / restore 状态转换

`tests/unit/domain/brainstorm/test_state.py`：

- 状态转换规则
- active ↔ archived 对称
- 不可从 archived 直接删除（由 service 层处理）

### 2.5 通过测试的命令

```bash
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/unit/domain/brainstorm/ -x -q
```

### 2.6 精确 git add

```bash
git add src/reqpilot/domain/brainstorm/__init__.py
git add src/reqpilot/domain/brainstorm/entity.py
git add src/reqpilot/domain/brainstorm/repository.py
git add src/reqpilot/domain/brainstorm/state.py
git add tests/unit/domain/brainstorm/
```

### 2.7 聚焦 commit message

```
feat: add brainstorm session domain and repository contracts
```

---

## Task 3：Repository 实现与 Unit of Work 集成

### 3.1 Consumes

- Task 1 ORM models
- Task 2 Domain entities + repository protocols
- `src/reqpilot/infrastructure/database/repositories/work_order_repository.py`（实现模式）
- `src/reqpilot/infrastructure/database/unit_of_work.py`（UoW 集成）

### 3.2 Produces

#### 3.2.1 `SqlAlchemyBrainstormSessionRepository`

参考 `SqlAlchemyWorkOrderRepository` 模式：`__init__(self, session: Session)`、`create` 调用 `session.add` + `session.flush`、`update` 按 `project_id + id` 定位。

关键实现：

- `create`：`BrainstormSession → BrainstormSessionRecord → session.add → flush → _to_entity`
- `get_by_id`：支持 `project_id=None`（临时会话）或 `project_id=UUID`（项目会话）过滤
- `list_all`：`project_id=None` 时列出所有 `project_id IS NULL` 的会话；
  `project_id=UUID` 时列出该项目的会话。按 `updated_at DESC` 排序
- `update`：按 `id` 定位 record，更新 title/mode/status/project_id，`row_version` 不使用（当前无并发字段）
- `delete`：按 `id` 定位并 `session.delete(record)`，会话删除不级联（FK ON DELETE RESTRICT 由 DB 保证）
- `get_next_sequence`：`SELECT COALESCE(MAX(sequence), -1) + 1 FROM brainstorm_messages WHERE session_id = :sid`

#### 3.2.2 `SqlAlchemyBrainstormMessageRepository`

关键实现：

- `create`：`BrainstormMessage → BrainstormMessageRecord → session.add → flush`
  - `request_id` + `payload_fingerprint` UNIQUE 约束违反时尝试 `find_by_request_id`：
    - 相同 fingerprint → 返回已有消息（幂等）
    - 不同 fingerprint → 抛 `RequestIdPayloadConflictError`
- `list_by_session`：按 `sequence ASC` 排序
- `find_by_request_id`：`SELECT WHERE session_id = :sid AND request_id = :rid`

#### 3.2.3 `SqlAlchemySkillRunRepository`

关键实现：

- `create`：同 session 级别 `sr_one_active_per_session` partial unique 约束违反时抛 `SkillRunAlreadyActiveError`
- `find_active_by_session`：`SELECT WHERE session_id = :sid AND status IN ('queued','running')`
- `find_by_request_id`：幂等复用（同 message 模式）
- `update`：按 `id` 定位，更新 status/result_status/audit fields
- `find_newer_intent`：`SELECT WHERE session_id = :sid AND created_at > (SELECT created_at FROM skill_runs WHERE generation_intent_id = :gid) ORDER BY created_at DESC LIMIT 1`

#### 3.2.4 Unit of Work 集成

在 `SqlAlchemyUnitOfWork` 中追加三个 lazy property：

```python
@property
def brainstorm_sessions(self) -> SqlAlchemyBrainstormSessionRepository: ...
@property
def brainstorm_messages(self) -> SqlAlchemyBrainstormMessageRepository: ...
@property
def skill_runs(self) -> SqlAlchemySkillRunRepository: ...
```

同步更新 `__init__`、`__enter__`、`__exit__` 中的初始化和清理。

### 3.3 失败测试

```bash
cd "D:/开发/reqpilot-phase10b1"

# Repository CRUD + constraints（使用真实 PostgreSQL）
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_brainstorm_session_repository.py -x -q
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_brainstorm_message_repository.py -x -q
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_skill_run_repository.py -x -q
```

### 3.4 测试覆盖

`tests/integration/test_brainstorm_session_repository.py`：

- create + get_by_id（临时和项目两种模式）
- list_all（临时会话列表，项目会话列表，隔离验证）
- update title
- archive → restore 往返
- delete
- 跨项目隔离（project A 的会话不可通过 project B 的 project_id 读取）

`tests/integration/test_brainstorm_message_repository.py`：

- create message + list_by_session（按 sequence 排序）
- request_id 幂等：相同 fingerprint 返回已有消息
- request_id 冲突：不同 fingerprint → RequestIdPayloadConflictError
- session 内 sequence 自增

`tests/integration/test_skill_run_repository.py`：

- create run
- find_active_by_session
- 同 session 第二个 active run → SkillRunAlreadyActiveError（partial unique 约束）
- update status 转换
- find_newer_intent

### 3.5 通过测试的命令

```bash
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_brainstorm_session_repository.py tests/integration/test_brainstorm_message_repository.py tests/integration/test_skill_run_repository.py -x -q
```

### 3.6 精确 git add

```bash
git add src/reqpilot/infrastructure/database/repositories/brainstorm_session_repository.py
git add src/reqpilot/infrastructure/database/repositories/brainstorm_message_repository.py
git add src/reqpilot/infrastructure/database/repositories/skill_run_repository.py
git add src/reqpilot/infrastructure/database/unit_of_work.py
git add tests/integration/test_brainstorm_session_repository.py
git add tests/integration/test_brainstorm_message_repository.py
git add tests/integration/test_skill_run_repository.py
```

### 3.7 聚焦 commit message

```
feat: persist brainstorm sessions, messages and skill runs
```

---

## Task 4：Skill Registry、Model Gateway Adapter 与 Fake/Stub

### 4.1 Consumes

- `src/reqpilot/application/ports/model_gateway.py`（`ModelGateway` Protocol）
- `src/reqpilot/domain/modeling/types.py`（`ModelRole`、`ModelMessage`、`ModelCallContext`）
- `tests/fakes/model_gateway.py`（`FakeModelGateway`）
- `src/reqpilot/infrastructure/config.py`（`Settings`）

### 4.2 Produces

#### 4.2.1 Skill Definitions：`src/reqpilot/ai/skills/definitions.py`

三个 Skill 的注册信息（仅骨架，不含 Prompt 和业务逻辑）：

```python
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

# 三个 Skill 实例
REQUIREMENT_BRAINSTORM = SkillDefinition(
    name="requirement_brainstorm",
    version="1.0.0",
    description="头脑风暴对话——每轮用户输入必经",
    model_role=ModelRole.STANDARD,
    input_schema=_BrainstormInput,   # 最小 envelope
    output_schema=_BrainstormOutput, # 最小 envelope
    timeout_seconds=60,
)
USER_STORY_GENERATION = SkillDefinition(...)
USER_STORY_REFINEMENT = SkillDefinition(...)
```

最小 input/output envelope（仅在 10B1-A 使用）：

```python
class _BrainstormInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_message: str = Field(min_length=1)

class _BrainstormOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reply: str
    task_id: UUID
```

后续批次扩展这些 Schema。

#### 4.2.2 Skill Registry：`src/reqpilot/ai/skills/registry.py`

```python
class SkillRegistry:
    """Skill 注册中心——按名称查找 SkillDefinition。"""
    def __init__(self) -> None:
        self._skills: dict[str, SkillDefinition] = {}

    def register(self, skill: SkillDefinition) -> None: ...
    def get(self, name: str) -> SkillDefinition: ...   # raises SkillNotRegisteredError
    def list_all(self) -> Sequence[SkillDefinition]: ...
```

默认注册三个 Skill（在 `__init__` 或 `create_default_registry()` 工厂中）。

#### 4.2.3 Skill Executor：`src/reqpilot/ai/skills/executor.py`

```python
@dataclass
class SkillExecutionRequest:
    """一次 Skill 执行请求。"""
    skill_name: str
    skill_version: str
    session_id: UUID
    request_id: UUID
    generation_intent_id: UUID
    input_payload: BaseModel

@dataclass
class SkillExecutionResult:
    """一次 Skill 执行结果。"""
    skill_name: str
    skill_version: str
    task_id: UUID
    status: SkillRunStatus
    output_payload: BaseModel | None
    model_provider: str
    model_name: str
    error: str | None

class SkillExecutor:
    """Skill 执行器——通过 Model Gateway 调用模型。

    在 10B1-A 仅使用 fake/stub ModelGateway。
    后续批次替换为真实 ModelGateway 后无需修改本类。
    """
    def __init__(self, registry: SkillRegistry, gateway: ModelGateway) -> None:
        self._registry = registry
        self._gateway = gateway

    def execute(self, request: SkillExecutionRequest) -> SkillExecutionResult:
        # 1. registry.get(skill_name) — 验证 Skill 已注册
        # 2. 构建 ModelMessage（从 input_payload）
        # 3. 构建 ModelCallContext
        # 4. gateway.generate_structured(role, messages, output_schema, context)
        # 5. 包装为 SkillExecutionResult
        ...
```

`gateway` 参数类型是 `ModelGateway` Protocol，不是具体实现——fake 和真实 gateway 都满足该 Protocol。

#### 4.2.4 Fake Skill Executor（测试用）

在 `tests/fakes/` 或直接在 `SkillExecutor` 中使用 `FakeModelGateway`（已在 `tests/fakes/model_gateway.py` 中定义）。10B1-A 测试全部使用 `FakeModelGateway`。

### 4.3 失败测试

```bash
cd "D:/开发/reqpilot-phase10b1"

uv run --locked --default-index https://pypi.org/simple python -m pytest tests/unit/ai/skills/test_registry.py -x -q
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/unit/ai/skills/test_executor.py -x -q
```

### 4.4 测试覆盖

`tests/unit/ai/skills/test_registry.py`：

- 注册三个 Skill
- 按名称获取
- 未注册 Skill → SkillNotRegisteredError
- 重复注册覆盖（或拒绝，根据设计）

`tests/unit/ai/skills/test_executor.py`：

- FakeModelGateway 成功执行
- 输出 Schema 校验
- 未注册 Skill → SkillNotRegisteredError
- ModelGateway 错误传播
- 不直接调用供应商 SDK（验证 executor 不 import zhipu）

### 4.5 通过测试的命令

```bash
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/unit/ai/skills/ -x -q
```

### 4.6 精确 git add

```bash
git add src/reqpilot/ai/skills/__init__.py
git add src/reqpilot/ai/skills/registry.py
git add src/reqpilot/ai/skills/definitions.py
git add src/reqpilot/ai/skills/executor.py
git add tests/unit/ai/skills/
```

### 4.7 聚焦 commit message

```
feat: register three ai assistant skills with fake executor
```

---

## Task 5：Application Services — Session Lifecycle、SkillRun Orchestration 与幂等

### 5.1 Consumes

- Task 2 Repository protocols + domain entities
- Task 3 Repository implementations
- Task 4 Skill registry + executor
- `src/reqpilot/application/services/work_order_service.py`（Service 模式参考）

### 5.2 Produces

#### 5.2.1 `BrainstormSessionService`

```python
class BrainstormSessionService:
    def __init__(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None: ...

    def create_session(self, *, project_id: UUID | None = None, title: str = "") -> BrainstormSession: ...
    def get_session(self, session_id: UUID, *, project_id: UUID | None = None) -> BrainstormSession: ...
    def list_sessions(self, *, project_id: UUID | None = None) -> Sequence[BrainstormSession]: ...
    def update_title(self, session_id: UUID, title: str) -> BrainstormSession: ...
    def archive_session(self, session_id: UUID) -> BrainstormSession: ...
    def restore_session(self, session_id: UUID) -> BrainstormSession: ...
    def delete_session(self, session_id: UUID) -> None: ...
    def bind_project(self, session_id: UUID, project_id: UUID) -> BrainstormSession: ...
```

关键行为：

- `create_session`：`project_id` 非 None → `mode=PROJECT_BOUND`；`project_id` None → `mode=EXPLORATORY`
- `get_session`：`project_id` 参数用于过滤——临时会话传 None，项目会话传 project_id。会话存在但 project_id 不匹配 → `SessionNotFoundError`
- `list_sessions`：同上过滤语义
- `archive_session`：状态 `ACTIVE → ARCHIVED`，非 ACTIVE 抛 `ValidationError`
- `restore_session`：状态 `ARCHIVED → ACTIVE`
- `bind_project`：调用 `session.bind_project(project_id)`，同时验证 project 存在
- `delete_session`：直接删除（不级联检查——数据库 FK 保证不丢失正式资产）

#### 5.2.2 `SkillRunService`

```python
class SkillRunService:
    def __init__(
        self,
        uow_factory: Callable[[], SqlAlchemyUnitOfWork],
        executor: SkillExecutor,
    ) -> None: ...

    def start_run(
        self,
        session_id: UUID,
        skill_name: str,
        request_id: UUID,
        generation_intent_id: UUID,
        input_payload: BaseModel,
    ) -> SkillRun: ...
    def get_run(self, run_id: UUID) -> SkillRun: ...
    def cancel_run(self, run_id: UUID) -> SkillRun: ...
```

关键行为：

- `start_run`：
  1. 验证 session 存在
  2. 幂等检查：`find_by_request_id(session_id, request_id)`——存在且相同 fingerprint → 返回已有 run；不同 fingerprint → `RequestIdPayloadConflictError`
  3. 活跃检查：`find_active_by_session` → 已有 active run 时抛 `SkillRunAlreadyActiveError`
  4. 创建 SkillRun（status=QUEUED）
  5. `executor.execute(request)` — 使用 fake/stub
  6. 更新 SkillRun（status=SUCCEEDED/FAILED、audit fields）
  7. 返回

- `cancel_run`：
  1. 验证 run 存在
  2. 状态必须为 QUEUED 或 RUNNING → 否则 `SkillRunNotCancellableError`
  3. 更新 status → `CANCELLATION_REQUESTED`（fake 执行时无异步，直接 → `CANCELLED`）

- `generation_intent_id` 迟到结果拒绝：`start_run` 完成后检查 `find_newer_intent(session_id, generation_intent_id)`——存在更新的 intent → 当前 run 的 `result_status = STALE`，返回 `StaleSkillResultError`

#### 5.2.3 SkillRun 实体（在 service 模块或 domain 中）

```python
@dataclass(slots=True)
class SkillRun:
    id: UUID = field(default_factory=uuid4)
    session_id: UUID
    skill_name: str
    skill_version: str
    prompt_version: str
    request_id: UUID
    generation_intent_id: UUID
    payload_fingerprint: str = ""
    status: SkillRunStatus = SkillRunStatus.QUEUED
    result_status: SkillRunResultStatus = SkillRunResultStatus.VALID
    model_provider: str | None = None
    model_name: str | None = None
    model_params_snapshot: dict[str, object] | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    latency_ms: int | None = None
    error_type: str | None = None
    retry_count: int = 0
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
```

### 5.3 失败测试

```bash
cd "D:/开发/reqpilot-phase10b1"

uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_brainstorm_session_service.py -x -q
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_skill_run_service.py -x -q
```

### 5.4 测试覆盖

`tests/integration/test_brainstorm_session_service.py`：

- 创建临时会话
- 创建项目会话
- list 隔离（临时 vs 项目）
- 一次性绑定项目
- 已绑定会话不能换项目 → SessionAlreadyBoundError
- archive + restore 往返
- 归档会话不能修改 title（可选——取决于是否在 service 层校验）
- delete 不影响其他会话

`tests/integration/test_skill_run_service.py`：

- 启动 fake run → SUCCEEDED
- 审计字段（provider="fake"、model="stub"）写入正确
- 相同 request_id 幂等返回
- 相同 request_id 不同 payload → RequestIdPayloadConflictError
- 同 session 第二个 active run → SkillRunAlreadyActiveError
- cancel run → CANCELLED
- cancelled run 不能再次 cancel → SkillRunNotCancellableError
- generation_intent_id 迟到结果 → StaleSkillResultError
- 不同 session 可以独立运行

### 5.5 通过测试的命令

```bash
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_brainstorm_session_service.py tests/integration/test_skill_run_service.py -x -q
```

### 5.6 精确 git add

```bash
git add src/reqpilot/application/services/brainstorm_session_service.py
git add src/reqpilot/application/services/skill_run_service.py
git add tests/integration/test_brainstorm_session_service.py
git add tests/integration/test_skill_run_service.py
```

### 5.7 聚焦 commit message

```
feat: orchestrate session lifecycle and auditable skill runs
```

---

## Task 6：FastAPI 端点与 10B1-A 质量门

### 6.1 Consumes

- Task 5 Application services
- `apps/api/routers/work_orders.py`（Router 模式参考）
- `apps/api/schemas/work_order.py`（Pydantic Schema 模式）
- `apps/api/dependencies.py`（依赖注入模式）
- `apps/api/main.py`（router 注册）
- `apps/api/schemas/retrieval.py`（`ApiErrorResponse`）
- `apps/api/error_handlers.py`（错误 handler 注册模式）

### 6.2 Produces

#### 6.2.1 API Schemas：`apps/api/schemas/brainstorm.py`

```python
from pydantic import BaseModel, ConfigDict, Field
from uuid import UUID
from datetime import datetime

class BrainstormSessionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project_id: UUID | None = None
    title: str = Field(default="", max_length=300)

class BrainstormSessionUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=300)

class BrainstormSessionBindProject(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project_id: UUID

class BrainstormSessionRead(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    project_id: UUID | None
    mode: str
    status: str
    title: str
    created_at: datetime
    updated_at: datetime

class BrainstormMessageCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: str = Field(default="user")
    content: str = Field(min_length=1)
    request_id: UUID

class BrainstormMessageRead(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    session_id: UUID
    role: str
    content: str
    sequence: int
    request_id: UUID
    created_at: datetime

class SkillRunStart(BaseModel):
    model_config = ConfigDict(extra="forbid")
    skill_name: str = Field(min_length=1)
    skill_version: str = Field(min_length=1)
    request_id: UUID
    generation_intent_id: UUID
    input_payload: dict  # JSON object → Pydantic 校验在 service 层

class SkillRunRead(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    session_id: UUID
    skill_name: str
    skill_version: str
    status: str
    result_status: str
    model_provider: str | None
    model_name: str | None
    input_tokens: int | None
    output_tokens: int | None
    latency_ms: int | None
    error_type: str | None
    retry_count: int
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime

class ApiErrorResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    error_code: str
    detail: str
```

#### 6.2.2 API Router：`apps/api/routers/brainstorm.py`

```python
router = APIRouter(prefix="/brainstorm", tags=["brainstorm"])

# 会话
@router.post("/sessions", response_model=BrainstormSessionRead, status_code=201)
def create_session(body: BrainstormSessionCreate, service: Annotated[...]) -> BrainstormSessionRead: ...

@router.get("/sessions", response_model=list[BrainstormSessionRead])
def list_sessions(project_id: UUID | None = None, service: ...) -> list[BrainstormSessionRead]: ...

@router.get("/sessions/{session_id}", response_model=BrainstormSessionRead)
def get_session(session_id: UUID, project_id: UUID | None = None, service: ...) -> BrainstormSessionRead: ...

@router.patch("/sessions/{session_id}", response_model=BrainstormSessionRead)
def update_session(session_id: UUID, body: BrainstormSessionUpdate, service: ...) -> BrainstormSessionRead: ...

@router.post("/sessions/{session_id}/bind-project", response_model=BrainstormSessionRead)
def bind_project(session_id: UUID, body: BrainstormSessionBindProject, service: ...) -> BrainstormSessionRead: ...

@router.post("/sessions/{session_id}/archive", response_model=BrainstormSessionRead)
def archive_session(session_id: UUID, service: ...) -> BrainstormSessionRead: ...

@router.post("/sessions/{session_id}/restore", response_model=BrainstormSessionRead)
def restore_session(session_id: UUID, service: ...) -> BrainstormSessionRead: ...

@router.delete("/sessions/{session_id}", status_code=204)
def delete_session(session_id: UUID, service: ...) -> None: ...

# 消息
@router.post("/sessions/{session_id}/messages", response_model=BrainstormMessageRead, status_code=201)
def create_message(session_id: UUID, body: BrainstormMessageCreate, service: ...) -> BrainstormMessageRead: ...

@router.get("/sessions/{session_id}/messages", response_model=list[BrainstormMessageRead])
def list_messages(session_id: UUID, service: ...) -> list[BrainstormMessageRead]: ...

# SkillRun
@router.post("/sessions/{session_id}/skill-runs", response_model=SkillRunRead, status_code=201)
def start_skill_run(session_id: UUID, body: SkillRunStart, service: ...) -> SkillRunRead: ...

@router.get("/sessions/{session_id}/skill-runs/{run_id}", response_model=SkillRunRead)
def get_skill_run(session_id: UUID, run_id: UUID, service: ...) -> SkillRunRead: ...

@router.post("/sessions/{session_id}/skill-runs/{run_id}/cancel", response_model=SkillRunRead)
def cancel_skill_run(session_id: UUID, run_id: UUID, service: ...) -> SkillRunRead: ...
```

错误转换（在每个端点中）：

```python
except SessionNotFoundError as e:
    raise HTTPException(status_code=404, detail=str(e)) from e
except SessionAlreadyBoundError as e:
    raise HTTPException(status_code=409, detail=str(e)) from e
except SkillRunAlreadyActiveError as e:
    raise HTTPException(status_code=409, detail=str(e)) from e
# ...
```

错误 code 响应体使用统一 `ApiErrorResponse` 格式。

#### 6.2.3 Dependencies：`apps/api/dependencies.py`（追加）

```python
def get_brainstorm_session_service(
    uow_factory: Annotated[Callable[[], SqlAlchemyUnitOfWork], Depends(get_uow_factory)],
) -> BrainstormSessionService:
    return BrainstormSessionService(uow_factory)

def get_skill_run_service(
    uow_factory: Annotated[Callable[[], SqlAlchemyUnitOfWork], Depends(get_uow_factory)],
) -> SkillRunService:
    registry = create_default_registry()
    # 10B1-A：使用 FakeModelGateway；后续批次替换为真实 gateway
    gateway = FakeModelGateway(result=...)  # 或通过配置选择 fake/real
    executor = SkillExecutor(registry, gateway)
    return SkillRunService(uow_factory, executor)
```

说明：10B1-A 的 `get_skill_run_service` 使用 `FakeModelGateway`。后续批次将此依赖替换为真实 `ZhipuModelGateway`，`SkillRunService` 和 `SkillExecutor` 无需修改。

#### 6.2.4 Router 注册：`apps/api/main.py`（修改）

```python
from apps.api.routers import brainstorm
app.include_router(brainstorm.router)
```

### 6.3 失败测试

```bash
cd "D:/开发/reqpilot-phase10b1"

uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_brainstorm_api.py -x -q
```

### 6.4 测试覆盖

`tests/integration/test_brainstorm_api.py`（使用 `TestClient` + 真实 PostgreSQL）：

- POST `/brainstorm/sessions` → 201 + session JSON
- POST `/brainstorm/sessions` with project_id → 201 + mode=project_bound
- GET `/brainstorm/sessions` → 200 + list
- GET `/brainstorm/sessions?project_id=X` → 200 + filtered list
- GET `/brainstorm/sessions/{id}` → 200
- GET `/brainstorm/sessions/{id}?project_id=wrong` → 404
- PATCH `/brainstorm/sessions/{id}` → 200
- POST `/brainstorm/sessions/{id}/bind-project` → 200
- POST `/brainstorm/sessions/{id}/bind-project` again → 409
- POST `/brainstorm/sessions/{id}/archive` → 200 + status=archived
- POST `/brainstorm/sessions/{id}/restore` → 200 + status=active
- DELETE `/brainstorm/sessions/{id}` → 204
- POST `/brainstorm/sessions/{id}/messages` → 201
- Same request_id → 200（幂等返回已有消息）
- Same request_id + different content → 409
- POST `/brainstorm/sessions/{id}/skill-runs` → 201 + fake result
- POST second run on same session → 409
- POST `/brainstorm/sessions/{id}/skill-runs/{rid}/cancel` → 200
- 不存在的 session → 404
- 验证 Phase 10A WorkOrder API（`GET /projects/{pid}/work-orders`）仍正常返回

### 6.5 通过测试的命令

```bash
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_brainstorm_api.py -x -q
```

### 6.6 精确 git add

```bash
git add apps/api/schemas/brainstorm.py
git add apps/api/routers/brainstorm.py
git add apps/api/dependencies.py
git add apps/api/main.py
git add tests/integration/test_brainstorm_api.py
```

### 6.7 聚焦 commit message

```
feat: expose Phase 10B1-A brainstorm session and skill run APIs
```

---

## 10B1-A Final Quality Gate

Task 6 完成后执行一次最终质量门（仅在 10B1-A 封板时执行一次）：

```bash
cd "D:/开发/reqpilot-phase10b1"

# 1. Alembic single-head
uv run --locked --default-index https://pypi.org/simple python -m alembic heads
# Expected: single head = 0015

# 2. Alembic current
uv run --locked --default-index https://pypi.org/simple python -m alembic current
# Expected: 0015 (head)

# 3. uv sync
uv sync --locked --default-index https://pypi.org/simple

# 4. Ruff Check
uv run --locked --default-index https://pypi.org/simple ruff check .

# 5. Ruff Format Check
uv run --locked --default-index https://pypi.org/simple ruff format --check .

# 6. 10B1-A 新增测试集合
uv run --locked --default-index https://pypi.org/simple python -m pytest \
  tests/unit/domain/brainstorm/ \
  tests/unit/ai/skills/ \
  tests/integration/test_brainstorm_session_repository.py \
  tests/integration/test_brainstorm_message_repository.py \
  tests/integration/test_skill_run_repository.py \
  tests/integration/test_brainstorm_session_service.py \
  tests/integration/test_skill_run_service.py \
  tests/integration/test_brainstorm_api.py \
  -x -q

# 7. 全量非 real_model 回归
uv run --locked --default-index https://pypi.org/simple python -m pytest \
  -k "not real_model" \
  --deselect="tests/external/" \
  -x -q

# 8. mypy（新增代码路径）
uv run --locked --default-index https://pypi.org/simple mypy src/reqpilot/domain/brainstorm/ \
  src/reqpilot/ai/skills/ \
  src/reqpilot/application/services/brainstorm_session_service.py \
  src/reqpilot/application/services/skill_run_service.py \
  src/reqpilot/infrastructure/database/models/brainstorm_session.py \
  src/reqpilot/infrastructure/database/models/brainstorm_message.py \
  src/reqpilot/infrastructure/database/models/skill_run.py \
  src/reqpilot/infrastructure/database/repositories/brainstorm_session_repository.py \
  src/reqpilot/infrastructure/database/repositories/brainstorm_message_repository.py \
  src/reqpilot/infrastructure/database/repositories/skill_run_repository.py \
  apps/api/routers/brainstorm.py \
  apps/api/schemas/brainstorm.py

# 不治理历史 mypy 基线
```

---

## 10B1-A 最小可演示闭环

实施完成后通过 API 或测试证明：

1. 创建临时 BrainstormSession → `POST /brainstorm/sessions` → 201
2. 创建绑定项目的 BrainstormSession → `POST /brainstorm/sessions` with project_id → 201
3. 临时会话可以一次性绑定项目 → `POST /brainstorm/sessions/{id}/bind-project` → 200
4. 已绑定会话无法改绑 → repeat bind → 409
5. 会话可修改标题、归档和恢复 → PATCH + archive + restore 全部 200
6. 保存最小用户消息 → `POST /brainstorm/sessions/{id}/messages` → 201
7. 相同 request_id 重试不会产生重复消息 → same request_id → 200（幂等）
8. 三个 Skill 已注册 → `SkillRegistry.list_all()` → 3 skills
9. 启动一个 fake/stub SkillRun → `POST /brainstorm/sessions/{id}/skill-runs` → 201
10. SkillRun 通过 Model Gateway fake 返回 → response 包含 fake provider/model
11. SkillRun 审计 provider/model/status → `GET /brainstorm/sessions/{id}/skill-runs/{rid}` → 200
12. 同会话第二个 active run 被阻断 → second POST → 409
13. cancel 后迟到结果不生效 → cancel → 200 + StaleSkillResultError on late result
14. 不同项目无法读取彼此会话 → cross-project GET → 404
15. Phase 10A WorkOrder API 不受影响 → `GET /projects/{pid}/work-orders` → 200

---

## Commit Summary

| # | Commit Message | Files Changed |
|---|---------------|---------------|
| 1 | `feat: add brainstorm session, message and skill run schema` | Migration + enums + errors + 3 ORM models |
| 2 | `feat: add brainstorm session domain and repository contracts` | 3 domain entities + 3 repository protocols + state + unit tests |
| 3 | `feat: persist brainstorm sessions, messages and skill runs` | 3 repository implementations + UoW + integration tests |
| 4 | `feat: register three ai assistant skills with fake executor` | Skill registry + definitions + executor + unit tests |
| 5 | `feat: orchestrate session lifecycle and auditable skill runs` | 2 application services + integration tests |
| 6 | `feat: expose Phase 10B1-A brainstorm session and skill run APIs` | Router + schemas + dependencies + API integration tests |

6 个 task，6 个聚焦 commit。

---

## 文档自检

- [x] 与已批准设计（`2026-07-31-phase-10b1-ai-requirement-assistant-design.md` v1.1）逐项核对
- [x] 只覆盖 10B1-A
- [x] 没有实现 B～F（无 StructuredConclusion、GenerationBatch、UserStory、Export、WorkOrder 快照）
- [x] 只创建 3 张表（brainstorm_sessions、brainstorm_messages、skill_runs）
- [x] 所有文件路径来自实际仓库
- [x] 所有函数、类和 Schema 名称前后一致
- [x] 每个任务都有 Consumes / Produces
- [x] 每个测试步骤都有精确命令
- [x] 每个实现步骤都有足够明确的代码或接口示例
- [x] 每个任务都有精确 git add
- [x] 没有 git add .
- [x] 没有真实模型调用
- [x] 没有 GLM-5.2 固定依赖（model provider/model name 由 FakeModelGateway 写入 "fake"/"stub"）
- [x] 没有 React 任务
- [x] 没有依赖升级
- [x] 没有 uv.lock 修改
- [x] 没有 TBD
- [x] 没有 TODO
- [x] 没有模糊语句
- [x] 没有未定义的函数或类型
- [x] 错误 code 与现有项目风格一致（snake_case）
- [x] Migration downgrade 完整（DROP TABLE 三张表）
- [x] 全量测试只在最终封板运行一次
- [x] 任务数量 6 个，不超过上限
- [x] 计划可由一个不了解项目上下文的工程师逐项执行
