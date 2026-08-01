# Phase 10B1-F3 Work Order Creation UI 实施计划

## 设计依据

[2026-08-01-phase-10b1f3-work-order-creation-ui-design.md](../specs/2026-08-01-phase-10b1f3-work-order-creation-ui-design.md)

## Task 拆分

| Task | 内容 | 新增文件 | 修改文件 | 预计 commits |
|------|------|---------|---------|-------------|
| 1 | WorkOrderGroupingApi、DTO、Mock/HTTP Adapter | 2 | 1 | 1 |
| 2 | Story 选择与 Preview Modal | 3 | 1 | 1 |
| 3 | Confirm、幂等、创建结果与 Snapshot 查看 | 1 | 1 | 1 |
| 4 | 真实 HTTP smoke、测试和质量门 | 1 | 0 | 1 |

---

## Task 1: WorkOrderGroupingApi、DTO、Mock/HTTP Adapter

### 新增文件

1. **`features/work-orders/grouping-schemas.ts`**
   - Zod schemas: `storyGroupingSummarySchema`、`workOrderGroupPreviewSchema`、`workOrderGroupingPreviewSchema`、`workOrderGroupingConfirmRequestSchema`、`workOrderGroupingConfirmSchema`、`workOrderStorySnapshotSchema`
   - 导出所有 inferred types

2. **`features/work-orders/grouping-api.ts`**
   - 独立 `WorkOrderGroupingApi` 接口（不扩展已有接口）
   - `previewWorkOrderGrouping(sessionId, storyIds): Promise<WorkOrderGroupingPreview>`
   - `confirmWorkOrderGrouping(sessionId, request): Promise<WorkOrderGroupingConfirm>`
   - `fetchWorkOrderStorySnapshots(workOrderId): Promise<WorkOrderStorySnapshot[]>`
   - HTTP 实现：调用 `/brainstorm/sessions/{session_id}/work-order-grouping/preview`、`/brainstorm/sessions/{session_id}/work-orders/from-stories`、`/work-orders/{work_order_id}/story-snapshots`
   - Mock 实现：6 场景（normal-2-stories、single-story、temporary-session、stale-preview、story-already-used、network-error）
   - Error 映射：`GroupingApiError` 类 + `GroupingErrorCode` 类型
   - DTO mapper：snake_case → camelCase

### 修改文件

3. **`features/work-orders/schemas.ts`**
   - 仅如果 grouping schemas 不独立存放时做最小追加

### 验证

- `grouping-schemas.ts` 中的 Zod schema 对合法 JSON 正确解析
- Mock 各场景返回预期数据或抛出预期错误

---

## Task 2: Story 选择与 Preview Modal

### 新增文件

1. **`features/work-orders/components/CreateFromStoriesModal.tsx`**
   - 三步骤状态机容器（`selection` → `preview` → `result`）
   - 持有：`selectedStoryIds`、`previewData`、`fingerprint`、`requestId`、`isCreating`
   - `previewSeqRef` 竞态保护
   - Props: `{ open, onClose, session, projectId }`

2. **`features/work-orders/components/StorySelectionStep.tsx`**
   - 展示 Story 列表（从 `useStories` 获取）
   - 合格判定：`confirmed && adoptedVersionId && !discarded`
   - 不合格 Story：灰显 + 禁用 checkbox + Tooltip
   - 临时 Session：inline error + 全禁用 + 预览按钮禁用
   - Props 按设计文档定义

3. **`features/work-orders/components/GroupingPreviewStep.tsx`**
   - 展示分组卡片（group_key → suggested_title + story_summaries + acceptance_criteria + assumptions_warning）
   - 不可变 Snapshot 提示条
   - 返回选择 / 确认创建按钮

### 修改文件

4. **`features/ai-assistant/components/StoryListPanel.tsx`**
   - 头部新增「生成 WorkOrder」按钮
   - 接收 `session` prop 用于判断临时 Session
   - 按钮仅在 `hasSession && hasStories` 时可见

### 验证

- Story 合格判定逻辑正确
- 临时 Session 完全阻断
- Preview 竞态保护生效

---

## Task 3: Confirm、幂等、创建结果与 Snapshot 查看

### 新增文件

1. **`features/work-orders/components/CreationResultStep.tsx`**
   - 成功态：WorkOrder 列表 + 「查看 WorkOrder」+ 「查看 Story 快照」
   - `is_replay` 标记展示
   - 失败态：错误信息 + 重试按钮（复用相同 `request_id`）
   - 不自动跳转
   - 「查看 WorkOrder」→ `navigate(/projects/{projectId}/work-orders/{workOrderId})`
   - 「查看 Story 快照」→ 内联 Drawer 调用 `fetchWorkOrderStorySnapshots`

### 修改文件

2. **`CreateFromStoriesModal.tsx`**（Task 2 已创建，Task 3 补充）
   - `handleConfirm`：生成 `request_id`，设置 `isCreating`，调用 confirm API
   - 网络错误重试：复用相同 `request_id`
   - 409 stale → Step 1，清空旧 fingerprint 和 requestId
   - 409 already_created → 展示错误，返回 Step 1
   - 409 request_conflict → 展示错误，建议关闭重来
   - `is_replay: true` → 作为成功处理

### 验证

- `request_id` 首次生成、重试复用、选择变化后更新
- `isCreating` + ref 双重阻止重复提交
- 409 stale 回到 Step 1
- `is_replay` 正确展示

---

## Task 4: 真实 HTTP smoke、测试和质量门

### 新增文件

1. **`test/groupingSchemas.test.ts`** — Zod schema 正常/异常校验
2. **`test/groupingApi.test.tsx`** — API 函数 + 错误映射
3. **`test/createFromStories.test.tsx`** — 组件集成（Mock 模式）

### 测试覆盖

| 测试 | 覆盖点 |
|------|-------|
| Schema 校验 | 合法 preview/confirm/snapshot JSON 通过；非法 JSON 失败 |
| Story 资格判断 | confirmed+adopted → eligible；draft/discarded/no-adopted → ineligible |
| 临时 Session | 按钮禁用、checkbox 全禁用 |
| Preview 请求 | 正确 payload、返回分组 |
| Preview 竞态 | 过期响应被忽略 |
| Fingerprint | 原样存储和传递 |
| request_id | 首次生成、重试复用、选择变化后更新 |
| 重复提交 | isCreating 阻止二次调用 |
| 409 stale | 回到 Step 1 |
| 409 conflict / already-created | 错误信息展示 |
| is_replay | 成功展示 + 标记 |
| Snapshot | 获取和展示 |
| Mock/HTTP | 模式切换 |

### 质量门

```bash
uv run --locked --default-index https://pypi.org/simple python -m pytest    # 后端不受影响
cd apps/web-react && npx vitest run                                       # React 全量 Vitest
cd apps/web-react && npx tsc --noEmit                                     # typecheck
cd apps/web-react && npx eslint .                                         # lint
cd apps/web-react && npx vite build                                       # build
cd D:/开发/reqpilot-phase10b1-frontend && git diff --check                # 无空白错误
```

### HTTP Smoke（真实后端 8002 + 前端 5180）

前提：项目绑定 Session，至少 2 条 confirmed + adopted Stories。

1. Preview 返回真实 fingerprint + groups
2. Confirm 创建 2 个 WorkOrders
3. 相同 request_id 重放 → `is_replay: true`
4. stale fingerprint → 409
5. temporary session → 403
6. Story 已用 → 409 整体阻断

---

## 禁止事项

- 不修改后端代码
- 不新增依赖或修改 lockfile
- 不修改 Chat 页面布局
- 不修改 F2 导出
- 不修改已封板视觉
- 不 merge、push、reset、rebase、amend
- 不 `git add .`

## 提交计划

1. `feat: add work order grouping frontend adapter`
2. `feat: add story grouping preview workflow`
3. `feat: add work order confirmation and snapshots`
4. `test: verify work order creation integration`
