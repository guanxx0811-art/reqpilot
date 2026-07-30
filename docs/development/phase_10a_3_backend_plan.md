# Phase 10A-3 后端实施计划：人工审核与需求登记

> 状态：计划阶段，未开始实施。
> 上一批次：Phase 10A-2 后端已封板（`594e4a4`）。

## 范围

Phase 10A-3 实现工作单四阶段流程中的第三阶段（人工审核）和第四阶段（记入需求登记表）。

### 纳入

1. 人工审核任务模型。
2. 每条 AI 候选的四种审核决定。
3. 保存人工修改后的正式需求内容。
4. 需求登记（写入 Requirement Registry）。
5. 版本更新与替代关系。
6. 登记失败重试。
7. 工作单完成状态。

### 不纳入

- Streamlit 人工审核页面（UI 已冻结）。
- React 人工审核页面（独立分支）。
- 重新评审（10A-4）。
- 作废（10A-4）。
- 编辑锁（10A-4）。
- AI 助手（10B）。
- 真实模型调用。

## 当前基线

### 已有资产

| 资产 | 路径 | 说明 |
| --- | --- | --- |
| Requirement 实体 | `domain/requirements/entity.py` | 稳定业务身份，含 status、current_version |
| RequirementVersion 实体 | `domain/requirements/entity.py` | 不可变完整快照 |
| RequirementRepository | `domain/requirements/repository.py` | create_with_initial_version、append_version、get_current_version |
| RequirementStatus | `domain/enums.py` | DRAFT / NEEDS_CLARIFICATION / CONFIRMED / REJECTED / SUPERSEDED / IMPLEMENTED |
| ReviewDecision 实体 | `domain/reviews/review_decision.py` | approve/reject 二元决定（P5-B4-I2） |
| WorkOrder 实体 | `domain/work_orders/entity.py` | 含 phase、status、current_review_run_id |
| WorkOrderPhase | `domain/enums.py` | DOCUMENT_PREPARATION / AI_REVIEW / HUMAN_REVIEW / REQUIREMENT_REGISTRATION |
| WorkOrderStatus | `domain/enums.py` | AWAITING_HUMAN_REVIEW / HUMAN_REVIEW_IN_PROGRESS / REGISTRATION_IN_PROGRESS / REGISTRATION_FAILED / COMPLETED |
| WorkOrderAIService | `application/services/work_order_ai_service.py` | 已有 submit_for_human_review 推进到 HUMAN_REVIEW |
| Migration 0009 | `alembic/versions/` | latest head |
| EvidenceRepository | `domain/evidence/repository.py` | link_to_requirement_version、list_for_requirement_version |

### 关键差异：P5-B4-I2 ReviewDecision vs Phase 10A-3 人工审核决定

P5-B4-I2 的 `ReviewDecision`（approve/reject）是对整个 ReviewRun 的二元决定，用于 LangGraph 工作流的 `human_review` interrupt 节点。

Phase 10A-3 需要的是**逐条需求候选**的四种审核决定，是业务层的人工审核，不依赖 LangGraph：

| P5-B4-I2 | Phase 10A-3 |
| --- | --- |
| 整体 ReviewRun 级别 | 逐条 AI 候选级别 |
| approve / reject | confirmed / confirmed_after_edit / clarification_required / rejected |
| 绑定 workflow_execution_id | 绑定 work_order_id + review_run_id |
| LangGraph interrupt/resume | 直接服务层调用，无 graph |

两者是独立的领域概念，不相互替代。

## 任务分解（6 个任务）

### 任务 1：人工审核决定领域模型与 Migration

**数据模型**：新建 `WorkOrderReviewDecision` 实体。

```python
@dataclass(frozen=True, slots=True)
class WorkOrderReviewDecision:
    project_id: UUID
    work_order_id: UUID
    review_run_id: UUID
    requirement_id: UUID          # 对应的 AI 候选（Requirement）
    decision: WorkOrderReviewDecisionType  # 枚举
    edited_content: dict | None   # confirmed_after_edit 时的修改后内容
    clarification_question: str | None  # clarification_required 时的澄清问题
    comment: str | None           # 审核备注
    actor_id: str | None
    decided_at: datetime
    id: UUID
```

**枚举**：

```python
class WorkOrderReviewDecisionType(StrEnum):
    CONFIRMED = "confirmed"                      # 确认，直接登记
    CONFIRMED_AFTER_EDIT = "confirmed_after_edit" # 修改后确认，保存修改后内容再登记
    CLARIFICATION_REQUIRED = "clarification_required"  # 待澄清，不进登记表
    REJECTED = "rejected"                        # 驳回，保留审计，不进登记表
```

**Migration 0010**：创建 `work_order_review_decisions` 表。

列：
- id UUID PK
- project_id UUID NOT NULL FK → projects
- work_order_id UUID NOT NULL FK → work_orders
- review_run_id UUID NOT NULL FK → review_runs
- requirement_id UUID NOT NULL FK → requirements
- decision VARCHAR NOT NULL（CHECK IN 四种值）
- edited_content JSONB（nullable）
- clarification_question TEXT（nullable）
- comment TEXT（nullable）
- actor_id VARCHAR(128)（nullable）
- decided_at TIMESTAMPTZ NOT NULL
- created_at TIMESTAMPTZ NOT NULL

约束：
- UNIQUE(project_id, work_order_id, review_run_id, requirement_id) — 每条 AI 候选只能有一个决定
- submission_id 幂等（可选：UNIQUE(project_id, submission_id)）

**交付**：
- `domain/work_orders/work_order_review_decision.py`（实体 + 枚举）
- `domain/work_orders/work_order_review_decision_repository.py`（Repository Protocol）
- `alembic/versions/0010_add_work_order_review_decisions.py`
- ORM model + repository 实现

### 任务 2：批量提交审核决定 Service

**WorkOrderReviewService.submit_decisions()**

输入：
- project_id
- work_order_id
- list of (requirement_id, decision, edited_content?, clarification_question?, comment?)
- submission_id（幂等 key）

校验：
1. 工作单存在且当前阶段为 HUMAN_REVIEW。
2. 当前有效 ReviewRun 存在且已完成。
3. 所有 requirement_id 都属于当前有效 ReviewRun。
4. 至少有一条决定。
5. 每种决定类型的必填字段：
   - confirmed：无额外必填
   - confirmed_after_edit：edited_content 必填，含 title/description/requirement_type/risk_level
   - clarification_required：clarification_question 必填
   - rejected：无额外必填
6. submission_id 幂等：已存在相同 submission_id 则返回已有结果。

事务内：
1. 获取行锁（SELECT FOR UPDATE on work_order）。
2. 逐条写入 WorkOrderReviewDecision。
3. 如果 submission_id 唯一约束冲突 → 幂等返回。
4. 推进工作单状态：AWAITING_HUMAN_REVIEW → HUMAN_REVIEW_IN_PROGRESS。

**交付**：
- `application/services/work_order_review_service.py`（新建）
- 直接测试：幂等、校验、事务回滚

### 任务 3：全部决定完成后触发需求登记

**WorkOrderRegistrationService.register_requirements()**

前置校验：
1. 工作单当前阶段为 HUMAN_REVIEW，状态为 HUMAN_REVIEW_IN_PROGRESS。
2. 当前有效 ReviewRun 的所有 AI 候选都已做出决定。
3. 不存在未决定的候选 → 否则拒绝。

登记逻辑（按决定类型分发）：

**confirmed**：
1. AI 候选的 Requirement 已存在（在 ReviewRun 执行时创建）。
2. 更新 Requirement.status → CONFIRMED。
3. 更新 RequirementVersion（当前内容不变，标记为正式版本）。

**confirmed_after_edit**：
1. 更新 Requirement.status → CONFIRMED。
2. 创建新 RequirementVersion（version_number + 1），内容来自 edited_content。
3. Evidence 链接从旧版本复制到新版本。

**clarification_required**：
1. 更新 Requirement.status → NEEDS_CLARIFICATION。
2. 将澄清问题写入 RequirementVersion.description 或专门的 clarification 字段。
3. **不进需求登记表**，但在工作单中标记为待澄清。

**rejected**：
1. 更新 Requirement.status → REJECTED。
2. 保留 Requirement 和 RequirementVersion 作为审计记录。
3. **不进需求登记表**。

**版本关联**：
- 如果同一 origin_key 的旧版本 Requirement 存在且状态为 CONFIRMED/IMPLEMENTED → 旧版本标记为 SUPERSEDED。
- 新旧关联关系记录（可选：在 Requirement 上增加 superseded_by_requirement_id）。

事务边界：
- 整个登记过程在一个 UoW 事务内完成。
- 所有 Requirement 状态更新 + RequirementVersion 追加在同一事务。
- 任一操作失败 → 整体回滚，工作单标记为 REGISTRATION_FAILED。

**交付**：
- `application/services/work_order_registration_service.py`（新建）
- 直接测试：四种决定类型的登记路径、版本替代关系、事务原子性

### 任务 4：工作单完成与登记失败重试

**完成路径**：
1. 所有决定已记录。
2. 需求登记全部成功。
3. 工作单推进：phase → REQUIREMENT_REGISTRATION，status → COMPLETED。

**登记失败处理**：
1. 登记过程中任何异常（DB 约束、连接断开等）→ 事务回滚。
2. 工作单 status → REGISTRATION_FAILED。
3. 已写入的决定保留（WorkOrderReviewDecision 已持久化）。
4. 用户可重试：重新调用 register_requirements()。
5. 重试时：
   - 已有决定不变。
   - 已成功登记的 Requirement 幂等跳过（status 已为 CONFIRMED/NEEDS_CLARIFICATION/REJECTED）。
   - 仅处理未登记的候选。

**重试 API**：
- `POST /projects/{pid}/work-orders/{wid}/register`（幂等，可多次调用直到成功）。

**交付**：
- 重试逻辑集成到 WorkOrderRegistrationService。
- 直接测试：登记失败 → 重试成功、幂等重试

### 任务 5：API 端点

新增端点：

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/projects/{pid}/work-orders/{wid}/review-decisions` | 批量提交审核决定 |
| GET | `/projects/{pid}/work-orders/{wid}/review-decisions` | 列出已做出的决定 |
| POST | `/projects/{pid}/work-orders/{wid}/register` | 触发需求登记 |
| GET | `/projects/{pid}/work-orders/{wid}/registration-result` | 查看登记结果摘要 |

**Request/Response Schema**：
- `SubmitDecisionsRequest`：submission_id + list of decision entries
- `SubmitDecisionsResponse`：accepted count + idempotent flag
- `RegistrationResultResponse`：confirmed/confirmed_after_edit/clarification_required/rejected 各多少条，新增/更新/替代 各多少条

**依赖注入**：
- `WorkOrderReviewService` 和 `WorkOrderRegistrationService` 接入 DI 容器。
- 复用现有 `get_uow_factory`、`get_version_repo`。

**交付**：
- `apps/api/schemas/work_order_review.py`（新增）
- `apps/api/routers/work_orders.py`（扩展）
- API contract 测试（Mock transport）

### 任务 6：直接测试与集成链路

**直接测试范围**：

| 测试类别 | 文件 | 覆盖 |
| --- | --- | --- |
| 领域实体 | `tests/unit/domain/test_work_order_review_decision.py` | 枚举值、实体构造、校验 |
| Repository | `tests/integration/test_work_order_review_decision_repository.py` | CRUD、唯一约束、幂等 |
| Service | `tests/unit/application/test_work_order_review_service.py` | 校验、幂等、四种决定类型 |
| Service | `tests/unit/application/test_work_order_registration_service.py` | 登记分发、版本替代、失败重试 |
| API | `tests/unit/api/test_work_orders_review_api.py` | Schema 校验、端点 contract |
| 集成链路 | `tests/integration/test_phase_10a3_core_chain.py` | 完整链路：审核决定 → 登记 → 完成 |

**一条核心集成链路**：
1. 创建工作单（文档准备阶段）。
2. 保存文档准备 → 提交 AI 评审 → fake worker 执行。
3. 逐条提交四种审核决定。
4. 触发需求登记。
5. 验证 Requirement.status 变更、RequirementVersion 更新。
6. 验证工作单 phase=REQUIREMENT_REGISTRATION、status=COMPLETED。

**质量门**：
- Ruff Check（仅修改文件）。
- Ruff Format Check（仅修改文件）。
- mypy（仅新增/修改代码，不治理已有错误）。
- git diff --check。

## 数据流

```
工作单 HUMAN_REVIEW (status: AWAITING_HUMAN_REVIEW)
    │
    ├─ POST review-decisions ──→ 写入 WorkOrderReviewDecision × N
    │   (status → HUMAN_REVIEW_IN_PROGRESS)
    │
    └─ POST register ──→ 逐条分发：
            │
            ├─ confirmed → Requirement.status = CONFIRMED
            │               RequirementVersion 标记正式
            │
            ├─ confirmed_after_edit → Requirement.status = CONFIRMED
            │                         新 RequirementVersion (edited_content)
            │                         Evidence 复制
            │
            ├─ clarification_required → Requirement.status = NEEDS_CLARIFICATION
            │                           不进登记表
            │
            └─ rejected → Requirement.status = REJECTED
                          不进登记表
            │
            └─ 版本替代 → 旧 CONFIRMED/IMPLEMENTED → SUPERSEDED
            │
    ──→ WorkOrder: phase = REQUIREMENT_REGISTRATION
         status = COMPLETED
```

## 事务与幂等

- 审核决定写入：submission_id 唯一约束保证幂等。
- 需求登记：整批原子，任一失败整体回滚。
- 重试：已登记的 Requirement 幂等跳过（按 status 判断）。
- 所有写操作在同一 UoW 事务内。

## 审计

- WorkOrderReviewDecision 不可变（frozen dataclass），不提供更新/删除 API。
- rejected 和 clarification_required 的候选保留完整审计记录。
- RequirementVersion 不可变，每次编辑生成新版本号。
- 登记失败记录在 WorkOrder.status 中（REGISTRATION_FAILED），可查询。

## 不在本批实现

- Streamlit 人工审核交互页面。
- React 前端。
- AI 助手建议。
- 编辑锁。
- 自动保存。
- 上版参考快照（10A-4）。
- 重新评审（10A-4）。
- 作废（10A-4）。
- 真实模型调用。
