# Phase 10B1-F1 HTTP Adapter 与核心流程联调实施计划

**日期**：2026-08-01
**目标**：在保留 Mock 模式的前提下，新增 HTTP 模式，接通真实后端 brainstorm 和 user story 全量 API。

---

## 架构决策

- **保留 Mock**：`VITE_API_MODE=mock`（默认）继续使用 mock adapter，HTTP 演示不受影响
- **新增 HTTP**：`VITE_API_MODE=http` 切换到真实后端
- **API base URL**：沿用现有 `VITE_API_BASE_URL`（默认 `/api`），Vite proxy 转发到 `http://localhost:8002`
- **不修改 API 接口**：`BrainstormAssistantApi`（22 方法）和 `UserStoryAssistantApi`（12 方法）保持不动
- **不修改后端**：仅前端新增 HTTP adapter
- **不新增依赖**：使用原生 `fetch`（即现有 `apiClient`），Zod 校验

---

## Task 1：HTTP client 增强、环境切换基础设施、DTO 映射工具

### 改动文件

| 文件 | 操作 |
|------|------|
| `src/api/client.ts` | 修改：新增 `del` 方法、`request_id` header 读取、错误 body 解析 |
| `src/features/ai-assistant/api/http-client.ts` | 新建：HTTP 模式配置读取、API 模式判断 |
| `src/features/ai-assistant/api/dto-mapper.ts` | 新建：snake_case → camelCase、日期规范化、UUID 字符串化 |

### 关键实现

**`src/api/client.ts` 增强**：
- 新增 `del<T>(path, body?, signal?)` 方法（后端 discard 使用 DELETE + body）
- 错误响应解析 `detail` 字段，区分 semantic error code
- 保留现有 `ConnectionError`、`UnexpectedResponse`、`ApiError`

**`src/features/ai-assistant/api/http-client.ts`**：
```typescript
export type ApiMode = 'mock' | 'http';
export function getApiMode(): ApiMode {
  return (import.meta.env.VITE_API_MODE as ApiMode) ?? 'mock';
}
export function getApiBaseUrl(): string {
  return import.meta.env.VITE_API_BASE_URL ?? '/api';
}
```

**`src/features/ai-assistant/api/dto-mapper.ts`**：
- `snakeToCamel(str: string): string` — `user_role` → `userRole`
- `mapKeysToCamel<T>(obj: Record<string, unknown>): T` — 递归转换对象键名
- `normalizeDate(value: string): string` — 确保 ISO 8601 格式，null/undefined 透传
- `mapDatetimeFields<T>(obj: T, fields: string[]): T` — 指定字段日期规范化

### 测试覆盖

- `getApiMode()` 在各环境变量下的行为
- `snakeToCamel` 转换正确性
- `mapKeysToCamel` 嵌套对象递归

---

## Task 2：BrainstormAssistantApi HTTP Adapter

### 改动文件

| 文件 | 操作 |
|------|------|
| `src/features/ai-assistant/api/http.ts` | 新建：`HttpBrainstormAssistantApi` 实现 |

### 端点映射（22 方法）

| # | 接口方法 | HTTP 方法 | 路径 |
|---|---------|----------|------|
| 1 | `listSessions` | GET | `/brainstorm/sessions?project_id=` |
| 2 | `createTemporarySession` | POST | `/brainstorm/sessions` |
| 3 | `getSession` | GET | `/brainstorm/sessions/{session_id}` |
| 4 | `renameSession` | PATCH | `/brainstorm/sessions/{session_id}` |
| 5 | `archiveSession` | POST | `/brainstorm/sessions/{session_id}/archive` |
| 6 | `restoreSession` | POST | `/brainstorm/sessions/{session_id}/restore` |
| 7 | `deleteSession` | DELETE | `/brainstorm/sessions/{session_id}` |
| 8 | `listMessages` | GET | `/brainstorm/sessions/{session_id}/messages` |
| 9 | `sendTurn` | POST | `/brainstorm/sessions/{session_id}/brainstorm-turn` |
| 10 | `cancelRun` | POST | `/brainstorm/sessions/{session_id}/skill-runs/{run_id}/cancel` |
| 11 | `retryStructuredExtraction` | POST | `/brainstorm/sessions/{session_id}/skill-runs/{run_id}/retry-structured` |
| 12 | `listConclusions` | GET | `/brainstorm/sessions/{session_id}/conclusions` |
| 13 | `confirmConclusion` | POST | `/brainstorm/sessions/{session_id}/conclusions/{item_id}/confirm` |
| 14 | `editConclusion` | PATCH | `/brainstorm/sessions/{session_id}/conclusions/{item_id}` |
| 15 | `discardConclusion` | DELETE | `/brainstorm/sessions/{session_id}/conclusions/{item_id}` |
| 16 | `listRevisions` | GET | `/brainstorm/sessions/{session_id}/conclusions/{item_id}/revisions` |
| 17 | `adoptRevision` | POST | `/brainstorm/sessions/{session_id}/conclusions/{item_id}/revisions/{revision_id}/adopt` |
| 18 | `rejectRevision` | POST | `/brainstorm/sessions/{session_id}/conclusions/{item_id}/revisions/{revision_id}/reject` |
| 19 | `resolveClarification` | POST | `/brainstorm/sessions/{session_id}/conclusions/{item_id}/resolve-clarification` |
| 20 | `listContextSelections` | GET | `/brainstorm/sessions/{session_id}/context-selections` |
| 21 | `addContextSelection` | POST | `/brainstorm/sessions/{session_id}/context-selections` |
| 22 | `removeContextSelection` | DELETE | `/brainstorm/sessions/{session_id}/context-selections/{selection_id}` |

### DTO 映射

每个方法流程：
1. 构建请求 body（camelCase → snake_case）
2. 调用 `apiClient`
3. 解析响应 → `mapKeysToCamel` + Zod 校验
4. 返回 View Model

关键映射差异（后端 snake_case vs 前端 camelCase）：

| 后端字段 | 前端 View Model |
|---------|----------------|
| `project_id` | `projectId` |
| `created_at` | `createdAt` |
| `updated_at` | `updatedAt` |
| `session_id` | `sessionId` |
| `row_version` | `rowVersion` |
| `message_count` | `messageCount`（前端派生，后端无此字段） |
| `project_name` | `projectName`（前端派生，后端无此字段） |
| `resource_type` | `contextType` |
| `resource_id` | `resourceId` |
| `display_label` | `resourceLabel` |
| `content_snapshot` | `previousContent`（revision） |
| `status_snapshot` | `previousStatus`（revision） |
| `item_id` | `conclusionItemId` |
| `source_refs` | `sourceRefs` |
| `assumptions_marker` | （前端 View Model 无此字段） |
| `current_revision_number` | （前端 View Model 无此字段） |
| `sort_order` | （前端 View Model 无此字段） |
| `discarded_at` | （前端 View Model 无此字段） |
| `change_source` | `source` |
| `resolution_status` | （前端 View Model 无此字段） |
| `proposed_by` | （前端 View Model 无此字段） |
| `revision_number` | （前端 View Model 无此字段） |
| `previous_revision_id` | （前端 View Model 无此字段） |
| `turn_context_note` | `turnContextNote`（前端 View Model 有，后端 message 无此字段） |

**`messageCount`**：前端 View Model 有此字段但后端 `BrainstormSessionRead` 无。HTTP adapter 从 `listMessages` 结果计数填充，或默认 0。

**`projectName`**：前端 View Model 有此字段但后端无。HTTP adapter 返回 `project_name`（如后端有此字段）或 null。

**`turnContextNote`**：前端有此字段但后端 message 无。HTTP adapter 默认 null。

**错误映射**：
- HTTP 404 → 按路径判断：sessions → `SESSION_NOT_FOUND`，conclusions → `CONCLUSION_NOT_FOUND`，revisions → `CONCLUSION_NOT_FOUND`
- HTTP 409 → 按 `detail` 文本匹配：`archived` → `SESSION_ARCHIVED`，`row_version` → `CONCLUSION_ROW_VERSION_CONFLICT`，`already` → `REVISION_ALREADY_RESOLVED`
- HTTP 422 → 按 `detail` 匹配：`structured` → `STRUCTURED_OUTPUT_INVALID`
- HTTP 403 → `TEMPORARY_SESSION_CONTEXT_FORBIDDEN`
- 网络错误 → `ConnectionError`（不转为语义错误，直接抛出）

### 测试覆盖

- Mock 模式下不调用 HTTP
- 创建 session 并验证 DTO 映射
- `listSessions` 带 `project_id` filter
- 404 → `AssistantApiError('SESSION_NOT_FOUND')`
- 409 row_version → `AssistantApiError('CONCLUSION_ROW_VERSION_CONFLICT')`
- 422 → `AssistantApiError('STRUCTURED_OUTPUT_INVALID')`
- 非 JSON 响应 → `UnexpectedResponse`
- Schema 非法响应 → Zod 校验失败

---

## Task 3：UserStoryAssistantApi HTTP Adapter

### 改动文件

| 文件 | 操作 |
|------|------|
| `src/features/ai-assistant/api/story-http.ts` | 新建：`HttpUserStoryAssistantApi` 实现 |

### 端点映射（12 方法）

| # | 接口方法 | HTTP 方法 | 路径 |
|---|---------|----------|------|
| 1 | `getGenerationReadiness` | GET | `/brainstorm/sessions/{session_id}/story-generation-readiness` |
| 2 | `generateStories` | POST | `/brainstorm/sessions/{session_id}/stories/generate` |
| 3 | `listGenerationBatches` | GET | `/brainstorm/sessions/{session_id}/batches` |
| 4 | `listStories` | GET | `/brainstorm/sessions/{session_id}/stories` |
| 5 | `getStory` | GET | `/brainstorm/sessions/{session_id}/stories/{story_id}` |
| 6 | `confirmStory` | POST | `/brainstorm/sessions/{session_id}/stories/{story_id}/confirm` |
| 7 | `discardStory` | DELETE | `/brainstorm/sessions/{session_id}/stories/{story_id}` |
| 8 | `listStoryVersions` | GET | `/brainstorm/sessions/{session_id}/stories/{story_id}/versions` |
| 9 | `getStoryVersion` | GET | `/brainstorm/sessions/{session_id}/stories/{story_id}/versions/{version_id}` |
| 10 | `compareStoryVersions` | GET | `/brainstorm/sessions/{session_id}/stories/{story_id}/versions/compare?version_a=&version_b=` |
| 11 | `adoptStoryVersion` | POST | `/brainstorm/sessions/{session_id}/stories/{story_id}/versions/{version_id}/adopt` |
| 12 | `editStory` | PATCH | `/brainstorm/sessions/{session_id}/stories/{story_id}` |

### DTO 映射

关键映射差异（后端 vs 前端 View Model）：

| 后端字段 | 前端 View Model |
|---------|----------------|
| `story_number` | `storyNumber` |
| `adopted_version_id` | `adoptedVersionId` |
| `row_version` | `rowVersion` |
| `contains_assumptions` | `containsAssumptions` |
| `created_at` | `createdAt` |
| `updated_at` | `updatedAt` |
| `discarded_at` | （前端 summary 无此字段） |
| `origin_batch_id` | （前端 summary 无此字段） |
| `project_id` | （前端 summary 无此字段） |
| `session_id` | `sessionId` |
| `version_number` | `versionNumber` |
| `user_role` | `userRole` |
| `business_value` | `businessValue` |
| `acceptance_criteria` | `acceptanceCriteria` |
| `business_rules` | `businessRules` |
| `change_source` | `changeSource` |
| `change_reason` | `changeReason` |
| `source_batch_id` | `sourceBatchId` |
| `source_skill_run_id` | （前端无此字段） |
| `source_story_ids` | （前端无此字段） |
| `is_adopted` | `isAdopted` |
| `confirmed_count` | `confirmedCount` |
| `ai_suggested_count` | `aiSuggestedCount` |
| `needs_clarification_count` | `clarificationCount` |
| `blocking_reasons` | `blockingReasons` |
| `requires_acknowledgement` | （前端 readiness 无此字段） |
| `unresolved_items` | （前端 readiness 无此字段） |
| `can_generate` | （前端 readiness 无此字段，用 status 替代） |
| `generation_kind` | （前端 batch 无此字段） |
| `story_count` | `storyCount` |
| `batch_number` | （前端 batch 无此字段） |
| `assumptions_acknowledged` | （前端 batch 无此字段） |
| `field_name` | `fieldName` |
| `old_value` | `leftValue` |
| `new_value` | `rightValue` |
| `change_type` | `changeType` |
| `left_is_adopted` | `leftIsAdopted` |
| `right_is_adopted` | `rightIsAdopted` |
| `skill_run_id` | （前端 batch 无此字段） |

**Readiness 映射**：
- 后端 `readiness` 字符串 + `can_generate` boolean → 前端 `status: 'ready' | 'partial' | 'insufficient'`
- `readiness === 'ready'` 且 `can_generate === true` → `status: 'ready'`
- `readiness === 'partial'` → `status: 'partial'`
- `can_generate === false` 且 `readiness !== 'partial'` → `status: 'insufficient'`

**注意**：`getStory` 返回 `UserStoryRead`（后端 summary 级别），前端 View Model `UserStoryDetailView` 需要更多字段。HTTP adapter 需要额外请求 versions 来获取 `title`（从最新 version 的 `title` 字段）和 `adoptedVersionNumber`。

**`editStory`**：返回 `StoryVersionRead`，接口要求返回 `UserStoryDetailView`。HTTP adapter 需要后续 fetch story summary 来组装。

**错误映射**：
- HTTP 404 → `STORY_NOT_FOUND` / `VERSION_NOT_FOUND` / `SESSION_NOT_FOUND`
- HTTP 409 → 按 `detail` 匹配：`row_version` → `STORY_ROW_VERSION_CONFLICT`，`discarded` → `STORY_DISCARDED`，`adopted` → `ADOPTED_VERSION_REQUIRED`
- HTTP 422 → 按 `detail` 匹配：`not ready` → `SESSION_NOT_READY`，`insufficient` → `SESSION_INSUFFICIENT`，`acknowledgement` → `SESSION_NOT_READY`

### 测试覆盖

- readiness 三态映射
- Story 列表 DTO 映射
- Story detail（组装 version title）
- 404 → `StoryApiError('STORY_NOT_FOUND')`
- 409 row_version → `StoryApiError('STORY_ROW_VERSION_CONFLICT')`
- 422 not ready → `StoryApiError('SESSION_NOT_READY')`

---

## Task 4：Provider 模式切换、真实后端联调、质量门

### 改动文件

| 文件 | 操作 |
|------|------|
| `src/features/ai-assistant/context.tsx` | 修改：按 `VITE_API_MODE` 选择 adapter |
| `src/features/ai-assistant/story-context.tsx` | 修改：按 `VITE_API_MODE` 选择 adapter |
| `src/features/ai-assistant/api/__tests__/http-client.test.ts` | 新建：HTTP client 测试 |
| `src/features/ai-assistant/api/__tests__/dto-mapper.test.ts` | 新建：DTO mapper 测试 |
| `src/features/ai-assistant/api/__tests__/brainstorm-http.test.ts` | 新建：Brainstorm HTTP adapter 测试 |
| `src/features/ai-assistant/api/__tests__/story-http.test.ts` | 新建：Story HTTP adapter 测试 |

### Provider 修改

```typescript
// context.tsx
import { getApiMode } from './api/http-client';
import { HttpBrainstormAssistantApi } from './api/http';

export function BrainstormApiProvider({ children }: { children: ReactNode }) {
  const api = useRef<BrainstormAssistantApi>(
    getApiMode() === 'http'
      ? new HttpBrainstormAssistantApi()
      : createMockBrainstormAssistantApi('empty'),
  ).current;
  // ...
}
```

### 质量门

全量运行：
- `pnpm vitest run` — 所有测试（含新增）
- `pnpm typecheck` — TypeScript 编译检查
- `pnpm lint` — ESLint 检查
- `pnpm build` — Vite 构建
- `git diff --check` — 无空白错误

### 真实联调步骤

1. 确认 PostgreSQL 可用、Alembic 0019、OpenAPI 可访问
2. 确认 CORS（通过 Vite proxy 绕过）
3. 启动后端：`uv run python -m uvicorn apps.api.main:app --host 0.0.0.0 --port 8002`
4. 启动前端：`pnpm dev`（Vite 5173，proxy → 8002）
5. `VITE_API_MODE=http` 验证最小闭环

---

## 明确排除

- streaming / SSE
- 真实模型配置
- Batch 2 功能
- 导出 UI
- WorkOrder 分组 UI
- 多模态
- 新依赖（不修改 package.json / pnpm-lock.yaml）
- 后端修改（不进入 D:/开发/reqpilot-phase10b1 修改代码）
- merge / push

---

## 提交计划

| Commit | 内容 |
|--------|------|
| `docs: add Phase 10B1-F1 HTTP integration plan` | 本计划文档 |
| `feat: add HTTP client enhancement and DTO mapper for api integration` | Task 1 |
| `feat: add BrainstormAssistantApi HTTP adapter with full endpoint mapping` | Task 2 |
| `feat: add UserStoryAssistantApi HTTP adapter with full endpoint mapping` | Task 3 |
| `feat: wire api mode switch and run quality gate` | Task 4 |
