# Phase 10A-1 实施计划：工作单基础

## 0. 基线

- 分支：`phase-10a-requirement-work-order`
- HEAD：`a6a117d`
- Alembic heads：`0007`（`0007_add_project_goal_tags_extend_status.py`，revises `0006`）
- 下一 migration：`0008`

## 1. 新增领域对象

### 1.1 WorkOrderPhase（阶段）

```python
class WorkOrderPhase(StrEnum):
    DOCUMENT_PREPARATION = "document_preparation"   # 文档准备
    AI_REVIEW = "ai_review"                         # AI 需求评审
    HUMAN_REVIEW = "human_review"                   # 人工审核
    REQUIREMENT_REGISTRATION = "requirement_registration"  # 需求登记
```

阶段描述用户当前所在业务节点，解锁顺序固定：①→②→③→④。创建时默认为 `DOCUMENT_PREPARATION`。

### 1.2 WorkOrderStatus（状态）

```python
class WorkOrderStatus(StrEnum):
    DRAFT = "draft"                                           # 草稿
    AI_REVIEW_QUEUED = "ai_review_queued"                     # AI 评审排队中
    AI_REVIEW_RUNNING = "ai_review_running"                   # AI 评审执行中
    AI_REVIEW_PENDING_CONFIRMATION = "ai_review_pending_confirmation"  # AI 评审结果待确认
    AWAITING_HUMAN_REVIEW = "awaiting_human_review"           # 待人工审核
    HUMAN_REVIEW_IN_PROGRESS = "human_review_in_progress"     # 人工审核中
    REGISTRATION_IN_PROGRESS = "registration_in_progress"     # 需求登记中
    REGISTRATION_FAILED = "registration_failed"               # 需求登记失败
    COMPLETED = "completed"                                   # 已完成
    CANCELLING = "cancelling"                                 # 取消中
    CANCELLED = "cancelled"                                   # 已作废
    CANCEL_FAILED = "cancel_failed"                           # 作废失败
```

状态描述当前阶段的执行或异常情况。10A-1 只使用 `DRAFT`（创建后默认状态），后续批次逐步引入其他状态。

未完成状态集合（用于唯一约束）：`DRAFT`, `AI_REVIEW_QUEUED`, `AI_REVIEW_RUNNING`, `AI_REVIEW_PENDING_CONFIRMATION`, `AWAITING_HUMAN_REVIEW`, `HUMAN_REVIEW_IN_PROGRESS`, `REGISTRATION_IN_PROGRESS`, `REGISTRATION_FAILED`, `CANCELLING`, `CANCEL_FAILED`。

### 1.3 WorkOrder 领域实体

```python
@dataclass(slots=True)
class WorkOrder:
    project_id: UUID
    name: str                         # 工作单名称，必填，max 200 chars
    original_requirement: str         # 原始需求，必填

    id: UUID = field(default_factory=uuid4)
    family_id: UUID = field(default_factory=uuid4)  # 版本族标识
    workflow_version: int = 1         # 工作流版本，系统生成，族内递增
    user_business_version: str | None = None  # 用户业务版本，可选，max 100 chars
    background: str | None = None     # 需求背景，可选
    ai_review_goal: str | None = None # AI 评审目标，可选

    phase: WorkOrderPhase = WorkOrderPhase.DOCUMENT_PREPARATION
    status: WorkOrderStatus = WorkOrderStatus.DRAFT

    source_work_order_id: UUID | None = None  # 重新评审来源，可选
    current_review_run_id: UUID | None = None # 当前有效 ReviewRun

    created_at: datetime | None = None
    updated_at: datetime | None = None
```

**领域约束**：
- `family_id` 创建时自动生成 UUID，后续重新评审复用同一 `family_id`。
- `workflow_version` 创建时默认为 1，重新评审时由 Repository `get_next_workflow_version(family_id)` 生成。
- 同一 `family_id` 下最多一个未完成版本（由 DB partial unique index 保证）。
- `source_work_order_id` 仅在重新评审时填写，指向来源工作单。
- `name` / `original_requirement` 必填且非空。
- `user_business_version` 可为空，空值展示"未提供"。

### 1.4 状态/阶段关系

- 10A-1 仅创建后处于 `DRAFT` + `DOCUMENT_PREPARATION`。
- 后续批次按流程推进阶段和状态。
- 阶段与状态分离：阶段是业务节点，状态是该节点的执行/异常情况。

## 2. 数据库模型与 Migration 0008

### 2.1 表 `work_orders`

| 列 | 类型 | 约束 |
|---|---|---|
| `id` | `UUID` | PK |
| `project_id` | `UUID` | NOT NULL, FK → `projects.id` |
| `family_id` | `UUID` | NOT NULL |
| `workflow_version` | `INTEGER` | NOT NULL, CHECK >= 1 |
| `name` | `TEXT` | NOT NULL |
| `user_business_version` | `VARCHAR(100)` | NULLABLE |
| `phase` | `VARCHAR(32)` | NOT NULL, DEFAULT 'document_preparation' |
| `status` | `VARCHAR(32)` | NOT NULL, DEFAULT 'draft' |
| `original_requirement` | `TEXT` | NOT NULL |
| `background` | `TEXT` | NULLABLE |
| `ai_review_goal` | `TEXT` | NULLABLE |
| `source_work_order_id` | `UUID` | NULLABLE |
| `current_review_run_id` | `UUID` | NULLABLE |
| `created_at` | `TIMESTAMPTZ` | NOT NULL, server_default now() |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL, server_default now() |

### 2.2 约束与索引

```sql
-- CHECK
CONSTRAINT wo_phase_check CHECK (phase IN (
  'document_preparation','ai_review','human_review','requirement_registration'
))
CONSTRAINT wo_status_check CHECK (status IN (
  'draft','ai_review_queued','ai_review_running','ai_review_pending_confirmation',
  'awaiting_human_review','human_review_in_progress',
  'registration_in_progress','registration_failed',
  'completed','cancelling','cancelled','cancel_failed'
))
CONSTRAINT wo_workflow_version_check CHECK (workflow_version >= 1)

-- FK
CONSTRAINT wo_project_id_fkey FOREIGN KEY (project_id) REFERENCES projects(id)

-- UNIQUE：族内版本号唯一
CONSTRAINT wo_family_version_unique UNIQUE (family_id, workflow_version)

-- Partial UNIQUE：同一版本族最多一个未完成版本
CREATE UNIQUE INDEX wo_one_incomplete_per_family
  ON work_orders (family_id)
  WHERE status NOT IN ('completed', 'cancelled');

-- 查询索引
CREATE INDEX wo_project_id_idx ON work_orders (project_id);
CREATE INDEX wo_family_id_idx ON work_orders (family_id);
CREATE INDEX wo_status_idx ON work_orders (status);
CREATE INDEX wo_project_phase_idx ON work_orders (project_id, phase);
```

### 2.3 ORM Model

文件：`src/reqpilot/infrastructure/database/models/work_order.py`

```python
class WorkOrderRecord(Base):
    __tablename__ = "work_orders"
    # ... 标准模型，遵循现有 Record 命名和 CHECK 约束模式
```

注册到 `src/reqpilot/infrastructure/database/models/__init__.py`。

## 3. Repository / Application Service

### 3.1 Repository Protocol

文件：`src/reqpilot/domain/work_orders/repository.py`

```python
class WorkOrderRepository(Protocol):
    def create(self, work_order: WorkOrder) -> WorkOrder: ...
    def get_by_id(self, project_id: UUID, work_order_id: UUID) -> WorkOrder | None: ...
    def list_by_project(self, project_id: UUID) -> list[WorkOrder]: ...
    def get_next_workflow_version(self, family_id: UUID) -> int: ...
    def update(self, work_order: WorkOrder) -> WorkOrder: ...
```

### 3.2 Repository 实现

文件：`src/reqpilot/infrastructure/database/repositories/work_order_repository.py`

- 构造器接收 `Session`。
- `create`：INSERT + flush，返回领域实体。
- `get_by_id`：SELECT by `(project_id, id)`。
- `list_by_project`：SELECT by `project_id`，ORDER BY `family_id`, `workflow_version DESC`。
- `get_next_workflow_version`：`SELECT COALESCE(MAX(workflow_version), 0) + 1 FROM work_orders WHERE family_id = :fid`。
- `update`：UPDATE by `(project_id, id)`，flush 后返回领域实体。

### 3.3 Application Service

文件：`src/reqpilot/application/services/work_order_service.py`

```python
class WorkOrderService:
    def __init__(self, repo: WorkOrderRepository, project_repo: ProjectRepository): ...

    def create_work_order(
        self, *, project_id: UUID, name: str, original_requirement: str,
        user_business_version: str | None = None,
        background: str | None = None,
        ai_review_goal: str | None = None,
    ) -> WorkOrder: ...
        # 校验 project 存在；构造 WorkOrder（family_id 自动生成，workflow_version=1）；
        # 调用 repo.create()。

    def list_work_orders(self, project_id: UUID) -> list[WorkOrder]: ...
        # 按 family_id 分组→族内按 workflow_version DESC 排序。

    def get_work_order(self, project_id: UUID, work_order_id: UUID) -> WorkOrder: ...

    def update_work_order(
        self, project_id: UUID, work_order_id: UUID, *, name: str | Unset = UNSET, ...
    ) -> WorkOrder: ...
```

## 4. API Contract

### 4.1 Schemas

文件：`apps/api/schemas/work_order.py`

**Request**：
```python
class WorkOrderCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    original_requirement: str = Field(min_length=1)
    user_business_version: str | None = Field(default=None, max_length=100)
    background: str | None = None
    ai_review_goal: str | None = None
    model_config = ConfigDict(extra="forbid")
```

**Response**：
```python
class WorkOrderRead(BaseModel):
    id: UUID
    project_id: UUID
    family_id: UUID
    workflow_version: int
    name: str
    user_business_version: str | None
    phase: str
    status: str
    original_requirement: str
    background: str | None
    ai_review_goal: str | None
    source_work_order_id: UUID | None
    current_review_run_id: UUID | None
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True, extra="forbid")

class WorkOrderFamilyGroup(BaseModel):
    """列表响应：每个版本族一组。"""
    family_id: UUID
    latest_workflow_version: int       # 最大版本号（含已作废）
    current_effective_version: int | None  # 最近已完成且未替代的版本
    name: str                          # 族内最新版本的名称
    user_business_version: str | None
    phase: str
    status: str
    updated_at: datetime
    versions: list[WorkOrderRead]      # 族内所有版本，按 version DESC
```

### 4.2 Router

文件：`apps/api/routers/work_orders.py`

```python
router = APIRouter(prefix="/projects/{project_id}/work-orders", tags=["work_orders"])

@router.post("", response_model=WorkOrderRead, status_code=201)
def create_work_order(project_id: UUID, body: WorkOrderCreate, service=Depends(...)):
    """创建工作单，默认进入文档准备阶段、草稿状态。"""

@router.get("", response_model=list[WorkOrderFamilyGroup])
def list_work_orders(project_id: UUID, service=Depends(...)):
    """按版本族分组列出工作单，默认展示最新版本，展开历史。"""

@router.get("/{work_order_id}", response_model=WorkOrderRead)
def get_work_order(project_id: UUID, work_order_id: UUID, service=Depends(...)):
    """获取单个工作单详情。"""
```

错误语义：
- 404：project 或 work_order 不存在（跨项目访问返回 404）。
- 422：必填字段缺失、字段超长或非法值。
- 500：数据库错误。

### 4.3 DI 注册

在 `apps/api/dependencies.py` 新增：
```python
def get_work_order_repository(session: SessionDep) -> WorkOrderRepository:
    return SqlAlchemyWorkOrderRepository(session)

def get_work_order_service(
    wo_repo: Annotated[WorkOrderRepository, Depends(get_work_order_repository)],
    project_repo: Annotated[ProjectRepository, Depends(get_project_repository)],
) -> WorkOrderService:
    return WorkOrderService(wo_repo, project_repo)
```

在 `apps/api/main.py` 注册 router：
```python
from apps.api.routers import work_orders
app.include_router(work_orders.router)
```

## 5. Streamlit 页面骨架

### 5.1 API Client 扩展

文件：`apps/web/api_client.py` 新增：

**DTO**：`WorkOrderInfo`（与 `WorkOrderRead` 对应）、`WorkOrderFamilyGroup`。

**Method**：
```python
def create_work_order(self, project_id: UUID, name: str, original_requirement: str,
    user_business_version: str | None = None, background: str | None = None,
    ai_review_goal: str | None = None) -> WorkOrderInfo: ...

def list_work_orders(self, project_id: UUID) -> list[WorkOrderFamilyGroup]: ...

def get_work_order(self, project_id: UUID, work_order_id: UUID) -> WorkOrderInfo: ...
```

### 5.2 工作单列表页

文件：`apps/web/pages/work_order_list.py`

- 页面标题："需求工作单"，副标题："创建、处理和跟踪每一次需求输入或需求变更。"
- 无项目时显示提示"请先选择一个项目"。
- 空列表时显示空状态 + "＋ 新建工作单"按钮。
- 有数据时：按版本族分组，每组显示卡片：
  - 族名称、最新工作流版本 Vn、当前有效版本、用户业务版本、当前阶段、状态、最后更新时间。
  - [继续处理] 按钮（跳转详情页）。
  - 展开/折叠历史版本列表。

### 5.3 创建工作单页

文件：`apps/web/pages/work_order_create.py`

- 页面标题："新建需求工作单"。
- Streamlit form（`st.form`）：
  - 工作单名称（必填）
  - 原始需求（必填，text_area）
  - 用户业务版本（可选）
  - 需求背景（可选，text_area）
  - AI 评审目标（可选，text_area）
  - 关联文档（占位，10A-2 实现）
- 提交后调用 API 创建，成功后跳转列表页。

### 5.4 工作单详情骨架

文件：`apps/web/pages/work_order_detail.py`

- 页面标题：工作单名称。
- 元数据栏：工作流版本、用户业务版本、阶段、状态、创建时间、更新时间。
- 四阶段占位布局（所有阶段可见但标注锁定状态）：
  ```
  ① 文档准备        [当前阶段 - 可编辑]（10A-2 实现）
  ② AI 需求评审     [等待文档准备完成]
  ③ 人工审核        [等待 AI 评审完成]
  ④ 需求登记        [等待人工审核完成]
  ```
- "返回列表"按钮。

## 6. 导航更新

修改 `apps/web/Home.py` 的 `build_pages()`：

```python
def build_pages() -> dict[str, list[st.Page]]:
    return {
        "工作台": [
            st.Page(str(_PAGES_ROOT / "project_workspace.py"), title="项目中心", default=True),
        ],
        "需求处理": [
            st.Page(str(_PAGES_ROOT / "work_order_list.py"), title="需求工作单"),
            st.Page(str(_PAGES_ROOT / "document_manager.py"), title="文档管理"),
            st.Page(str(_PAGES_ROOT / "ai_review.py"), title="AI 评审记录"),
            st.Page(str(_PAGES_ROOT / "human_review.py"), title="人工审核任务"),
            st.Page(str(_PAGES_ROOT / "requirement_registry.py"), title="需求登记表"),
        ],
        "质量评估": [
            st.Page(str(_PAGES_ROOT / "evaluation_dashboard.py"), title="评估看板"),
        ],
    }
```

变更要点：
- 分组"需求流程"→"需求处理"。
- 新增"需求工作单"作为需求处理第一项。
- "AI 需求评审"→"AI 评审记录"。
- "人工审核"→"人工审核任务"。
- "分析"→"质量评估"。
- "工作台"分组保留"项目中心"（AI 需求助手占位留给 Phase 10B）。

旧页面（`ai_review.py`, `human_review.py`）文件名和功能**不变**，只改菜单标题。

## 7. 任务拆分

### Task 1：领域模型与状态约束

**新建**：
- `src/reqpilot/domain/work_orders/__init__.py`
- `src/reqpilot/domain/work_orders/entity.py` — WorkOrder
- `src/reqpilot/domain/work_orders/state.py` — 状态/阶段合法性校验

**修改**：
- `src/reqpilot/domain/enums.py` — 新增 WorkOrderPhase、WorkOrderStatus

**测试**（只运行这些文件）：
- `tests/unit/domain/test_work_order.py`（新建）— 实体构造、必填校验、枚举合法性
- `tests/unit/domain/test_work_order_state.py`（新建）— 阶段排序、状态终态判断、未完成状态集合

**验证**：`uv run --locked --default-index https://pypi.org/simple python -m pytest tests/unit/domain/test_work_order.py tests/unit/domain/test_work_order_state.py -q`

### Task 2：数据库模型与 Migration 0008

**新建**：
- `src/reqpilot/infrastructure/database/models/work_order.py` — WorkOrderRecord
- `alembic/versions/0008_add_work_orders.py` — Migration

**修改**：
- `src/reqpilot/infrastructure/database/models/__init__.py` — 注册 WorkOrderRecord

**测试**（只运行这些文件）：
- `tests/unit/infrastructure/test_work_order_model.py`（新建）— ORM metadata 包含 work_orders 表、CHECK 约束
- `tests/integration/test_migration_0008.py`（新建）— upgrade/downgrade、表结构验证、partial unique index
- `tests/integration/test_work_order_constraints.py`（新建）— FK、UNIQUE、CHECK、partial unique index 并发测试

**验证**：`uv run --locked --default-index https://pypi.org/simple python -m pytest tests/unit/infrastructure/test_work_order_model.py tests/integration/test_migration_0008.py tests/integration/test_work_order_constraints.py -q`

### Task 3：Repository / Application Service

**新建**：
- `src/reqpilot/domain/work_orders/repository.py` — WorkOrderRepository Protocol
- `src/reqpilot/infrastructure/database/repositories/work_order_repository.py` — 实现
- `src/reqpilot/application/services/work_order_service.py` — WorkOrderService

**依赖**：Task 1（domain entity），Task 2（ORM model）

**测试**（只运行这些文件）：
- `tests/unit/domain/test_work_order_repository_contract.py`（新建）— Protocol 接口约定
- `tests/unit/application/test_work_order_service.py`（新建）— fake repository 单元测试
- `tests/integration/test_work_order_repository.py`（新建）— 真实 PostgreSQL CRUD + 版本族约束 + project 隔离

**验证**：`uv run --locked --default-index https://pypi.org/simple python -m pytest tests/unit/domain/test_work_order_repository_contract.py tests/unit/application/test_work_order_service.py tests/integration/test_work_order_repository.py -q`

### Task 4：API Contract

**新建**：
- `apps/api/schemas/work_order.py` — WorkOrderCreate, WorkOrderRead, WorkOrderFamilyGroup
- `apps/api/routers/work_orders.py` — router（3 个 endpoint）

**修改**：
- `apps/api/main.py` — 注册 router
- `apps/api/dependencies.py` — 新增 `get_work_order_repository`, `get_work_order_service`

**依赖**：Task 3（service）

**测试**（只运行这些文件）：
- `tests/unit/api/test_work_orders_api.py`（新建）— endpoint 测试（fake service DI）

**验证**：`uv run --locked --default-index https://pypi.org/simple python -m pytest tests/unit/api/test_work_orders_api.py -q`

### Task 5：前端 API Client 与页面骨架

**新建**：
- `apps/web/pages/work_order_list.py` — 列表页
- `apps/web/pages/work_order_create.py` — 创建页
- `apps/web/pages/work_order_detail.py` — 详情骨架

**修改**：
- `apps/web/api_client.py` — 新增 `WorkOrderInfo`, `WorkOrderFamilyGroup` DTO + 3 个方法

**依赖**：Task 4（API 可用）

**测试**（只运行这些文件）：
- `tests/unit/web/test_work_order_api_client.py`（新建）— DTO 反序列化
- `tests/unit/web/test_work_order_list.py`（新建）— AppTest 页面渲染
- `tests/unit/web/test_work_order_create.py`（新建）— AppTest form 提交
- `tests/unit/web/test_work_order_detail.py`（新建）— AppTest 骨架渲染

**验证**：`uv run --locked --default-index https://pypi.org/simple python -m pytest tests/unit/web/test_work_order_api_client.py tests/unit/web/test_work_order_list.py tests/unit/web/test_work_order_create.py tests/unit/web/test_work_order_detail.py -q`

### Task 6：菜单整合与质量门

**修改**：
- `apps/web/Home.py` — `build_pages()` 导航更新

**测试**：
- `tests/unit/web/test_home_navigation.py`（修改）— 验证新菜单分组和标题
- 运行本批全部测试：`uv run --locked --default-index https://pypi.org/simple python -m pytest tests/unit/domain/test_work_order.py tests/unit/domain/test_work_order_state.py tests/unit/infrastructure/test_work_order_model.py tests/integration/test_migration_0008.py tests/integration/test_work_order_constraints.py tests/unit/domain/test_work_order_repository_contract.py tests/unit/application/test_work_order_service.py tests/integration/test_work_order_repository.py tests/unit/api/test_work_orders_api.py tests/unit/web/test_work_order_api_client.py tests/unit/web/test_work_order_list.py tests/unit/web/test_work_order_create.py tests/unit/web/test_work_order_detail.py tests/unit/web/test_home_navigation.py -q`

**质量门**（全部通过后才提交）：
```bash
uv run --locked --default-index https://pypi.org/simple ruff check .
uv run --locked --default-index https://pypi.org/simple ruff format --check .
uv run --locked --default-index https://pypi.org/simple mypy src apps
git diff --check
```

## 8. 任务依赖与并行

```
Task 1（领域模型）─┐
                   ├──→ Task 3（Repository/Service）─→ Task 4（API）─→ Task 5（前端）
Task 2（DB/Migration）┘                                                      │
                                                                             ↓
                                                                     Task 6（菜单+质量门）
```

- Task 1 和 Task 2 可以**并行**开发。
- Task 3 依赖 Task 1 + Task 2 完成。
- Task 4 依赖 Task 3 完成。
- Task 5 依赖 Task 4 完成。
- Task 5 内的列表页、创建页、详情页可以**并行**开发。

## 9. 测试策略小结

| 策略 | 说明 |
|---|---|
| 只运行直接相关测试 | 每个 Task 只跑它负责的测试文件 |
| 不运行全量 pytest | 10A-5 才跑全量 |
| 不调用真实模型 | 统一使用 fake / stub / mock |
| 不测试 10A-2+ 功能 | 阶段推进、ReviewRun 创建、AI 结果编辑等不在本批 |
| 不修复历史预存失败 | 发现预存失败只记录，不治理 |
| 质量门在 Task 6 统一执行 | Ruff、Format Check、mypy、git diff --check |

## 10. 与现有对象兼容策略

**ReviewRun**：10A-1 **不**给 ReviewRun 加 `work_order_id` FK。该字段在 10A-2（"提交并开始 AI 评审"）时通过新 migration 添加。10A-1 的 `WorkOrder.current_review_run_id` 使用普通 UUID 列（无 FK），10A-2 再加 FK。

**WorkflowExecution**：10A-1 不关联，10A-2 通过 ReviewRun 间接关联。

**Requirement**：已有关联 `created_by_review_run_id`，通过 ReviewRun → WorkOrder 回溯。10A-1 不改变 Requirement 表。

**独立页面**（AI 评审记录/人工审核任务/需求登记表）：10A-1 只改菜单标题，不改功能。关联工作单的约束（"新增或修改必须关联未完成工作单"）在 10A-4 实现。

## 11. 本轮不提交

本轮（当前 Session）只输出本计划，不修改实现代码，不创建 migration，不提交 commit。
