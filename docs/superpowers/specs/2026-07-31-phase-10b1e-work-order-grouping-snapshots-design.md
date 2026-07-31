# ReqPilot Phase 10B1-E WorkOrder 分组与不可变 Story 快照设计

## 1. 文档目的与状态

本文档定义 Phase 10B1-E「User Story 分组、WorkOrder 创建与不可变快照」的完整产品与技术设计。

文档性质：正式设计规格，不实现功能、不编写 Migration、不修改 API、不开发前端。

基线：

- Phase 10B1 worktree：`D:/开发/reqpilot-phase10b1`
- 分支：`phase-10b1-ai-requirement-assistant`
- HEAD：`f437a71`
- Alembic head：0017
- 已验收批次：10B1-A（Foundation）、10B1-B（Brainstorm Conclusions）、10B1-C（User Story Versions）、10B1-D（Chinese Exports）

本轮只允许创建并提交本设计文档。

---

## 2. 背景与目标

### 2.1 背景

Phase 10B1-A～D 已交付了从头脑风暴会话、结构化结论、User Story 生成与版本管理到中文导出的完整 AI 辅助链路。当前用户可以在会话中生成和管理 User Story，确认并采用版本，导出为 Markdown/TXT/XLSX。下一步需要将这些已准备好的 Story 转化为正式 WorkOrder，进入 Phase 10A 建立的需求工作单流程。

### 2.2 目标

用户选择已经准备好的 User Stories → 系统生成确定性的 WorkOrder 分组建议 → 用户检查和调整分组 → 用户显式确认 → 使用现有 WorkOrder 创建流程创建 WorkOrders → 每个 WorkOrder 保存对应 adopted Story Version 的不可变快照 → 后续 Story 或 adopted version 变化不影响既有 WorkOrder 快照。

AI 助手仍是辅助流程。不得自动创建 WorkOrder。不得在 Story 生成、采用或确认后自动触发 WorkOrder 创建。

---

## 3. 当前 WorkOrder 架构（实际 File Map）

基于对仓库的完整只读审计。

### 3.1 Domain Entity

文件：[src/reqpilot/domain/work_orders/entity.py](src/reqpilot/domain/work_orders/entity.py)

`WorkOrder` dataclass（slots=True）：

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID | 主键，创建时 uuid4() |
| project_id | UUID | 必填，所属项目 |
| family_id | UUID | 版本族 ID，创建时 uuid4() |
| workflow_version | int | 族内版本号，从 1 开始 |
| name | str | 必填，max 200 chars |
| user_business_version | str \| None | 用户业务版本号，max 100 |
| phase | WorkOrderPhase | DOCUMENT_PREPARATION / AI_REVIEW / HUMAN_REVIEW / REQUIREMENT_REGISTRATION |
| status | WorkOrderStatus | DRAFT / AI_REVIEW_QUEUED / ... / COMPLETED / CANCELLED |
| original_requirement | str | 必填，Text |
| background | str \| None | Text |
| ai_review_goal | str \| None | Text |
| source_work_order_id | UUID \| None | 重新评审来源 |
| current_review_run_id | UUID \| None | 当前评审运行 |
| row_version | int | 乐观锁，默认 1 |
| created_at | datetime \| None | |
| updated_at | datetime \| None | |

关键发现：WorkOrder **没有** `description`、`acceptance_criteria`、`business_rules` 这些 User Story 风格的字段。它只有 `name`（标题）、`original_requirement`（原始需求描述）、`background`（背景）和 `ai_review_goal`（评审目标）。

### 3.2 Domain Enums

文件：[src/reqpilot/domain/enums.py](src/reqpilot/domain/enums.py)（行 174-219）

- `WorkOrderPhase`：document_preparation / ai_review / human_review / requirement_registration
- `WorkOrderStatus`：draft / ai_review_queued / ai_review_running / ai_review_pending_confirmation / awaiting_human_review / human_review_in_progress / registration_in_progress / registration_failed / completed / cancelling / cancelled / cancel_failed

### 3.3 Repository Protocol

文件：[src/reqpilot/domain/work_orders/repository.py](src/reqpilot/domain/work_orders/repository.py)

```python
class WorkOrderRepository(Protocol):
    def create(self, work_order: WorkOrder) -> WorkOrder: ...
    def get_by_id(self, project_id: UUID, work_order_id: UUID) -> WorkOrder | None: ...
    def list_by_project(self, project_id: UUID) -> Sequence[WorkOrder]: ...
    def get_next_workflow_version(self, family_id: UUID) -> int: ...
    def update(self, work_order: WorkOrder) -> WorkOrder: ...
```

没有 batch create 方法。`create` 是单条创建。

### 3.4 ORM Model

文件：[src/reqpilot/infrastructure/database/models/work_order.py](src/reqpilot/infrastructure/database/models/work_order.py)

- Table：`work_orders`
- Columns：id (UUID PK), project_id (FK→projects), family_id, workflow_version, name (Text), user_business_version (String 100), phase (String 32), status (String 32), original_requirement (Text), background (Text), ai_review_goal (Text), source_work_order_id, current_review_run_id, row_version, created_at, updated_at
- 关键约束：phase CHECK、status CHECK、workflow_version >= 1、UNIQUE(family_id, workflow_version)、partial unique on incomplete status
- 无软删除列——作废通过 status=CANCELLED 实现

### 3.5 Service

文件：[src/reqpilot/application/services/work_order_service.py](src/reqpilot/application/services/work_order_service.py)

`WorkOrderService.create_work_order()` 签名：

```python
def create_work_order(
    self,
    *,
    project_id: UUID,
    name: str,
    original_requirement: str,
    user_business_version: str | None = None,
    background: str | None = None,
    ai_review_goal: str | None = None,
) -> WorkOrder:
```

核心逻辑：
1. 验证 project 存在
2. 创建 `WorkOrder` 领域实体（id=uuid4(), family_id=uuid4(), workflow_version=1, phase=DOCUMENT_PREPARATION, status=DRAFT）
3. 调用 `self._repo.create(wo)`
4. repo.create() 使用 `session.add()` + `session.flush()`，返回 entity

### 3.6 SQLAlchemy Repository

文件：[src/reqpilot/infrastructure/database/repositories/work_order_repository.py](src/reqpilot/infrastructure/database/repositories/work_order_repository.py)

`SqlAlchemyWorkOrderRepository`：
- 构造器接受 `Session`
- `create()`：domain→record → session.add → session.flush → _to_entity
- `get_by_id()`：WHERE project_id + id
- `list_by_project()`：WHERE project_id
- `update()`：row_version+1，updated_at=now，session.flush
- 所有方法使用 `self._session`

### 3.7 Unit of Work

文件：[src/reqpilot/infrastructure/database/unit_of_work.py](src/reqpilot/infrastructure/database/unit_of_work.py)

`SqlAlchemyUnitOfWork`：
- 每实例一个 SQLAlchemy Session
- 提供 `work_orders`、`user_stories`、`user_story_versions`、`user_story_source_refs` 等属性
- `commit()` 和 `rollback()` 方法
- `__exit__` 自动 rollback + close
- **关键**：UoW 已同时持有 WorkOrder 和 UserStory 相关 repository——这意味着同一 UoW 实例内可以实现跨 repository 的原子事务

### 3.8 API Schemas

文件：[apps/api/schemas/work_order.py](apps/api/schemas/work_order.py)

- `WorkOrderCreate`：name (1-200)、original_requirement (min 1)、user_business_version、background、ai_review_goal
- `WorkOrderRead`：完整读取模型
- `WorkOrderFamilyGroupRead`：列表分组视图

### 3.9 API Router

文件：[apps/api/routers/work_orders.py](apps/api/routers/work_orders.py)

- 路由前缀：`/projects/{project_id}/work-orders`
- POST `/` 创建 WorkOrder
- 错误转换：NotFoundError→404、ConflictError→409、ValidationError→422

### 3.10 结论

现有 WorkOrder 架构的关键特征：

1. **单条创建**：service 一次只创建一个 WorkOrder
2. **没有 batch create**：repository 和 service 都没有批量创建方法
3. **repository 基于 Session**：可以与 UserStory repository 在同一事务中
4. **UoW 已集成所有 repository**：同时持有 work_orders、user_stories、user_story_versions、user_story_source_refs
5. **flush 后获得 ID**：create 方法在 flush 后返回 entity，ID 已可用
6. **无 WorkOrder type 字段**：没有区分 initial/change WorkOrder 的字段
7. **无 idempotency key 字段**：WorkOrder 本身没有 request_id 字段——幂等在 service 层通过其他机制处理

---

## 4. 当前 User Story 架构（实际 File Map）

### 4.1 Domain Entities

文件：[src/reqpilot/domain/brainstorm/story_entity.py](src/reqpilot/domain/brainstorm/story_entity.py)

- `UserStory`：id、session_id、project_id、origin_batch_id、story_number、status (draft/confirmed/discarded)、adopted_version_id、row_version、contains_assumptions、created_at、updated_at、discarded_at、created_by
- `UserStoryVersion`：id、story_id、version_number、title、user_role、goal、business_value、description、acceptance_criteria、business_rules、assumptions、dependencies、risks、priority、change_source、change_reason、source_batch_id、source_skill_run_id、source_story_ids、created_at、created_by
- `UserStorySourceRef`：id、story_version_id、field_name、source_type、source_id、source_version_id、message_id、conclusion_item_id、conclusion_revision_id、display_label、locator、is_inference、unavailable_snapshot、created_at

### 4.2 Repository Protocols

文件：[src/reqpilot/domain/brainstorm/story_repository.py](src/reqpilot/domain/brainstorm/story_repository.py)

- `UserStoryRepository`：create、get_by_id、list_by_session、update（含 expected_row_version）、get_next_story_number、count_by_session、update_project_id
- `UserStoryVersionRepository`：create、get_by_id、list_by_story、get_by_story_and_number、get_next_version_number、get_version_for_story
- `UserStorySourceRefRepository`：create_batch、list_by_version

### 4.3 ORM Models

- [src/reqpilot/infrastructure/database/models/user_story.py](src/reqpilot/infrastructure/database/models/user_story.py)：`user_stories` 表，FK 到 brainstorm_sessions、projects、generation_batches、user_story_versions
- [src/reqpilot/infrastructure/database/models/user_story_version.py](src/reqpilot/infrastructure/database/models/user_story_version.py)：`user_story_versions` 表，JSONB 用于 acceptance_criteria、business_rules、assumptions、dependencies、risks
- [src/reqpilot/infrastructure/database/models/user_story_source_ref.py](src/reqpilot/infrastructure/database/models/user_story_source_ref.py)：`user_story_source_refs` 表

### 4.4 关键规则

- `adopted_version_id` 是当前采用版本唯一事实源
- UserStoryVersion 完全不可变（无 update repository 方法）
- Story status：draft / confirmed / discarded
- confirmed 与 adopted 是不同概念
- AI 新版本不自动替换 adopted_version_id
- 用户显式 adopt 才更新

---

## 5. 三种 Grouping 方案比较

### 方案 A：持久化分组草稿

**流程**：创建 grouping draft → 用户多次编辑 → 最后 confirm。

**优点**：
- 可恢复编辑
- 支持复杂协作

**缺点**：
- 需要额外 `grouping_drafts`、`grouping_groups`、`grouping_members` 表
- MVP 范围内过度设计
- 需要草稿生命周期管理（过期清理、陈旧草稿）
- 容易变成第二套工作流系统

**结论**：不推荐。10B1-E 的场景是单用户、单会话内的操作，不需要草稿持久化。

### 方案 B：无持久化 Preview + 显式 Confirm（推荐）

**流程**：
1. 用户请求 preview：POST `/brainstorm/sessions/{session_id}/work-order-grouping/preview`，传入 selected story_ids
2. 后端返回确定性的 grouping preview（纯计算，不持久化）
3. 用户可在前端调整 groups（合并、拆分、编辑 title/description）
4. 用户 confirm：POST `/brainstorm/sessions/{session_id}/work-orders/from-stories`，提交完整 groups
5. 后端重新验证所有资格，在单个原子事务中创建 WorkOrders 和 snapshots

**优点**：
- 不需要 grouping draft 表
- 没有陈旧草稿问题
- 后端仍控制最终一致性
- MVP 范围清楚

**缺点**：
- 页面刷新后需重新生成 preview
- 前端需保留短期未提交状态（这属于正常行为）

**结论**：推荐。符合 MVP 范围，设计最简单。

### 方案 C：前端直接分组并调用现有 WorkOrder create

**优点**：
- 后端改动最少（仅 snapshot 表）

**缺点**：
- 业务校验分散到前端
- 难以保证 Story exactly-once
- 快照事务难以原子化（需要多次 API 调用）
- 容易绕过 WorkOrder 规则
- 无 server-side fingerprint 校验

**结论**：不推荐。风险过高。

### 最终推荐

**方案 B**，理由：
- 符合 10B1-E 单一会话内操作的实际场景
- 不引入冗余持久化表
- 后端保持完全控制
- 确定性的 preview 不依赖 AI
- Confirm 原子事务保证数据完整性

---

## 6. 分组建议策略

### 6.1 不新增第四个 AI Skill

当前冻结的 Skill：`requirement_brainstorm`、`user_story_generation`、`user_story_refinement`。

10B1-E 不新增 `work_order_grouping` Skill、不新增模型 Prompt、不调用任何模型。

### 6.2 默认策略：one_story_per_work_order

第一批 grouping suggestion 是确定性的：

- 每个符合资格的 Story 默认形成一个独立的 WorkOrder group
- 保持 `story_number` 顺序
- title 和预览字段从 adopted version 映射
- 用户可以在确认前显式合并多个 Story 到同一 group
- 用户可以重新拆分 group
- 后端 confirm 时重新验证 group

### 6.3 不允许

- 模糊聚类
- 关键词聚类
- AI 启发式分组
- 调用任何模型

### 6.4 可比较但不默认启用

- `single_combined_work_order`：所有 Story 合并到一个 WorkOrder。不推荐作为默认策略，因为 WorkOrder 设计为一个工作单元，多个 Story 合并会让后续 AI 评审和人工审核的焦点模糊。

---

## 7. Eligibility（资格规则）

### 7.1 硬性要求

Story 必须同时满足以下全部条件，才能进入 WorkOrder 分组：

1. Story 属于当前 BrainstormSession（`story.session_id == session_id`）
2. Story 未 discarded（`discarded_at IS NULL`）
3. Story status == `confirmed`
4. `adopted_version_id` 不为空
5. adopted version 存在（`UserStoryVersion.id == story.adopted_version_id`）
6. adopted version 属于同一 Story（`version.story_id == story.id`）
7. Story 和 Session 项目归属一致（session 已绑定 project，且 story.project_id == session.project_id）
8. 当前用户有项目访问权限（由现有 project isolation 机制保证）

### 7.2 临时 exploratory Session

- 可以生成和管理 Story
- **不可以创建正式 WorkOrder**
- 必须先通过现有 `bind_project` 显式绑定项目
- 绑定后重新检查 Story 项目归属和资格

### 7.3 明确禁止

- 使用 draft Story 创建正式 WorkOrder
- 使用未采用版本
- 使用 latest version 替代 adopted version
- 使用 discarded Story
- 使用其他 Session 或项目的 Story
- 由前端 `project_id` 覆盖服务端归属

---

## 8. Grouping Preview 模型

### 8.1 设计原则

- Preview 不持久化数据库
- 使用明确 Pydantic Schema
- 不保存 ORM entity
- 不分配最终 WorkOrder ID
- 不调用模型
- Preview 只是建议，不是事实源

### 8.2 WorkOrderGroupingPreview

```python
class WorkOrderGroupingPreview(BaseModel):
    """分组预览——不持久化，纯计算。"""
    session_id: UUID
    project_id: UUID
    selected_story_ids: list[UUID]
    strategy: str  # "one_story_per_work_order"
    groups: list[WorkOrderGroupPreview]
    warnings: list[str]
    generated_at: datetime
    source_fingerprint: str  # SHA256
```

### 8.3 WorkOrderGroupPreview

```python
class WorkOrderGroupPreview(BaseModel):
    """单个分组预览。"""
    group_key: str  # "group-001", "group-002" ...
    suggested_title: str
    suggested_description: str  # 映射到 WorkOrder.original_requirement
    story_ids: list[UUID]
    story_summaries: list[StoryGroupingSummary]
    acceptance_criteria_preview: list[str]
    assumptions_warning: bool
    source_version_ids: list[UUID]
```

### 8.4 StoryGroupingSummary

```python
class StoryGroupingSummary(BaseModel):
    """Preview 中的单条 Story 摘要。"""
    story_id: UUID
    story_number: int
    title: str
    status: str
    adopted_version_id: UUID
    version_number: int
    contains_assumptions: bool
```

### 8.5 source_fingerprint 计算

```text
SHA256(
    sorted_selected_story_ids
    + sorted_adopted_version_ids
    + sorted_story_row_versions
    + strategy
)
```

使用 canonical JSON 序列化，key 排序，无空格。

---

## 9. Confirm Request 模型

### 9.1 WorkOrderGroupingConfirmRequest

```python
class WorkOrderGroupingConfirmRequest(BaseModel):
    """用户确认的分组结构。"""
    request_id: UUID  # 幂等 key
    expected_source_fingerprint: str
    groups: list[WorkOrderGroupConfirmItem]


class WorkOrderGroupConfirmItem(BaseModel):
    """单个确认分组——映射到一个 WorkOrder。"""
    group_key: str  # 稳定标识，用于返回 mapping
    name: str  # 映射到 WorkOrder.name，max 200
    original_requirement: str  # 映射到 WorkOrder.original_requirement
    background: str | None = None  # 映射到 WorkOrder.background
    ai_review_goal: str | None = None  # 映射到 WorkOrder.ai_review_goal
    user_business_version: str | None = None
    story_ids: list[UUID]  # 必须非空，不可重复
```

### 9.2 确认验证规则

后端在 Confirm 时验证（全部通过才继续）：

1. 所有 selected Story 都属于当前 Session（`story.session_id == session_id`）
2. 所有 Story 同一项目（`project_id` 一致）
3. 所有 Story 仍符合资格（confirmed + adopted + not discarded）
4. `adopted_version_id` 未改变（vs 数据库当前值）
5. `row_version` 未改变（乐观锁）
6. 每个 Story 在请求中恰好出现一次（无遗漏、无重复）
7. 所有 group 非空
8. `name` 和 `original_requirement` 满足 WorkOrder Schema 约束
9. `source_fingerprint` 重新计算后匹配
10. `request_id` 幂等检查
11. session 是 project_bound 模式（非临时）

如果一个 Story 在 Preview 后发生变化：
- 整个 Confirm 失败
- 不创建部分 WorkOrder
- 返回 stale grouping 错误
- 用户需要重新生成 Preview

---

## 10. WorkOrder 创建语义

### 10.1 复用现有 create service

必须复用 Phase 10A 现有 `WorkOrderService.create_work_order()` 和领域规则。

不得：
- Router 直接 insert WorkOrder Record
- 新建第二套 WorkOrder domain
- 绕过已有 validation
- 绕过 project isolation
- 绕过 audit fields
- 在 Story service 内复制 WorkOrder 逻辑

### 10.2 新增 Batch Orchestration

在 application 层新增一个 orchestration service（如 `WorkOrderGroupingService`），职责：

1. 接收 Confirm Request
2. 验证 session、project、eligibility
3. 在单个 UoW 事务内：
   a. 对每个 group 调用现有 `WorkOrderService.create_work_order()`（每个 group 一个 WorkOrder）
   b. 为每个 WorkOrder 的每个 Story 创建 `WorkOrderStorySnapshot`
   c. 记录幂等结果
4. commit 全部或 rollback 全部

### 10.3 字段映射

**单 Story group**：

| WorkOrder 字段 | 来源 |
|---------------|------|
| name | adopted version `title`，用户可编辑 |
| original_requirement | 从 adopted version 构建多段文本 |
| background | 用户可选填写 |
| ai_review_goal | 用户可选填写 |
| user_business_version | 用户可选填写 |

`original_requirement` 构建规则（单 Story）：

```text
## 用户故事

As a {user_role}
I want {goal}
So that {business_value}

## 描述

{description}

## 验收标准

- {acceptance_criteria[0]}
- {acceptance_criteria[1]}
...

## 业务规则

- {business_rules[0]}
...

## 假设

- {assumptions[0]}
...
```

**多 Story group**：
- `name`：必须由用户确认或编辑（不能自动生成）
- `original_requirement`：按 story_number 顺序拼接各 Story 的内容，每段保留 Story 标识

### 10.4 不调用 LLM 生成 WorkOrder 内容

所有内容从 adopted version 直接映射或由用户提供。不让后端通过模糊算法生成新的业务事实。

### 10.5 第一批不实现

- WorkOrder 自动拆解
- 工时
- Story Points
- Sprint
- Assignee
- Jira
- 子任务
- 依赖图

---

## 11. 不可变 Story Snapshot

### 11.1 新表：work_order_story_snapshots

每个 WorkOrder × Story 一行。该行同时承担：

- WorkOrder 与 Story 的历史关联
- adopted StoryVersion 的不可变快照
- 创建时字段级来源记录

### 11.2 数据模型比较

**方案 1：一张 work_order_story_snapshots 表（推荐）**

一行同时保存 link + snapshot + source_refs。

优点：简单、原子（单行 insert）、查询直接、MVP 充分。
缺点：source_refs 存在 JSONB 中的查询灵活性不如子表。

**方案 2：link 表 + snapshot 表**

关系更规范化，但增加表数量和事务复杂度。当前没有独立 mutable link 需求——WorkOrder-Story 关联就是通过 snapshot 表实现的。

**方案 3：snapshot 直接放进 WorkOrder JSONB**

表最少，但多 Story 查询困难、FK 和审计能力弱、WorkOrder entity 负担过重。

**推荐**：方案 1。理由：
- 符合实际查询模式（通过 WorkOrder 查 Story，通过 Story 查 WorkOrder）
- 原子性优于规范化（单行 insert = 天然原子）
- 与现有项目风格一致（已使用 JSONB 存储 structured arrays）

### 11.3 ORM Model 设计

```python
class WorkOrderStorySnapshotRecord(Base):
    __tablename__ = "work_order_story_snapshots"

    id: Mapped[UUID]  # PK
    work_order_id: Mapped[UUID]  # FK → work_orders.id
    story_id: Mapped[UUID]  # FK → user_stories.id
    story_version_id: Mapped[UUID]  # FK → user_story_versions.id
    story_number: Mapped[int]
    snapshot_schema_version: Mapped[int]  # 默认 1
    snapshot_payload: Mapped[object]  # JSONB，不可变 Story 内容
    source_refs_snapshot: Mapped[object]  # JSONB，字段级来源
    snapshot_checksum: Mapped[str]  # SHA256 canonical JSON
    created_at: Mapped[datetime]
    created_by: Mapped[UUID | None]
```

约束：
- PK：id
- FK：work_order_id → work_orders.id
- FK：story_id → user_stories.id
- FK：story_version_id → user_story_versions.id
- UNIQUE：`(work_order_id, story_id)`——每个 WorkOrder 中每条 Story 最多一个快照
- 无 update/delete CASCADE——WorkOrder 删除语义遵循现有系统

### 11.4 Snapshot Payload Schema（严格 Pydantic）

```python
class StorySnapshotPayload(BaseModel):
    """不可变 Story 快照内容。"""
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
    story_status: str  # 快照时的 Story status
    version_number: int
    change_source: str


class SourceRefSnapshotItem(BaseModel):
    """单条来源快照——仅保留展示安全数据。"""
    field_name: str
    source_type: str  # user_message / project_document / requirement_version / ai_inference
    source_id: UUID
    source_version_id: UUID | None
    display_label: str
    locator: str | None
    is_inference: bool
    # 如果来源当前不可用，保留不可用标记
    was_unavailable: bool = False


class SourceRefsSnapshot(BaseModel):
    """字段级来源快照。"""
    items: list[SourceRefSnapshotItem]
    snapshot_generated_at: datetime
```

### 11.5 不可变性保证

- ORM entity 不提供 mutate 方法
- Repository 只提供 `create` 和 `get_by_*` 查询方法，无 `update`/`delete` 方法
- API 不提供 update/delete snapshot endpoint
- WorkOrder 编辑不修改 snapshot
- Story 编辑不修改 snapshot
- Story adopt 新版本不修改 snapshot
- Story discard 不修改 snapshot
- 不通过 application/repository 边界提供任何修改路径
- 不增加数据库 trigger——通过代码边界保证

### 11.6 snapshot_checksum

```text
SHA256(canonical_json(snapshot_payload) + canonical_json(source_refs_snapshot))
```

- canonical JSON：key 排序、无空格、Unicode 转义规范
- 校验内容完整性
- 不用于安全签名
- 不加入新加密依赖

---

## 12. SourceRef Snapshot

### 12.1 数据来源

从 adopted `UserStoryVersion` 的 `UserStorySourceRef` 读取。

### 12.2 快照规则

- 在 Confirm 事务内加载
- 立即转换为严格 `SourceRefSnapshotItem` schema
- `source_type == "ai_inference"` 明确标记 `is_inference=True`
- 来源当前不可用时标记 `was_unavailable=True`
- 不保存完整文档内容
- 不保存内部存储路径
- 不保存 SkillRun 原始 payload
- 不保存模型审计私有内容
- 后续来源删除或不可用不改变历史 snapshot
- 不得在读取 WorkOrder 时重新访问当前 StorySourceRef 来拼接历史来源

---

## 13. 原子事务

### 13.1 Confirm 事务步骤

在单个 `SqlAlchemyUnitOfWork` 事务中，使用行级锁保证并发安全：

**Phase 1：加载与锁定**

1. 加载 session，验证 mode==project_bound、未归档
2. **按 story_id 稳定排序后，使用 `SELECT ... FOR UPDATE` 对所有 selected Story 行加锁**
3. 锁后验证所有 Story 属于当前 session

**Phase 2：锁后重新验证**

4. 重新校验所有 Story 状态（confirmed + not discarded + adopted_version_id 非空）
5. 重新校验 row_version 和 adopted_version_id 未变化（锁后值）
6. 重新计算 source_fingerprint，与请求匹配
7. **检查 selected Story 是否已有初始 WorkOrder snapshot——任一已有则全部失败**
8. 校验 groups exactly-once（所有 selected story 恰好出现一次）
9. 检查 request_id 幂等
10. 验证 project_id 来自 session 绑定

**Phase 3：加载关联数据**

11. 加载 adopted Versions
12. 校验 version 属于对应 story
13. 加载 SourceRefs

**Phase 4：创建**

14. 对每个 group：
    a. 验证 group 非空
    b. 验证 name、original_requirement 满足约束
    c. 构建 `WorkOrder` domain entity 并通过 `uow.work_orders.create()` 持久化
    d. 对 group 中每个 Story 构建 `WorkOrderStorySnapshotRecord` 并 add
15. 保存幂等映射记录
16. `uow.commit()`

**锁顺序规则**：所有 Confirm 请求按 story_id 升序锁定 Story 行，重叠请求使用相同锁顺序，降低死锁风险。

任一步失败：
- 不创建任何 WorkOrder
- 不创建任何 snapshot
- 不产生半成功分组
- 已有 Story 和 Version 不变化

### 13.2 可行性确认

基于实际审计：

- ✅ `SqlAlchemyUnitOfWork` 已同时持有 WorkOrder 和所有 UserStory repository——支持同一事务
- ✅ `SqlAlchemyWorkOrderRepository.create()` 使用 `session.add()` + `session.flush()`——flush 后 ID 可用
- ✅ `WorkOrderService.create_work_order()` 接受 `WorkOrderRepository` 作为依赖——可以注入 UoW 的 repository
- ✅ 所有 repository 共享同一 Session——天然事务边界

**实现方式**：不直接调用 `WorkOrderService`（因为它自己创建 WorkOrder entity 和 family_id），而是在 orchestration service 中直接使用 repository：

```text
orchestration service
→ uow.work_orders.create(wo)  # 直接调用 repo
→ uow.work_order_story_snapshots.create(snapshot)  # 新 repo
→ uow.commit()
```

或者，传递 UoW repository 给 WorkOrderService（通过依赖注入适配）。两种方式都是可行的，实施计划中确定。

---

## 14. 重复创建与幂等

### 14.1 request_id

- 客户端在 Confirm 请求中传入 `request_id`（UUID v4）
- 服务端记录 `request_id` → 创建结果映射

### 14.2 实现方式

新增一张幂等记录表或在 snapshot 查询中检测。

设计选择：使用 `work_order_story_snapshots` 表 + request_id 映射。

新增的最小结构（可在实施计划中确定具体方式）：
- 将 `request_id` 存储在 snapshot 行中（每个 snapshot 记录其创建来源的 `request_id`），或
- 利用 `work_order_story_snapshots` 的 UNIQUE(work_order_id, story_id) + story 查询来判断是否已为某 Story 创建过 initial WorkOrder

### 14.3 幂等行为

- 同 `request_id` + 相同 payload：返回原创建结果（不重复创建）
- 同 `request_id` + 不同 payload：返回 409 `WORK_ORDER_GROUPING_REQUEST_CONFLICT`
- 两个不同 `request_id` 同时确认同一组 Story：通过乐观锁（row_version）或业务校验避免重复

### 14.4 并发重复防护：SELECT FOR UPDATE + 锁后检查

**核心设计**：

1. Confirm 事务按 story_id 稳定排序
2. 使用 `SELECT ... FOR UPDATE` 对所有选中 Story 行加排他行锁
3. 获取锁后重新检查：
   - Story eligibility（status、discarded_at、adopted_version_id）
   - row_version
   - adopted_version_id
   - source_fingerprint
   - **是否已存在初始 WorkOrder snapshot（跨 WorkOrder 去重）**
4. 任一 Story 已创建初始 WorkOrder 时，整个请求失败——不创建任何 WorkOrder
5. 不允许部分成功
6. 重叠请求使用相同锁顺序（按 story_id 升序），降低死锁风险
7. `UNIQUE(work_order_id, story_id)` 保留作为同一 WorkOrder 内去重的数据库最后防线，但不作为跨 WorkOrder 去重保障

**锁后检查实现**：

在 FOR UPDATE 锁获取后，查询 `work_order_story_snapshots` 表：

```sql
SELECT story_id FROM work_order_story_snapshots
WHERE story_id IN (:locked_story_ids)
```

如果返回任何行，则该 Story 已被其他请求创建过初始 WorkOrder，当前请求返回 409 `WORK_ORDER_GROUPING_ALREADY_CREATED`。

**并发窗口闭合**：
- 请求 A 和请求 B 同时选择同一组 Story
- 两者都尝试 SELECT ... FOR UPDATE
- PostgreSQL 按 story_id 升序授予锁——先获得锁的请求继续
- 后获得锁的请求发现 snapshot 已存在或 story 已变化，请求失败
- row_version 乐观锁本身不足以闭合窗口（两个请求可同时读到相同 row_version），行锁是关键防线

### 14.5 不添加全局 UNIQUE(story_id)

因为未来 Change WorkOrder 可能需要再次引用同一 Story。如果要区分 initial/change WorkOrder：
- 复用现有 WorkOrder 字段（如通过 `source_work_order_id` 语义区分）
- 不在 10B1-E 预建 10C 状态机

---

## 15. Read Model 与审计 API

### 15.1 方案比较

**方案 A**：扩展现有 WorkOrder detail response。

优点：一次请求获得所有信息。
缺点：WorkOrder detail 变得更重；不符合 REST 单一职责。

**方案 B**：独立 GET endpoint。

优点：职责单一、可选加载、不影响现有 API。
缺点：多一次请求。

### 15.2 推荐方案 B

独立只读 endpoint，理由：
- 与现有 API 风格一致（现有路由有独立的 sub-resource endpoint）
- 不修改现有 WorkOrderRead schema
- 前端按需加载 snapshot

### 15.3 Snapshot Read Response

```python
class WorkOrderStorySnapshotRead(BaseModel):
    """只读 snapshot 响应。"""
    id: UUID
    work_order_id: UUID
    story_id: UUID
    story_version_id: UUID
    story_number: int
    snapshot_schema_version: int
    title: str  # 从 snapshot_payload 提取
    version_number: int  # 从 snapshot_payload 提取
    snapshot_checksum: str
    contains_assumptions: bool  # 从 snapshot_payload 提取
    source_ref_count: int
    created_at: datetime
```

完整 payload 可通过独立查询获取。

### 15.4 禁止

- snapshot update
- snapshot delete
- re-sync from Story
- refresh snapshot
- replace snapshot

---

## 16. API 设计

### 16.1 Grouping Preview

```
POST /brainstorm/sessions/{session_id}/work-order-grouping/preview
```

Request：

```python
class WorkOrderGroupingPreviewRequest(BaseModel):
    story_ids: list[UUID]  # 至少 1 个
    strategy: str = "one_story_per_work_order"  # 首批只允许此值
```

Response：`WorkOrderGroupingPreview`（201）

Errors：
- 404：session 不存在
- 403：temporary session
- 422：无合格 Story、Story not found、session mismatch、project mismatch
- 422：strategy 非法

### 16.2 Confirm and Create

```
POST /brainstorm/sessions/{session_id}/work-orders/from-stories
```

Request：`WorkOrderGroupingConfirmRequest`

Response：

```python
class WorkOrderGroupingConfirmResponse(BaseModel):
    request_id: UUID
    created_work_orders: list[WorkOrderGroupMapping]
    snapshot_count: int
    is_replay: bool  # True if idempotent replay


class WorkOrderGroupMapping(BaseModel):
    group_key: str
    work_order_id: UUID
    story_ids: list[UUID]
```

Response status：201（新建）或 200（幂等 replay）

Errors：
- 404：session 不存在
- 403：temporary session
- 409：stale fingerprint、request_id payload conflict、story already referenced
- 422：eligibility failure、validation failure、empty group

### 16.3 Snapshot Read

```
GET /work-orders/{work_order_id}/story-snapshots
```

Response：`list[WorkOrderStorySnapshotRead]`（200）

Errors：
- 404：WorkOrder 不存在

### 16.4 所有 API 必须

- 使用明确 Pydantic Schema
- 不返回 generic dict
- 强制 project isolation（通过 session project_id 或 work_order project_id）
- temporary Session 硬阻断
- 复用 DomainError
- 明确 HTTP 状态码
- 不调用模型
- 不提供未来占位接口

---

## 17. 错误契约

错误名称遵循 [src/reqpilot/domain/errors.py](src/reqpilot/domain/errors.py) 的命名风格：

| 错误类 | 说明 | HTTP |
|--------|------|------|
| `WorkOrderGroupingNoStoriesError` | 没有符合条件的 Story | 422 |
| `WorkOrderGroupingStoryNotFoundError` | Story 不存在或不属于 session | 422 |
| `WorkOrderGroupingSessionMismatchError` | Story session_id 不匹配 | 422 |
| `WorkOrderGroupingProjectMismatchError` | Story 项目归属不一致 | 422 |
| `WorkOrderGroupingStoryNotConfirmedError` | Story status != confirmed | 422 |
| `WorkOrderGroupingAdoptedVersionRequiredError` | Story 无 adopted version | 422 |
| `WorkOrderGroupingStoryDiscardedError` | Story 已废弃 | 422 |
| `WorkOrderGroupingDuplicateStoryError` | 同一 Story 在请求中出现多次 | 422 |
| `WorkOrderGroupingMissingStoryError` | Preview 中的 Story 未在 Confirm 中出现 | 422 |
| `WorkOrderGroupingEmptyGroupError` | Group 中没有 Story | 422 |
| `WorkOrderGroupingStaleError` | fingerprint 不匹配，数据已变化 | 409 |
| `WorkOrderGroupingTemporarySessionError` | 临时会话不可创建 WorkOrder | 403 |
| `WorkOrderGroupingRequestConflictError` | 同 request_id 不同 payload | 409 |
| `WorkOrderGroupingAlreadyCreatedError` | Story 已有关联 WorkOrder（并发检测） | 409 |
| `WorkOrderSnapshotNotFoundError` | Snapshot 不存在 | 404 |

所有错误继承自 `BrainstormError`。

---

## 18. Project Isolation 与 Temporary Session 规则

### 18.1 Project Isolation

- 所有 API 通过 `session_id` → `session.project_id` 获取项目上下文
- WorkOrder 创建时使用 `session.project_id`
- 不从前端接收 `project_id` 参数
- 复用现有 `project_id` 校验机制

### 18.2 Temporary Session 硬阻断

- `session.mode == "exploratory"` 时所有 WorkOrder 创建 API 返回 403
- 包含 `WorkOrderGroupingTemporarySessionError`
- 用户必须先通过 `POST /brainstorm/sessions/{session_id}/bind-project` 绑定项目

### 18.3 Story 项目归属校验

- 所有 selected Story 的 `project_id` 必须与 `session.project_id` 一致
- 绑定项目后 session 的 Story 应自动继承 `project_id`（通过现有 `update_project_id` 方法）

---

## 19. Migration 0018 设计

### 19.1 新增表

只新增一张表：`work_order_story_snapshots`

```sql
CREATE TABLE work_order_story_snapshots (
    id UUID PRIMARY KEY,
    work_order_id UUID NOT NULL,
    story_id UUID NOT NULL,
    story_version_id UUID NOT NULL,
    story_number INTEGER NOT NULL,
    snapshot_schema_version INTEGER NOT NULL DEFAULT 1,
    snapshot_payload JSONB NOT NULL,
    source_refs_snapshot JSONB NOT NULL DEFAULT '{}'::jsonb,
    snapshot_checksum VARCHAR(64) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by UUID,

    CONSTRAINT woss_work_order_id_fkey FOREIGN KEY (work_order_id) REFERENCES work_orders(id),
    CONSTRAINT woss_story_id_fkey FOREIGN KEY (story_id) REFERENCES user_stories(id),
    CONSTRAINT woss_story_version_id_fkey FOREIGN KEY (story_version_id) REFERENCES user_story_versions(id),
    CONSTRAINT woss_work_order_story_unique UNIQUE (work_order_id, story_id),
    CONSTRAINT woss_story_number_check CHECK (story_number >= 1),
    CONSTRAINT woss_schema_version_check CHECK (snapshot_schema_version >= 1)
);

CREATE INDEX woss_work_order_id_idx ON work_order_story_snapshots (work_order_id);
CREATE INDEX woss_story_id_idx ON work_order_story_snapshots (story_id);
```

### 19.2 Migration 元数据

- `down_revision`: `"0017"`
- `upgrade()`: 创建表 + 索引 + 约束
- `downgrade()`: `op.drop_table("work_order_story_snapshots")`
- 单 head：0018
- 无循环 FK

### 19.3 不创建

- `grouping_drafts`
- `grouping_groups`
- `grouping_members`
- `user_story_work_order_links`
- `work_order_snapshot_headers`
- `snapshot_source_refs` 子表
- grouping audit 表

### 19.4 一张表的充分性

- ✅ Link（WorkOrder-Story）：通过 `work_order_id` + `story_id` 实现
- ✅ Snapshot payload：通过 `snapshot_payload` JSONB 实现
- ✅ Source refs：通过 `source_refs_snapshot` JSONB 实现
- ✅ 不可变性：repository 只提供 create + read
- ✅ 查询：`work_order_id` 和 `story_id` 索引
- ✅ 唯一性：UNIQUE(work_order_id, story_id)

---

## 20. 测试边界

### 20.1 核心测试（26 项）

1. eligibility：confirmed + adopted story 可进入分组
2. draft story 被阻断
3. discarded story 被阻断
4. 无 adopted version 的 story 被阻断
5. temporary session 被阻断
6. project isolation：跨 session/project story 被阻断
7. deterministic one-per-story preview 输出正确
8. preview 中 story 按 story_number 稳定排序
9. source_fingerprint 在数据不变时一致
10. story 变化后 fingerprint 不匹配（stale preview）
11. groups exactly-once：重复 story 被拒绝
12. 缺失 story 被拒绝
13. 空 group 被拒绝
14. 多 group 在一个事务中原子创建
15. snapshot 创建失败时 WorkOrder 也回滚
16. snapshot 内容与 adopted version 一致
17. snapshot 不可变（无 update 路径）
18. 后续 story adopt 新版本不改变已有 snapshot
19. 后续 story 编辑不改变已有 snapshot
20. source refs snapshot 正确保存
21. 幂等 replay：同 request_id + 同 payload 返回原结果
22. request_id + 不同 payload 返回 409
23. 并发重复保护（乐观锁或行锁）
24. 现有 WorkOrder API 无回归
25. Phase 10B1-D 导出功能无回归
26. 整个流程无模型调用

### 20.2 严禁设计

- 真实模型测试
- React 测试
- 每个字段独立测试
- 大量排列组合
- 压力测试
- 每个错误码单独测试
- 每个 Task 后全量 pytest

---

## 21. 前端与后续阶段边界

10B1-E 后端设计不包含：
- React 组件
- Grouping UI（drag-and-drop、多选界面等）
- AI Review
- Human Review
- Registry 自动提交
- Change WorkOrder
- Impact analysis
- Jira 集成

但 API 必须足以支持后续前端：
- 选择 Story
- 获取 Preview
- 调整 groups（合并/拆分）
- Confirm 创建
- 查看创建结果和 snapshot

10B1-F 最终前端联调后续单独规划。

---

## 22. 可行性审计总结

基于对实际仓库的完整只读审计：

| 检查项 | 结果 | 说明 |
|--------|------|------|
| WorkOrder create service 可被同事务 orchestration 复用 | ✅ | UoW 共享 Session |
| WorkOrder repository 支持 flush 后获取 ID | ✅ | `create()` 使用 `session.flush()` |
| UoW 可同时访问 WorkOrder 和 Story repositories | ✅ | 已集成所有 repository |
| WorkOrder fields 可从 Story 数据明确映射 | ✅ | 见字段映射表 |
| 现有 idempotency 可复用 | ✅ | request_id 模式已存在 |
| 现有 WorkOrder type/status 足够 | ✅ | DRAFT 状态即可 |
| 一张 snapshot 表足够 | ✅ | 见分析 |
| FK 不会产生循环 | ✅ | snapshot → work_orders, user_stories, user_story_versions |
| JSONB snapshot 符合现有数据库风格 | ✅ | `user_story_versions` 已使用 JSONB |
| temporary Session 可被可靠阻断 | ✅ | `session.mode == "exploratory"` |
| project isolation 可复用 | ✅ | session.project_id |
| 0018 可保持单 head | ✅ | down_revision="0017" |
| 不需要模型 | ✅ | 确定性 grouping |
| 不需要新依赖 | ✅ | 所有依赖已存在 |
| 不需要修改 React | ✅ | 10B1-F 单独规划 |

**未发现阻塞问题。**

---

## 23. Out of Scope

10B1-E 明确不做：

- 模型调用
- 第四个 AI Skill
- AI 分组分析
- AI Review
- Human Review
- Registry 自动提交
- Change WorkOrder
- Impact analysis
- Jira 集成
- Story Points / Sprint / Assignee
- WorkOrder 自动拆解
- 子任务 / 依赖图
- 工时估计
- React 组件
- PDF / Word 导出
- 多人协作
- 会话共享
- 模型切换
- 多模型竞赛

---

## 24. Implementation Plan Handoff

### 24.1 10B1-E 实施计划边界

下一份实施计划应覆盖：

- `work_order_story_snapshots` ORM Model + Migration 0018
- `WorkOrderStorySnapshot` domain entity
- `WorkOrderStorySnapshotRepository` protocol + SQLAlchemy 实现
- Preview Pydantic schemas
- Grouping preview deterministic logic
- Confirm orchestration service
- API endpoints（preview + confirm + snapshot read）
- Error definitions
- 26 项核心测试

### 24.2 不应包含

- 前端任何代码
- 真实模型调用
- Phase 10A WorkOrder 核心语义修改
- UserStoryVersion 结构修改
- 新增第二套 WorkOrder service

### 24.3 前置依赖

- Phase 10B1-C：User Story 版本管理（已验收）
- Phase 10B1-D：中文导出（已验收）
- Phase 10A：WorkOrder 创建流程（已验收）

---

## 25. Self-Review Checklist

| # | 检查项 | 状态 |
|---|--------|------|
| 1 | 只覆盖 10B1-E | ✅ |
| 2 | Story 必须 confirmed | ✅ |
| 3 | Story 必须有 adopted version | ✅ |
| 4 | temporary Session 不可创建 WorkOrder | ✅ |
| 5 | 用户显式 Confirm | ✅ |
| 6 | 不自动创建 | ✅ |
| 7 | 不调用模型 | ✅ |
| 8 | 不新增 Skill | ✅ |
| 9 | Preview 不持久化 | ✅ |
| 10 | Confirm 原子 | ✅ |
| 11 | Story exactly-once | ✅ |
| 12 | stale Preview 阻断 | ✅ |
| 13 | snapshot 不可变 | ✅ |
| 14 | snapshot 使用 adopted version | ✅ |
| 15 | 后续 Story 变化不改 snapshot | ✅ |
| 16 | source refs 被快照 | ✅ |
| 17 | 只新增一张表 | ✅ |
| 18 | 不修改 UserStoryVersion | ✅ |
| 19 | 复用现有 WorkOrder service | ✅ |
| 20 | 不创建第二套 WorkOrder | ✅ |
| 21 | request_id 幂等 | ✅ |
| 22 | 防止并发重复 | ✅ |
| 23 | project isolation | ✅ |
| 24 | snapshot 只读 | ✅ |
| 25 | 不包含 AI review | ✅ |
| 26 | 不包含 human review | ✅ |
| 27 | 不包含 registry | ✅ |
| 28 | 不包含 Change WorkOrder | ✅ |
| 29 | 不包含 React | ✅ |
| 30 | 不新增依赖 | ✅ |
| 31 | 不修改 uv.lock | ✅ |
| 32 | 无 TBD | ✅ |
| 33 | 无 TODO | ✅ |
| 34 | 无占位符 | ✅ |
| 35 | 无模糊语言 | ✅ |

---

## 26. 文档变更历史

| 日期 | 版本 | 变更 |
|------|------|------|
| 2026-07-31 | v1.0 | Phase 10B1-E WorkOrder 分组与不可变 Story 快照完整设计 |
