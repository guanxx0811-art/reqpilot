# Phase 10B1-F3 Work Order Creation UI 设计

## 1. 背景和目标

### 1.1 当前状态

Phase 10B1-Frontend Foundation 已完成以下 UI 能力：

- **AI 需求助手**（Chat-first）：Session 管理、Turn-based 对话、结论分析面板、Context Selection。
- **User Story Workspace**：Story 列表面板、详情面板、版本时间线、版本 diff、编辑抽屉、确认/废弃/adopt 操作。
- **Work Order 列表/详情/人工审核**：WorkOrderListPage、WorkOrderDetailPage、HumanReviewTaskPage，以及 `CreateWorkOrderDialog`（手动创建）。

当前缺失的能力是：**从已确认的 User Story 一键生成 WorkOrder**。这就是 Phase 10B1-F3 的范围。

### 1.2 后端已验收能力

Phase 10B1-E 提供以下三个端点，已由后端实现并验证：

| 端点 | 方法 | 说明 |
|------|------|------|
| `/brainstorm/sessions/{session_id}/work-order-grouping/preview` | POST | 分组预览 |
| `/brainstorm/sessions/{session_id}/work-orders/from-stories` | POST | 原子创建 |
| `/work-orders/{work_order_id}/story-snapshots` | GET | 查看 Story 快照 |

### 1.3 设计目标

1. 在 User Story Workspace 的 Story 列表头部增加「生成 WorkOrder」入口。
2. 用户选择 eligible Story → 预览分组 → 确认创建 → 展示结果。
3. 固定策略（一条 Story 一个 WorkOrder），不做手动调整。
4. 完整覆盖幂等、并发、错误和 Mock 模式。

### 1.4 明确不做

- 手动调整分组（拖拽、合并、拆分）。
- 多 Story 合并为一个 WorkOrder。
- AI 分组策略。
- WorkOrder 编辑（F3 只负责创建，编辑是已有功能）。
- 后端修改。
- 新依赖。
- Story 高级操作（adopt、refine、discard 等仍走已有 UI）。

---

## 2. 后端 API 确认

以下信息从后端实际代码确认（只读目录 `D:/开发/reqpilot-phase10b1`）。

### 2.1 Preview Endpoint

```
POST /brainstorm/sessions/{session_id}/work-order-grouping/preview
```

**Request Body：**

```json
{
  "story_ids": ["uuid", ...],
  "strategy": "one_story_per_work_order"
}
```

| 字段 | 类型 | 约束 |
|------|------|------|
| `story_ids` | `list[UUID]` | `min_length=1`，来源 `WorkOrderGroupingPreviewRequest` |
| `strategy` | `str` | 固定 `"one_story_per_work_order"`，`max_length=50` |

**Response Body（200）：**

```json
{
  "session_id": "uuid",
  "project_id": "uuid",
  "selected_story_ids": ["uuid", ...],
  "strategy": "one_story_per_work_order",
  "groups": [
    {
      "group_key": "story-{story_id}",
      "suggested_title": "string",
      "suggested_description": "string",
      "story_ids": ["uuid"],
      "story_summaries": [
        {
          "story_id": "uuid",
          "story_number": 1,
          "title": "string",
          "status": "confirmed",
          "adopted_version_id": "uuid",
          "version_number": 1,
          "contains_assumptions": false
        }
      ],
      "acceptance_criteria_preview": ["string", ...],
      "assumptions_warning": false,
      "source_version_ids": ["uuid", ...]
    }
  ],
  "warnings": ["string", ...],
  "source_fingerprint": "string (hash)",
  "generated_at": "2026-08-01T00:00:00Z"
}
```

关键字段说明：
- `source_fingerprint`：后端根据选定 Story ID 集合 + 各自 adopted version ID 计算的哈希。前端存储此值，在 confirm 时回传以检测过期。
- `generated_at`：预览生成时间戳，用于 UI 展示「预览已过期」提示。
- `group_key`：固定策略下为 `"story-{story_id}"`，一个 group 只包含一个 Story。
- `suggested_title` / `suggested_description`：后端根据 Story 内容生成的建议名称和描述，前端在 confirm 时原样回传。

**错误状态码：**

| 状态码 | 触发条件 | 后端错误类 |
|--------|---------|-----------|
| 403 | 临时 Session | `WorkOrderGroupingTemporarySessionError` |
| 404 | Session 不存在 | `NotFoundError` |
| 422 | `story_ids` 为空 | `WorkOrderGroupingNoStoriesError` |
| 422 | Story 不属于当前 Session | `WorkOrderGroupingSessionMismatchError` |
| 422 | Story 不属于当前 Project | `WorkOrderGroupingProjectMismatchError` |
| 422 | Story 不存在 | `WorkOrderGroupingStoryNotFoundError` |
| 422 | Story 未 confirmed | `WorkOrderGroupingStoryNotConfirmedError` |
| 422 | Story 无 adopted version | `WorkOrderGroupingAdoptedVersionRequiredError` |
| 422 | Story 已 discarded | `WorkOrderGroupingStoryDiscardedError` |

### 2.2 Create Endpoint

```
POST /brainstorm/sessions/{session_id}/work-orders/from-stories
```

**Request Body：**

```json
{
  "request_id": "uuid",
  "expected_source_fingerprint": "string",
  "groups": [
    {
      "group_key": "story-{story_id}",
      "name": "string (1-200)",
      "original_requirement": "string (min 1)",
      "background": "string | null",
      "ai_review_goal": "string | null",
      "user_business_version": "string | null",
      "story_ids": ["uuid"]
    }
  ]
}
```

| 字段 | 类型 | 约束 |
|------|------|------|
| `request_id` | `UUID` | 前端生成，幂等键 |
| `expected_source_fingerprint` | `str` | 与 preview 返回的 `source_fingerprint` 严格一致 |
| `groups` | `list` | `min_length=1` |
| `groups[].group_key` | `str` | 来自 preview 的 `group_key` |
| `groups[].name` | `str` | `min_length=1, max_length=200` |
| `groups[].original_requirement` | `str` | `min_length=1` |
| `groups[].story_ids` | `list[UUID]` | `min_length=1` |

**Response Body（201）：**

```json
{
  "request_id": "uuid",
  "created_work_orders": [
    {
      "group_key": "story-{story_id}",
      "work_order_id": "uuid",
      "story_ids": ["uuid"]
    }
  ],
  "snapshot_count": 1,
  "is_replay": false
}
```

关键字段说明：
- `is_replay`：`true` 表示相同 `request_id` 的重放响应（幂等），前端可据此跳过重复提示。
- `snapshot_count`：创建的 Story Snapshot 总数。
- `created_work_orders`：每个 group 对应的 WorkOrder 映射。

**错误状态码：**

| 状态码 | 触发条件 | 后端错误类 |
|--------|---------|-----------|
| 403 | 临时 Session | `WorkOrderGroupingTemporarySessionError` |
| 404 | Session 不存在 | `NotFoundError` |
| 409 | fingerprint 不匹配（preview 过期） | `WorkOrderGroupingStaleError` |
| 409 | 相同 request_id 但 payload 不同 | `WorkOrderGroupingRequestConflictError` |
| 409 | Story 已被其他 WorkOrder 使用 | `WorkOrderGroupingAlreadyCreatedError` |
| 422 | `request_id` 非有效 UUID | 手动校验 |
| 422 | `groups` 为空 | `WorkOrderGroupingEmptyGroupError` |
| 422 | Story 重复出现在多个 group | `WorkOrderGroupingDuplicateStoryError` |
| 422 | Story 不合法（与 preview 422 相同） | 同上 preview 422 各错误 |

### 2.3 Snapshot Endpoint

```
GET /work-orders/{work_order_id}/story-snapshots
```

**Response Body（200）：**

```json
[
  {
    "id": "uuid",
    "work_order_id": "uuid",
    "story_id": "uuid",
    "story_version_id": "uuid",
    "story_number": 1,
    "snapshot_schema_version": 1,
    "title": "string",
    "version_number": 1,
    "snapshot_checksum": "string",
    "contains_assumptions": false,
    "source_ref_count": 3,
    "created_at": "2026-08-01T00:00:00Z"
  }
]
```

说明：
- 只读端点，用于展示 WorkOrder 创建时对应的 Story 版本快照。
- `snapshot_checksum` 可用于验证快照完整性。
- 此端点挂载在独立 router（`prefix="/work-orders"`），不在 `/brainstorm` 路径下。

### 2.4 Fingerprint 规则

- `source_fingerprint` 由后端 `WorkOrderGroupingService.build_preview()` 生成。
- 算法基于：选定 Story ID 集合（排序）+ 各自 `adopted_version_id`。
- 任何 Story 的 adopted version 发生变化后，fingerprint 必然改变。
- 前端职责：在 preview → confirm 之间原样保存并回传，不自行计算或修改。

### 2.5 request_id 规则

- 前端在用户点击「确认创建」时生成一个 UUID v4。
- 同一组 Story 选择的 confirm 使用同一 `request_id`。
- Story 选择变化后（用户重新 preview），前端必须生成新的 `request_id`。
- 后端以 `(request_id, payload)` 做幂等：相同 `request_id` + 相同 payload → 返回 `is_replay: true`；相同 `request_id` + 不同 payload → 409 `WorkOrderGroupingRequestConflictError`。

### 2.6 错误 detail 格式

所有错误响应格式为 FastAPI 默认：

```json
{
  "detail": "错误描述字符串"
}
```

前端 `apiClient` 已处理此格式，通过 `ApiError.detail` 暴露。

---

## 3. 用户流程

```
┌──────────────────────────────────────────────────────────────────┐
│  Story Workspace（StoryListPanel 头部）                           │
│                                                                  │
│  ┌────────────────────────────────────────────────────────────┐ │
│  │ Story 列表 (5)                    [生成 WorkOrder] ← 新增   │ │
│  └────────────────────────────────────────────────────────────┘ │
│                                                                  │
│  点击 [生成 WorkOrder]                                            │
│       │                                                          │
│       ▼                                                          │
│  ┌────────────────────────────────────────────────────────────┐ │
│  │ Step 1: Story Selection Modal                               │ │
│  │                                                             │ │
│  │ ☑ #1 用户登录           confirmed  v3                       │ │
│  │ ☐ #2 权限管理           draft       —    ← 禁用：未确认      │ │
│  │ ☑ #3 数据导出           confirmed  v1                       │ │
│  │ ☐ #4 通知推送           discarded   —    ← 禁用：已废弃      │ │
│  │ ☐ #5 报表生成           confirmed  —    ← 禁用：无 adopted   │ │
│  │                                                             │ │
│  │ 临时 Session 时：显示 inline error，禁用所有勾选              │ │
│  │                                                             │ │
│  │                              [取消]  [预览分组]              │ │
│  └────────────────────────────────────────────────────────────┘ │
│       │                                                          │
│       ▼ (调用 preview API)                                       │
│  ┌────────────────────────────────────────────────────────────┐ │
│  │ Step 2: Preview Modal                                       │ │
│  │                                                             │ │
│  │ 分组预览                                        ⓘ 不可变快照  │ │
│  │                                                             │ │
│  │ ┌─ Group 1 ──────────────────────────────────────────────┐ │ │
│  │ │ WorkOrder 名称: 用户登录                                │ │ │
│  │ │ 来源 Story:  #1 用户登录 (confirmed, v3)               │ │ │
│  │ │ 验收标准预览:                                           │ │ │
│  │ │   • 用户输入账号密码后成功登录                           │ │ │
│  │ │   • 错误密码时显示提示                                  │ │ │
│  │ │ ⚠ 包含假设                                              │ │ │
│  │ └────────────────────────────────────────────────────────┘ │ │
│  │                                                             │ │
│  │ ┌─ Group 2 ──────────────────────────────────────────────┐ │ │
│  │ │ WorkOrder 名称: 数据导出                                │ │ │
│  │ │ 来源 Story:  #3 数据导出 (confirmed, v1)               │ │ │
│  │ │ 验收标准预览:                                           │ │ │
│  │ │   • 支持 CSV/Excel 格式导出                              │ │ │
│  │ └────────────────────────────────────────────────────────┘ │ │
│  │                                                             │ │
│  │ 共 2 个 WorkOrder 待创建                                    │ │
│  │                                                             │ │
│  │              [返回选择]  [确认创建 (2)]                      │ │
│  └────────────────────────────────────────────────────────────┘ │
│       │                                                          │
│       ▼ (调用 create API)                                        │
│  ┌────────────────────────────────────────────────────────────┐ │
│  │ Step 3: Result Modal                                       │ │
│  │                                                             │ │
│  │ ✅ 创建成功                                                 │ │
│  │                                                             │ │
│  │ ┌─ 已创建的 WorkOrder ───────────────────────────────────┐ │ │
│  │ │ WO-001  用户登录                           [查看]       │ │ │
│  │ │          Story 快照: #1 v3                  [查看快照]  │ │ │
│  │ │                                                        │ │ │
│  │ │ WO-002  数据导出                           [查看]       │ │ │
│  │ │          Story 快照: #3 v1                  [查看快照]  │ │ │
│  │ └────────────────────────────────────────────────────────┘ │ │
│  │                                                             │ │
│  │                              [关闭]                          │ │
│  └────────────────────────────────────────────────────────────┘ │
│                                                                  │
│  注意：不自动跳转到 WorkOrder 页面。                              │
└──────────────────────────────────────────────────────────────────┘
```

---

## 4. 页面与组件结构

### 4.1 新增文件

```
apps/web-react/src/features/work-orders/
├── api.ts                          # 已有，新增 3 个函数
├── schemas.ts                      # 已有，新增 grouping Zod schemas
├── hooks.ts                        # 已有，新增 useWorkOrderGrouping 等 hooks
├── components/
│   ├── CreateWorkOrderDialog.tsx    # 已有，不做修改
│   └── CreateFromStoriesModal.tsx   # ★ 新增：三步骤 Modal 主容器
│   └── StorySelectionStep.tsx       # ★ 新增：Step 1 选择 Story
│   └── GroupingPreviewStep.tsx      # ★ 新增：Step 2 预览分组
│   └── CreationResultStep.tsx       # ★ 新增：Step 3 创建结果
```

### 4.2 修改文件

| 文件 | 改动 |
|------|------|
| `features/work-orders/schemas.ts` | 新增 grouping 相关 Zod schema 和类型导出 |
| `features/work-orders/api.ts` | 新增 `previewGrouping`、`confirmGrouping`、`fetchStorySnapshots` |
| `features/work-orders/hooks.ts` | 新增 TanStack Query mutation hooks |
| `features/ai-assistant/components/StoryListPanel.tsx` | 头部新增「生成 WorkOrder」按钮，接收 `session: AssistantSessionView` 用于判断临时 Session |

### 4.3 组件树

```
StoryWorkspace
└── StoryListPanel                          # 已有，新增按钮
    └── [生成 WorkOrder] Button             # ★ 新增
        └── CreateFromStoriesModal          # ★ 新增，三步骤
            ├── StorySelectionStep          # Step 1
            ├── GroupingPreviewStep         # Step 2
            └── CreationResultStep          # Step 3
```

### 4.4 CreateFromStoriesModal

**职责：**
- 管理三步骤状态机（`selection` → `preview` → `result`）。
- 持有 `selectedStoryIds`、`previewData`、`requestId`、`fingerprint`。
- 协调 API 调用顺序（preview → confirm）。
- 管理 loading、error、重复点击阻止。

**Props：**

```typescript
interface CreateFromStoriesModalProps {
  open: boolean;
  onClose: () => void;
  session: AssistantSessionView;
  projectId: string;
}
```

**内部状态：**

```typescript
type Step = 'selection' | 'preview' | 'result';

interface ModalState {
  step: Step;
  selectedStoryIds: string[];
  previewData: WorkOrderGroupingPreview | null;
  fingerprint: string;
  requestId: string;
  isCreating: boolean;          // 重复点击阻止
  createResult: WorkOrderGroupingConfirm | null;
  error: { code: string; message: string } | null;
}
```

### 4.5 StorySelectionStep

**职责：**
- 展示当前 Session 下所有 Story（通过已有的 `useStories(sessionId)` 获取）。
- 每条 Story 显示：`#storyNumber`、标题、状态 Tag、adopted version 号。
- 仅 `confirmed` + 有 `adoptedVersionId` + 非 `discarded` 的 Story 可勾选。
- 不合格 Story 灰显 + 禁用 checkbox + Tooltip 说明原因。

**不合格判定规则：**

| Story 状态 | 禁用原因 |
|-----------|---------|
| `draft` | 「Story 尚未确认」 |
| `discarded` | 「Story 已废弃」 |
| `confirmed` 但 `adoptedVersionId === null` | 「Story 尚未采用版本」 |

**Props：**

```typescript
interface StorySelectionStepProps {
  stories: UserStorySummaryView[];
  selectedIds: string[];
  onSelectionChange: (ids: string[]) => void;
  isTemporarySession: boolean;
  onPreview: () => void;
  onCancel: () => void;
  isLoading: boolean;
}
```

**临时 Session 处理：**
- 当 `session.mode === 'temporary'` 时：列表上方展示 inline error「当前为临时会话，需先转为项目会话才能创建 WorkOrder」。
- 所有 checkbox 禁用（`disabled={true}`）。
- 「预览分组」按钮禁用。

### 4.6 GroupingPreviewStep

**职责：**
- 展示 preview API 返回的分组结果。
- 每个 group 显示：WorkOrder 建议名称、来源 Story 摘要、验收标准预览、假设警告。
- 展示不可变 Snapshot 提示。
- 提供「确认创建」按钮（带 count）。
- 提供「返回选择」按钮。

**Props：**

```typescript
interface GroupingPreviewStepProps {
  previewData: WorkOrderGroupingPreview;
  isCreating: boolean;
  onConfirm: () => void;
  onBack: () => void;
}
```

**Snapshot 提示：** Modal 顶部或底部展示信息条：「创建 WorkOrder 时将记录当前 Story 版本的不可变快照，后续 Story 修改不影响已创建的 WorkOrder。」

### 4.7 CreationResultStep

**职责：**
- 展示创建结果：成功 / 失败。
- 成功时：列出每个 WorkOrder，提供「查看 WorkOrder」和「查看 Story 快照」链接。
- 失败时：展示错误信息 + 重试按钮（使用相同 `request_id`）。
- 不自动跳转。

**Props：**

```typescript
interface CreationResultStepProps {
  result: WorkOrderGroupingConfirm;
  onViewWorkOrder: (workOrderId: string) => void;
  onViewSnapshot: (workOrderId: string) => void;
  onClose: () => void;
  error: { code: string; message: string } | null;
  onRetry: () => void;
}
```

**「查看 WorkOrder」行为：** 通过 `react-router-dom` 的 `useNavigate` 跳转到 `/projects/{projectId}/work-orders/{workOrderId}`。用户需手动返回。

**「查看 Story 快照」行为：** 调用 `fetchStorySnapshots(workOrderId)`，在 Modal 内嵌展示或在 Drawer 中展示快照列表。

---

## 5. API Adapter 边界

### 5.1 新增 API 接口定义

在 `features/work-orders/api.ts` 中新增三个函数：

```typescript
// Preview
async function previewWorkOrderGrouping(
  sessionId: string,
  storyIds: string[],
): Promise<WorkOrderGroupingPreview>

// Confirm
async function confirmWorkOrderGrouping(
  sessionId: string,
  request: WorkOrderGroupingConfirmRequest,
): Promise<WorkOrderGroupingConfirm>

// Snapshots
async function fetchWorkOrderStorySnapshots(
  workOrderId: string,
): Promise<WorkOrderStorySnapshot[]>
```

### 5.2 API 调用位置

| 调用 | 组件 | 触发时机 |
|------|------|---------|
| `previewWorkOrderGrouping` | `CreateFromStoriesModal` | 用户在 `StorySelectionStep` 点击「预览分组」 |
| `confirmWorkOrderGrouping` | `CreateFromStoriesModal` | 用户在 `GroupingPreviewStep` 点击「确认创建」 |
| `fetchWorkOrderStorySnapshots` | `CreationResultStep` | 用户点击「查看 Story 快照」 |

### 5.3 API 模式适配

遵循项目已有的 `mock` / `http` 双模式：

- `VITE_API_MODE = 'http'`：调用 `/brainstorm/sessions/{session_id}/work-order-grouping/preview` 等真实端点。
- `VITE_API_MODE = 'mock'`（默认）：返回确定性 mock 数据，覆盖正常流程和异常场景。

### 5.4 新增 Zod Schema（在 `schemas.ts` 中）

```typescript
// ── Phase 10B1-F3: Work Order Grouping ──

export const storyGroupingSummarySchema = z.object({
  storyId: z.string().uuid(),
  storyNumber: z.number().int(),
  title: z.string(),
  status: z.string(),
  adoptedVersionId: z.string().uuid(),
  versionNumber: z.number().int(),
  containsAssumptions: z.boolean(),
});

export const workOrderGroupPreviewSchema = z.object({
  groupKey: z.string(),
  suggestedTitle: z.string(),
  suggestedDescription: z.string(),
  storyIds: z.array(z.string().uuid()),
  storySummaries: z.array(storyGroupingSummarySchema),
  acceptanceCriteriaPreview: z.array(z.string()),
  assumptionsWarning: z.boolean(),
  sourceVersionIds: z.array(z.string().uuid()),
});

export const workOrderGroupingPreviewSchema = z.object({
  sessionId: z.string().uuid(),
  projectId: z.string().uuid(),
  selectedStoryIds: z.array(z.string().uuid()),
  strategy: z.string(),
  groups: z.array(workOrderGroupPreviewSchema),
  warnings: z.array(z.string()),
  sourceFingerprint: z.string(),
  generatedAt: z.string(),
});

export const workOrderGroupingConfirmRequestSchema = z.object({
  requestId: z.string().uuid(),
  expectedSourceFingerprint: z.string(),
  groups: z.array(z.object({
    groupKey: z.string(),
    name: z.string().min(1).max(200),
    originalRequirement: z.string().min(1),
    background: z.string().nullable().optional(),
    aiReviewGoal: z.string().nullable().optional(),
    userBusinessVersion: z.string().nullable().optional(),
    storyIds: z.array(z.string().uuid()).min(1),
  })).min(1),
});

export const workOrderGroupMappingSchema = z.object({
  groupKey: z.string(),
  workOrderId: z.string().uuid(),
  storyIds: z.array(z.string().uuid()),
});

export const workOrderGroupingConfirmSchema = z.object({
  requestId: z.string().uuid(),
  createdWorkOrders: z.array(workOrderGroupMappingSchema),
  snapshotCount: z.number().int(),
  isReplay: z.boolean(),
});

export const workOrderStorySnapshotSchema = z.object({
  id: z.string().uuid(),
  workOrderId: z.string().uuid(),
  storyId: z.string().uuid(),
  storyVersionId: z.string().uuid(),
  storyNumber: z.number().int(),
  snapshotSchemaVersion: z.number().int(),
  title: z.string(),
  versionNumber: z.number().int(),
  snapshotChecksum: z.string(),
  containsAssumptions: z.boolean(),
  sourceRefCount: z.number().int(),
  createdAt: z.string().nullable(),
});
```

### 5.5 Error 映射

在前端新增 grouping 专用错误码，映射后端 HTTP 状态码 + detail：

```typescript
type GroupingErrorCode =
  | 'TEMPORARY_SESSION'        // 403
  | 'SESSION_NOT_FOUND'        // 404
  | 'INELIGIBLE_STORIES'       // 422 (未确认/无adopted/discarded 等)
  | 'STALE_PREVIEW'            // 409 fingerprint 不匹配
  | 'REQUEST_CONFLICT'         // 409 request_id/payload 冲突
  | 'STORY_ALREADY_USED'       // 409 Story 已被其他 WorkOrder 使用
  | 'NETWORK_ERROR'            // 网络连接失败
  | 'UNEXPECTED_ERROR';        // 500 / 未知
```

---

## 6. 状态与数据流

### 6.1 状态图

```
                    ┌──────────┐
                    │  CLOSED  │
                    └────┬─────┘
                         │ open modal
                         ▼
                 ┌───────────────┐
                 │  SELECTION    │
                 │  (选择 Story)  │
                 └───┬───────┬───┘
                     │       │ cancel
           preview   │       ▼
                     │   ┌──────────┐
                     │   │  CLOSED  │
                     ▼   └──────────┘
              ┌──────────────┐
              │   PREVIEW    │
              │  (预览分组)   │
              └──┬───────┬───┘
                 │       │ back
    confirm      │       ▼
                 │   ┌───────────────┐
                 │   │  SELECTION    │
                 ▼   │ (保留之前选择) │
          ┌──────────┐ └───────────────┘
          │  RESULT  │
          │ (创建结果) │
          └────┬─────┘
               │ close / view work order
               ▼
          ┌──────────┐
          │  CLOSED  │
          └──────────┘
```

### 6.2 数据流

```
StoryListPanel
  │
  │ 点击 [生成 WorkOrder]
  ▼
CreateFromStoriesModal
  │
  │ useStories(sessionId) → stories[]
  │ 渲染 StorySelectionStep
  │
  │ 用户选择 Story → selectedStoryIds 更新
  │ 点击「预览分组」
  │
  ├─ previewWorkOrderGrouping(sessionId, selectedStoryIds)
  │    → 返回 { groups, sourceFingerprint, ... }
  │    → 存储 fingerprint
  │    → 切换到 PREVIEW step
  │
  │ 用户点击「确认创建」
  │
  ├─ 生成 requestId = uuidv4()
  ├─ 设置 isCreating = true（阻止重复点击）
  ├─ confirmWorkOrderGrouping(sessionId, {
  │      requestId,
  │      expectedSourceFingerprint: fingerprint,
  │      groups: previewData.groups.map(g => ({
  │        groupKey: g.groupKey,
  │        name: g.suggestedTitle,
  │        originalRequirement: g.suggestedDescription,
  │        storyIds: g.storyIds,
  │      }))
  │    })
  │    → 成功: 存储 result，切换到 RESULT step
  │    → 失败: 解析 error code，展示对应 inline error
  │    → 设置 isCreating = false
  │
  │ 用户关闭 Modal 或查看 WorkOrder
  ▼
  关闭（不自动跳转）
```

### 6.3 重复点击阻止

```
isCreating = false (初始)
  │
  │ 用户点击「确认创建」
  ├─ if isCreating → return (忽略)
  ├─ set isCreating = true
  ├─ 调用 confirm API
  ├─ finally: set isCreating = false
```

### 6.4 Story 选择变化 → 新 request_id

```
selectedStoryIds 变化时:
  - 触发新的 preview 调用
  - 如果已有 requestId，则废弃旧值
  - preview 成功后清除旧 requestId（等待用户 confirm 时重新生成）
```

---

## 7. 幂等与并发规则

### 7.1 Preview 幂等

- Preview 是只读操作，天然幂等。
- 同一组 story_ids + 同一 strategy 反复调用返回一致结果。
- 但如果 Story 的 adopted version 在此期间被修改（其他用户操作），fingerprint 会变化。前端不处理此场景——用户在 confirm 时会收到 409 StaleError，届时重新 preview 即可。

### 7.2 Confirm 幂等

- 使用 `request_id`（UUID v4，前端生成）作为幂等键。
- 第一次调用 → 后端创建 WorkOrder + Snapshot → 返回 `is_replay: false`。
- 相同 `request_id` + 相同 groups → 返回已创建结果 + `is_replay: true`（重放）。
- 相同 `request_id` + 不同 groups → 409 `WorkOrderGroupingRequestConflictError`。

**前端行为：**
- 网络超时/失败后，用户点击「重试」→ 使用相同的 `request_id` → 后端返回 `is_replay: true` → 前端展示结果，不创建重复 WorkOrder。
- 用户修改 Story 选择后「重新预览」→ 旧的 `request_id` 被丢弃 → confirm 时生成新的 `request_id`。

### 7.3 并发场景

| 场景 | 处理 |
|------|------|
| 用户在 Step 1 快速切换选择后连续点击「预览」 | 忽略非最新 preview 响应（通过递增的 `previewSeq` 标记） |
| 用户多次点击「确认创建」 | `isCreating` flag 阻止 |
| 两个用户同时用同一 Story 创建 WorkOrder | 先到达的请求成功，后到达的收到 409 `StoryAlreadyUsed` |

---

## 8. 错误处理

### 8.1 Inline Error 展示位置

所有错误在 Modal 内以 inline error 形式展示，不弹出独立 toast/notification：

| Step | 错误展示位置 |
|------|-------------|
| Selection | 列表上方 banner（临时 Session）或每个禁用行 Tooltip |
| Preview | 内容区上方或替换分组内容 |
| Result | 内容区展示错误信息 + 操作按钮 |

### 8.2 错误场景覆盖

| 场景 | 错误码 | 展示文案 | 用户操作 |
|------|--------|---------|---------|
| 临时 Session | `TEMPORARY_SESSION` | 「当前为临时会话，需先转为项目会话才能创建 WorkOrder」 | 提示用户先创建项目会话 |
| Story 不合格（未确认） | —（前端判定） | 「Story 尚未确认」Tooltip | 提示用户先确认 Story |
| Story 不合格（无 adopted） | —（前端判定） | 「Story 尚未采用版本」Tooltip | 提示用户先 adopt 版本 |
| Story 不合格（已废弃） | —（前端判定） | 「Story 已废弃」Tooltip | 无操作 |
| Preview 网络错误 | `NETWORK_ERROR` | 「网络异常，无法加载预览，请检查连接后重试」 | 重试 |
| Preview 返回 404 | `SESSION_NOT_FOUND` | 「会话不存在或已被删除」 | 关闭 Modal |
| Preview 返回 403 | `TEMPORARY_SESSION` | 同上临时 Session | 同上 |
| Preview 返回 422 | `INELIGIBLE_STORIES` | 后端 detail 原文（如「Story xxx 未确认」） | 返回 Step 1，自动取消不合格 Story 勾选 |
| Confirm 网络超时 | `NETWORK_ERROR` | 「网络超时，请点击重试（不会重复创建）」 | 重试（相同 request_id） |
| Preview 过期 | `STALE_PREVIEW` | 「Story 版本已变化，请重新预览」 | 自动回到 Step 1，重新 preview |
| Request payload 冲突 | `REQUEST_CONFLICT` | 「请求异常，请关闭后重试」 | 关闭 Modal 重新开始 |
| Story 已被使用 | `STORY_ALREADY_USED` | 「所选 Story 已被用于其他 WorkOrder」 | 返回 Step 1，取消已用 Story 勾选 |
| 500 | `UNEXPECTED_ERROR` | 「服务器异常，请稍后重试」 | 关闭或重试 |

### 8.3 Preview 竞态处理

```typescript
// 在 CreateFromStoriesModal 中
const previewSeqRef = useRef(0);

async function handlePreview() {
  const seq = ++previewSeqRef.current;
  setLoading(true);
  try {
    const result = await previewWorkOrderGrouping(sessionId, selectedStoryIds);
    if (seq !== previewSeqRef.current) return; // 忽略过期响应
    setPreviewData(result);
    setFingerprint(result.sourceFingerprint);
    setRequestId(null); // 清除旧 request_id
    setStep('preview');
  } catch (e) {
    if (seq !== previewSeqRef.current) return;
    // 处理错误
  } finally {
    if (seq === previewSeqRef.current) setLoading(false);
  }
}
```

---

## 9. Mock / HTTP 模式

### 9.1 Mock 数据

遵循项目已有 Mock 模式，新增 mock fixture：

```typescript
// mock-grouping-fixtures.ts

export interface GroupingMockScenario =
  | 'normal-2-stories'
  | 'single-story'
  | 'temporary-session'
  | 'stale-preview'
  | 'story-already-used'
  | 'network-error';

export function loadGroupingMockFixture(
  scenario: GroupingMockScenario,
): { preview: WorkOrderGroupingPreview; confirm: WorkOrderGroupingConfirm } | { error: { status: number; detail: string } }
```

Mock 场景覆盖：
- `normal-2-stories`：2 个 confirmed Story → 2 个 group → 成功创建。
- `single-story`：1 个 Story → 1 个 group。
- `temporary-session`：返回 403。
- `stale-preview`：preview 成功但 confirm 返回 409 `StaleError`。
- `story-already-used`：confirm 返回 409 `AlreadyCreatedError`。
- `network-error`：模拟网络超时。

### 9.2 Mock 注入

在 `CreateFromStoriesModal` 中通过现有 `getApiMode()` 判断：

```typescript
const isMock = getApiMode() === 'mock';

// Mock 模式下的 preview/confirm 通过 mock helper 模拟延迟后返回确定性数据
```

Mock 模式允许开发者在没有后端的情况下完整验证三步骤流程。

---

## 10. 最小测试范围

### 10.1 单元测试

| 测试文件 | 测试内容 |
|---------|---------|
| `test/groupingApi.test.tsx` | `previewWorkOrderGrouping` / `confirmWorkOrderGrouping` HTTP 调用 + Zod 校验 + 错误映射 |
| `test/groupingSchemas.test.ts` | Zod schema 正常/异常数据校验 |
| `test/storySelection.test.tsx` | Story 合格判定逻辑（confirmed + adopted + 非 discarded） |

### 10.2 组件测试

| 测试文件 | 测试内容 |
|---------|---------|
| `test/createFromStories.test.tsx` | Modal 三步骤完整流程 |
| `test/groupingPreview.test.tsx` | Preview 展示 + fingerprint 存储 |
| `test/groupingResult.test.tsx` | Result 展示 + 重试 + 查看跳转 |

### 10.3 集成测试

| 场景 | 验证内容 |
|------|---------|
| 正常流程 | 选择 Story → preview → confirm → 查看结果 |
| 临时 Session | 禁用按钮 + inline error |
| Story 不合格 | checkbox 禁用 + Tooltip |
| Preview 过期 | confirm 409 → 回到 Step 1 |
| 网络重试 | 超时 → 相同 request_id 重试 → is_replay: true |
| 重复点击 | isCreating flag 阻止二次调用 |

---

## 11. 验收标准

1. **入口可见性**：StoryListPanel 头部显示「生成 WorkOrder」按钮，仅在 `hasSession && hasStories` 时可见。
2. **Story 过滤**：仅 `confirmed` + 有 `adopted_version_id` + 非 `discarded` 的 Story 可被勾选；不合格 Story 灰显禁用并附带 Tooltip 原因。
3. **临时 Session 阻止**：`session.mode === 'temporary'` 时禁用所有勾选 + inline error + 禁用预览按钮。
4. **Preview Modal**：展示分组信息（Story 标题、adopted version、WorkOrder 数量、验收标准预览、假设警告、不可变快照提示）。
5. **Fingerprint 保护**：Preview 时存储 `source_fingerprint`，Confirm 时回传 `expected_source_fingerprint`。
6. **幂等创建**：网络重试使用相同 `request_id`；Story 选择变更后生成新 `request_id`。
7. **重复点击阻止**：Confirm 按钮在 `isCreating` 期间 disabled。
8. **Result Modal**：成功时展示 WorkOrder 列表 + 查看/查看快照链接，不自动跳转。
9. **错误覆盖**：所有错误以 inline error 展示，覆盖临时 Session、Story 不合格、preview 过期、request 冲突、Story 已用、404/409/422/500。
10. **Mock 可用**：`VITE_API_MODE=mock` 时不依赖后端即可走通全部流程。
11. **无新依赖**：不引入新的 npm 包。
12. **不修改后端代码**：F3 范围仅限于前端 `apps/web-react/`。

---

## 12. 自检清单

- [x] 无 TBD、TODO 或含糊占位。
- [x] 所有端点和方法从后端实际代码确认（`work_order_grouping.py`、`brainstorm.py:985-1154`、`work_orders.py:1007-1041`）。
- [x] 所有 DTO 字段从 Pydantic schema 确认（`WorkOrderGroupingPreviewRequest`、`WorkOrderGroupingPreviewResponse`、`WorkOrderGroupingConfirmRequest`、`WorkOrderGroupingConfirmResponse`）。
- [x] Fingerprint 规则从 `WorkOrderGroupingService.build_preview()` 确认。
- [x] Request ID 规则从 `confirm_and_create()` 确认。
- [x] 错误状态码从 router 异常处理确认（403/404/409/422）。
- [x] 不扩大 F3 范围（不涉及手动调整分组、AI 分组、WorkOrder 编辑）。
- [x] 不修改任何生产代码、测试或 lockfile。
- [x] 设计文档与现有后端能力无冲突。
