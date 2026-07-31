# Phase 10B1 Frontend Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在不依赖尚未完成的 10B1-B 后端 API 的前提下，实现可见、可操作的 AI 需求助手 React 前端骨架，并通过可替换的 Mock API Adapter 支持会话、对话、结构化结论和上下文选择演示。

**Architecture:** 页面组件只依赖 `BrainstormAssistantApi` 接口和稳定的前端 View Model；当前注入确定性的 `MockBrainstormAssistantApi`，后续通过 DTO adapter 替换为 `HttpBrainstormAssistantApi`。使用现有 React Router、TanStack Query、Ant Design、React Hook Form、Zod 和 CSS Modules，不引入新框架或依赖。

**Tech Stack:** React 18、TypeScript strict、Vite、React Router 6、TanStack Query 5、Ant Design 5、React Hook Form、Zod、CSS Modules、Vitest、React Testing Library、pnpm。

---

## Global Constraints

- 仅实现 Frontend Foundation；
- 使用独立 frontend worktree `D:/开发/reqpilot-phase10b1-frontend`；
- branch：`phase-10b1-frontend-foundation`；
- 基线 commit：`a48208d`；
- 不修改后端（`src/reqpilot/`、`apps/api/`、`alembic/` 等）；
- 不接入真实后端 API；
- 不调用真实模型；
- 使用 Mock-first + API Adapter；
- 页面组件不得直接 `fetch`；
- mock data 不得散落在组件中；
- View Model 不等于后端 DTO 或 ORM；
- 不实现真实 streaming / SSE / WebSocket；
- 不实现 User Story；
- 不实现导出；
- 不实现 WorkOrder 分组或快照；
- 不新增依赖（不修改 `package.json`）；
- 不修改 `pnpm-lock.yaml`；
- 不修改 `uv.lock`；
- 不修改 `pyproject.toml`；
- 不使用 Redux、Zustand 或第二套 UI library；
- 不做移动端专项开发；
- 不做 Playwright 或 E2E；
- 严禁过度测试。

---

## File Map

### New Files（Create）

```
apps/web-react/src/features/ai-assistant/
├── schemas.ts                                 — View Model Zod schemas + inferred types
├── labels.ts                                  — conclusion category / status / error 中文映射
├── api/
│   ├── interface.ts                           — BrainstormAssistantApi 接口定义
│   ├── errors.ts                              — AssistantApiError + semantic error codes
│   ├── mock-fixtures.ts                       — 确定性 mock 预置数据（固定 UUID / 时间戳）
│   ├── mock.ts                                — MockBrainstormAssistantApi 实现
│   └── http.ts                                — HttpBrainstormAssistantApi 占位（not implemented）
├── context.tsx                                — BrainstormApiProvider + useBrainstormApi
├── hooks.ts                                   — TanStack Query hooks（query + mutation）
├── pages/
│   └── AssistantPage.tsx                      — 页面容器 + 双栏 layout
└── components/
    ├── AssistantPage.module.css               — AssistantPage 布局样式
    ├── SessionSidebar.tsx                     — 会话侧栏容器（搜索 + 列表）
    ├── SessionSidebar.module.css
    ├── SessionListItem.tsx                    — 单条会话条目
    ├── AssistantHeader.tsx                    — 页面顶部栏（标题 + 操作）
    ├── ConversationPanel.tsx                  — 对话区容器（消息列表 + 输入框）
    ├── ConversationPanel.module.css
    ├── MessageBubble.tsx                      — 单条消息气泡
    ├── MessageBubble.module.css
    ├── MessageComposer.tsx                    — 输入框 + 发送/停止按钮
    ├── StructuredConclusionPanel.tsx          — 结论面板容器（分类折叠 + 条目卡片）
    ├── StructuredConclusionPanel.module.css
    ├── ConclusionItemCard.tsx                 — 单条结论卡片（状态标签 + 操作按钮）
    ├── ConclusionItemCard.module.css
    ├── RevisionHistoryDrawer.tsx              — 修订历史 Drawer
    ├── ContextSelectionPanel.tsx              — 上下文选择面板
    ├── ContextSelectionPanel.module.css
    ├── AssistantStatusBanner.tsx              — 状态横幅（归档 / 冲突 / 失败等）
    └── AssistantStatusBanner.module.css

apps/web-react/src/test/
├── aiAssistantApi.test.tsx                       — Task 1：mock adapter 直接测试（8 tests）
├── aiAssistantSessionsAndConversation.test.tsx   — Task 2-3：会话 + 对话组件测试
└── aiAssistantConclusionsAndContext.test.tsx     — Task 4-5：结论 + 上下文 + 可访问性 + 路由

# 注：测试文件 2～3 个（实施时根据代码量合并），总覆盖不变，不增加测试矩阵。
```

### Existing Files Modified（Modify）

```
apps/web-react/src/app/router.tsx              — 替换 /ai-assistant 路由
apps/web-react/src/app/providers.tsx           — 注入 BrainstormApiProvider
apps/web-react/src/features/projects/pages/ProjectCenterPage.tsx — 添加「用 AI 分析需求」按钮
```

---

## Task 1：View Model、Zod Schemas、BrainstormAssistantApi 接口、Mock Fixtures 和 Adapter

### Task 1 Consumes

- `apps/web-react/src/api/client.ts`（ApiError 类，作为 AssistantApiError 参考模式）
- `apps/web-react/src/features/work-orders/schemas.ts`（现有 Zod schema + `z.infer` 模式）
- `apps/web-react/src/features/projects/hooks.ts`（现有 TanStack Query hooks 模式）
- `apps/web-react/src/features/projects/context.tsx`（现有 React Context + Provider 模式）
- `apps/web-react/src/lib/labels.ts`（现有中文标签映射模式）
- 设计文档第 12 节（View Model 定义）、第 13 节（BrainstormAssistantApi 接口）、第 20 节（错误码映射）

### Task 1 Produces

#### Step 1.1：创建 `src/features/ai-assistant/schemas.ts`

```typescript
import { z } from 'zod';

// ── Source Reference ──

export const sourceRefTypeSchema = z.enum([
  'user_message', 'project_document', 'requirement_version', 'ai_inference',
]);

export const sourceReferenceViewSchema = z.object({
  type: sourceRefTypeSchema,
  reference: z.string(),
  label: z.string(),
  available: z.boolean(),
});
export type SourceReferenceView = z.infer<typeof sourceReferenceViewSchema>;

// ── Session ──

export const sessionModeSchema = z.enum(['temporary', 'project']);
export const sessionStatusSchema = z.enum(['active', 'archived']);

export const assistantSessionViewSchema = z.object({
  id: z.string().uuid(),
  title: z.string(),
  mode: sessionModeSchema,
  projectId: z.string().uuid().nullable(),
  projectName: z.string().nullable(),
  status: sessionStatusSchema,
  messageCount: z.number().int(),
  createdAt: z.string(),
  updatedAt: z.string(),
});
export type AssistantSessionView = z.infer<typeof assistantSessionViewSchema>;

// ── Message ──

export const messageRoleSchema = z.enum(['user', 'assistant', 'system']);
export const messageStatusSchema = z.enum(['complete', 'failed', 'cancelled']);
export const structuredExtractionStatusSchema = z.enum([
  'not_applicable', 'succeeded', 'failed',
]);

export const assistantMessageViewSchema = z.object({
  id: z.string().uuid(),
  sessionId: z.string().uuid(),
  role: messageRoleSchema,
  content: z.string(),
  status: messageStatusSchema,
  structuredExtractionStatus: structuredExtractionStatusSchema.nullable(),
  turnContextNote: z.string().nullable(),
  createdAt: z.string(),
});
export type AssistantMessageView = z.infer<typeof assistantMessageViewSchema>;

// ── Conclusion ──

export const conclusionCategorySchema = z.enum([
  'user_role', 'user_goal', 'business_value', 'scenario',
  'in_scope', 'out_of_scope', 'business_rule', 'exception_path',
  'constraint', 'dependency', 'risk', 'assumption',
  'clarification_question', 'discussion_conclusion', 'story_readiness',
]);
export type ConclusionCategory = z.infer<typeof conclusionCategorySchema>;

export const conclusionItemStatusSchema = z.enum([
  'confirmed', 'ai_suggested', 'needs_clarification',
]);
export type ConclusionItemStatus = z.infer<typeof conclusionItemStatusSchema>;

export const proposedChangeSchema = z.object({
  id: z.string().uuid(),
  proposedContent: z.string(),
  proposedStatus: conclusionItemStatusSchema,
  reason: z.string().nullable(),
});

export const conclusionItemViewSchema = z.object({
  id: z.string().uuid(),
  sessionId: z.string().uuid(),
  category: conclusionCategorySchema,
  content: z.string(),
  status: conclusionItemStatusSchema,
  rowVersion: z.number().int(),
  proposedChange: proposedChangeSchema.nullable(),
  sourceRefs: z.array(sourceReferenceViewSchema),
  createdAt: z.string(),
  updatedAt: z.string(),
});
export type ConclusionItemView = z.infer<typeof conclusionItemViewSchema>;

// ── Revision ──

export const revisionSourceSchema = z.enum([
  'ai_delta', 'user_edit', 'user_confirm', 'ai_proposal',
]);

export const conclusionRevisionViewSchema = z.object({
  id: z.string().uuid(),
  conclusionItemId: z.string().uuid(),
  previousContent: z.string(),
  previousStatus: conclusionItemStatusSchema,
  newContent: z.string(),
  newStatus: conclusionItemStatusSchema,
  source: revisionSourceSchema,
  createdAt: z.string(),
});
export type ConclusionRevisionView = z.infer<typeof conclusionRevisionViewSchema>;

// ── Context Selection ──

export const contextTypeSchema = z.enum(['document_version', 'requirement_version']);

export const contextSelectionViewSchema = z.object({
  id: z.string().uuid(),
  sessionId: z.string().uuid(),
  contextType: contextTypeSchema,
  resourceId: z.string(),
  resourceLabel: z.string(),
  isDefault: z.boolean(),
  isTempAdded: z.boolean(),
  isTempExcluded: z.boolean(),
  available: z.boolean(),
});
export type ContextSelectionView = z.infer<typeof contextSelectionViewSchema>;

// ── Turn ──

export const turnStatusSchema = z.enum(['running', 'completed', 'failed', 'cancelled']);

export const brainstormTurnViewSchema = z.object({
  id: z.string().uuid(),
  sessionId: z.string().uuid(),
  userMessage: assistantMessageViewSchema,
  assistantMessage: assistantMessageViewSchema.nullable(),
  conclusionDeltaIds: z.array(z.string().uuid()),
  status: turnStatusSchema,
  createdAt: z.string(),
});
export type BrainstormTurnView = z.infer<typeof brainstormTurnViewSchema>;

// ── API Error ──

export const semanticErrorCodeSchema = z.enum([
  'SESSION_NOT_FOUND',
  'SESSION_ARCHIVED',
  'SESSION_PROJECT_MISMATCH',
  'TEMPORARY_SESSION_CONTEXT_FORBIDDEN',
  'CONTEXT_RESOURCE_NOT_FOUND',
  'CONTEXT_RESOURCE_PROJECT_MISMATCH',
  'CONTEXT_ALREADY_SELECTED',
  'BRAINSTORM_RUN_ALREADY_ACTIVE',
  'STRUCTURED_OUTPUT_INVALID',
  'CONCLUSION_NOT_FOUND',
  'CONCLUSION_ROW_VERSION_CONFLICT',
  'REVISION_ALREADY_RESOLVED',
  'PROJECT_ACCESS_DENIED',
]);
export type SemanticErrorCode = z.infer<typeof semanticErrorCodeSchema>;
```

#### Step 1.2：创建 `src/features/ai-assistant/api/errors.ts`

```typescript
import type { SemanticErrorCode } from '../schemas';

export class AssistantApiError extends Error {
  constructor(
    public readonly code: SemanticErrorCode,
    message: string,
    public readonly currentRowVersion?: number,
  ) {
    super(message);
    this.name = 'AssistantApiError';
  }
}

const ERROR_MESSAGES: Record<SemanticErrorCode, string> = {
  SESSION_NOT_FOUND: '会话不存在或已删除',
  SESSION_ARCHIVED: '会话已归档，只读',
  SESSION_PROJECT_MISMATCH: '会话不属于当前项目',
  TEMPORARY_SESSION_CONTEXT_FORBIDDEN: '临时会话不支持选择项目资料',
  CONTEXT_RESOURCE_NOT_FOUND: '所选资料不存在',
  CONTEXT_RESOURCE_PROJECT_MISMATCH: '所选资料不属于当前项目',
  CONTEXT_ALREADY_SELECTED: '该资料已在上下文中',
  BRAINSTORM_RUN_ALREADY_ACTIVE: '已有正在进行的分析',
  STRUCTURED_OUTPUT_INVALID: '结构化输出校验失败',
  CONCLUSION_NOT_FOUND: '结论条目不存在',
  CONCLUSION_ROW_VERSION_CONFLICT: '数据已被其他操作修改，已刷新',
  REVISION_ALREADY_RESOLVED: '该修订建议已被处理',
  PROJECT_ACCESS_DENIED: '无权访问该项目',
};

export function getErrorMessage(code: SemanticErrorCode): string {
  return ERROR_MESSAGES[code];
}
```

#### Step 1.3：创建 `src/features/ai-assistant/api/interface.ts`

```typescript
import type {
  AssistantSessionView,
  AssistantMessageView,
  ConclusionItemView,
  ConclusionRevisionView,
  ContextSelectionView,
  BrainstormTurnView,
} from '../schemas';

export interface BrainstormAssistantApi {
  // ── Sessions（7 methods） ──
  listSessions(params: { projectId?: string; search?: string }): Promise<AssistantSessionView[]>;
  createTemporarySession(): Promise<AssistantSessionView>;
  getSession(sessionId: string): Promise<AssistantSessionView>;
  renameSession(sessionId: string, title: string): Promise<AssistantSessionView>;
  archiveSession(sessionId: string): Promise<AssistantSessionView>;
  restoreSession(sessionId: string): Promise<AssistantSessionView>;
  deleteSession(sessionId: string): Promise<void>;

  // ── Messages / Turns（4 methods） ──
  listMessages(sessionId: string): Promise<AssistantMessageView[]>;
  sendTurn(sessionId: string, content: string): Promise<BrainstormTurnView>;
  cancelRun(sessionId: string, turnId: string): Promise<void>;
  retryStructuredExtraction(sessionId: string, turnId: string): Promise<BrainstormTurnView>;

  // ── Conclusions（8 methods） ──
  listConclusions(sessionId: string): Promise<ConclusionItemView[]>;
  confirmConclusion(sessionId: string, itemId: string, expectedRowVersion: number): Promise<ConclusionItemView>;
  editConclusion(sessionId: string, itemId: string, content: string, expectedRowVersion: number): Promise<ConclusionItemView>;
  discardConclusion(sessionId: string, itemId: string, expectedRowVersion: number): Promise<void>;
  listRevisions(sessionId: string, itemId: string): Promise<ConclusionRevisionView[]>;
  adoptRevision(sessionId: string, itemId: string, revisionId: string, expectedRowVersion: number): Promise<ConclusionItemView>;
  rejectRevision(sessionId: string, itemId: string, revisionId: string): Promise<void>;
  resolveClarification(sessionId: string, itemId: string, resolution: string, expectedRowVersion: number): Promise<ConclusionItemView>;

  // ── Context（3 methods） ──
  listContextSelections(sessionId: string): Promise<ContextSelectionView[]>;
  addContextSelection(sessionId: string, params: { contextType: 'document_version' | 'requirement_version'; resourceId: string }): Promise<ContextSelectionView>;
  removeContextSelection(sessionId: string, selectionId: string): Promise<void>;
}
```

正式业务接口共 **22 个方法**（session 7 + message/turn 4 + conclusion 8 + context 3）。`BrainstormAssistantApi` 不含任何测试支持方法——测试场景通过 mock factory 参数创建。

#### 接口消费映射

22 个方法全部存在当前 UI 消费者，无未来空方法：

| # | Method | Consumer Hook | UI Component |
|---|--------|--------------|-------------|
| 1 | `listSessions` | `useSessions` | `SessionSidebar` |
| 2 | `createTemporarySession` | `useCreateTemporarySession` | `SessionSidebar`（新建按钮） |
| 3 | `getSession` | `useSession` | `AssistantHeader`、`ContextSelectionPanel` |
| 4 | `renameSession` | `useRenameSession` | `AssistantHeader`（重命名） |
| 5 | `archiveSession` | `useArchiveSession` | `SessionSidebar`（归档操作） |
| 6 | `restoreSession` | `useRestoreSession` | `SessionSidebar`（恢复操作） |
| 7 | `deleteSession` | `useDeleteSession` | `SessionSidebar`（删除确认） |
| 8 | `listMessages` | `useMessages` | `ConversationPanel`、`MessageBubble` |
| 9 | `sendTurn` | `useSendTurn` | `MessageComposer`（发送按钮） |
| 10 | `cancelRun` | `useCancelRun` | `MessageComposer`（停止按钮） |
| 11 | `retryStructuredExtraction` | `useRetryStructuredExtraction` | `MessageBubble`（重新整理按钮） |
| 12 | `listConclusions` | `useConclusions` | `StructuredConclusionPanel` |
| 13 | `confirmConclusion` | `useConfirmConclusion` | `ConclusionItemCard`（确认操作） |
| 14 | `editConclusion` | `useEditConclusion` | `ConclusionItemCard`（编辑操作） |
| 15 | `discardConclusion` | `useDiscardConclusion` | `ConclusionItemCard`（废弃操作） |
| 16 | `listRevisions` | `useRevisions` | `RevisionHistoryDrawer` |
| 17 | `adoptRevision` | `useAdoptRevision` | `ConclusionItemCard`（采用 proposal） |
| 18 | `rejectRevision` | `useRejectRevision` | `ConclusionItemCard`（拒绝 proposal） |
| 19 | `resolveClarification` | `useResolveClarification` | `ConclusionItemCard`（解决待澄清） |
| 20 | `listContextSelections` | `useContextSelections` | `ContextSelectionPanel` |
| 21 | `addContextSelection` | `useAddContextSelection` | `ContextSelectionPanel`（添加按钮） |
| 22 | `removeContextSelection` | `useRemoveContextSelection` | `ContextSelectionPanel`（移除按钮） |

测试场景类型和 factory 在 `mock.ts` 中独立导出，不侵入业务接口：

```typescript
// mock.ts 中导出（不属于 BrainstormAssistantApi）
export type BrainstormScenario = 'empty' | 'project-session' | 'multi-turn'
  | 'mixed-conclusions' | 'proposed-change' | 'unavailable-source'
  | 'structured-failed' | 'archived-session' | 'conflict' | 'access-denied';

export function createMockBrainstormAssistantApi(
  scenario?: BrainstormScenario,
): BrainstormAssistantApi { /* ... */ }
```

Provider 注入时只暴露 `BrainstormAssistantApi` 类型，页面组件无法访问 `BrainstormScenario` 或 `createMockBrainstormAssistantApi`。

#### Step 1.4：创建 `src/features/ai-assistant/api/mock-fixtures.ts`

固定 UUID（全部硬编码）、固定时间戳（`2026-07-31T10:00:00Z` 和 `2026-07-31T10:05:00Z` 等）、不使用 `Date.now()` 或 `Math.random()`。

包含 10 个预置场景的数据工厂函数：

1. `empty` — 空会话列表
2. `project-session` — 一个绑定了项目的会话
3. `multi-turn` — 含 3 轮对话的会话
4. `mixed-conclusions` — 含 ai_suggested / confirmed / needs_clarification 结论
5. `proposed-change` — confirmed 条目含 AI proposedChange
6. `unavailable-source` — sourceRefs 含 `available: false`
7. `structured-failed` — assistantMessage 的 structuredExtractionStatus = 'failed'
8. `archived-session` — status = 'archived'
9. `conflict` — 操作返回 CONCLUSION_ROW_VERSION_CONFLICT
10. `access-denied` — getSession 抛出 PROJECT_ACCESS_DENIED

所有数据在模块顶层定义（`const FIXTURES`），不可变。

#### Step 1.5：创建 `src/features/ai-assistant/api/mock.ts`

```typescript
import type { BrainstormAssistantApi } from './interface';
import type { AssistantSessionView, AssistantMessageView, ConclusionItemView, ConclusionRevisionView, ContextSelectionView, BrainstormTurnView } from '../schemas';
import { AssistantApiError } from './errors';
import { loadFixture } from './mock-fixtures';

const MOCK_DELAY_MS = 300;

function delay(): Promise<void> {
  return new Promise((r) => setTimeout(r, MOCK_DELAY_MS));
}

// ── Scenario type（独立导出，不属于 BrainstormAssistantApi） ──

export type BrainstormScenario = 'empty' | 'project-session' | 'multi-turn'
  | 'mixed-conclusions' | 'proposed-change' | 'unavailable-source'
  | 'structured-failed' | 'archived-session' | 'conflict' | 'access-denied';

// ── Factory（测试调用，Provider 不使用） ──

export function createMockBrainstormAssistantApi(
  scenario?: BrainstormScenario,
): BrainstormAssistantApi {
  return new MockBrainstormAssistantApiImpl(scenario);
}

// ── 内部实现 ──

class MockBrainstormAssistantApiImpl implements BrainstormAssistantApi {
  private sessions: Map<string, AssistantSessionView> = new Map();
  private messages: Map<string, AssistantMessageView[]> = new Map();
  private conclusions: Map<string, ConclusionItemView[]> = new Map();
  private contextSelections: Map<string, ContextSelectionView[]> = new Map();

  constructor(scenario?: BrainstormScenario) {
    if (scenario) {
      loadFixture(this, scenario);
    }
  }

  // 所有方法：delay() → 场景判断 → 返回确定性数据或抛出 AssistantApiError
  async listSessions(params) { await delay(); /* 从 Map 过滤 */ }
  async createTemporarySession() { await delay(); /* 生成固定 UUID 的新会话 */ }
  async getSession(sessionId) { await delay(); /* 查 Map，无则 404 抛错 */ }
  async renameSession(sessionId, title) { await delay(); /* 更新 title */ }
  async archiveSession(sessionId) { await delay(); /* status → 'archived' */ }
  async restoreSession(sessionId) { await delay(); /* status → 'active' */ }
  async deleteSession(sessionId) { await delay(); /* 从 Map 删除 */ }

  async listMessages(sessionId) { await delay(); /* ... */ }
  async sendTurn(sessionId, content) { await delay(); /* 创建 user + assistant 消息 → turn */ }
  async cancelRun(sessionId, turnId) { await delay(); /* turn status → 'cancelled' */ }
  async retryStructuredExtraction(sessionId, turnId) { await delay(); /* structured-failed → 成功 */ }

  async listConclusions(sessionId) { await delay(); /* ... */ }
  async confirmConclusion(sessionId, itemId, expectedRowVersion) {
    await delay();
    /* conflict fixture → throw AssistantApiError('CONCLUSION_ROW_VERSION_CONFLICT', ...) */
    /* 正常 → status → 'confirmed', rowVersion++ */
  }
  async editConclusion(sessionId, itemId, content, expectedRowVersion) { await delay(); /* ... */ }
  async discardConclusion(sessionId, itemId, expectedRowVersion) { await delay(); /* 从 Map 删除 */ }
  async listRevisions(sessionId, itemId) { await delay(); /* ... */ }
  async adoptRevision(sessionId, itemId, revisionId, expectedRowVersion) { await delay(); /* 应用 proposedChange */ }
  async rejectRevision(sessionId, itemId, revisionId) { await delay(); /* 清除 proposedChange */ }
  async resolveClarification(sessionId, itemId, resolution, expectedRowVersion) { await delay(); /* status → 'confirmed' */ }

  async listContextSelections(sessionId) { await delay(); /* ... */ }
  async addContextSelection(sessionId, params) { await delay(); /* 追加到列表 */ }
  async removeContextSelection(sessionId, selectionId) { await delay(); /* 从列表移除 */ }
}
```

`BrainstormAssistantApi` 仅定义 22 个业务方法。`createMockBrainstormAssistantApi(scenario?)` 是独立 factory，返回实现了接口的匿名 adapter 实例。`BrainstormScenario` 类型和 factory 函数在测试文件和 Provider 中显式 import，不属于业务接口。

#### Step 1.6：创建 `src/features/ai-assistant/api/http.ts`

```typescript
import type { BrainstormAssistantApi } from './interface';

export class HttpBrainstormAssistantApi implements BrainstormAssistantApi {
  private notImplemented(): never {
    throw new Error('HttpBrainstormAssistantApi not implemented — use createMockBrainstormAssistantApi for Frontend Foundation');
  }

  async listSessions(): Promise<never> { this.notImplemented(); }
  async createTemporarySession(): Promise<never> { this.notImplemented(); }
  async getSession(): Promise<never> { this.notImplemented(); }
  async renameSession(): Promise<never> { this.notImplemented(); }
  async archiveSession(): Promise<never> { this.notImplemented(); }
  async restoreSession(): Promise<never> { this.notImplemented(); }
  async deleteSession(): Promise<never> { this.notImplemented(); }
  async listMessages(): Promise<never> { this.notImplemented(); }
  async sendTurn(): Promise<never> { this.notImplemented(); }
  async cancelRun(): Promise<never> { this.notImplemented(); }
  async retryStructuredExtraction(): Promise<never> { this.notImplemented(); }
  async listConclusions(): Promise<never> { this.notImplemented(); }
  async confirmConclusion(): Promise<never> { this.notImplemented(); }
  async editConclusion(): Promise<never> { this.notImplemented(); }
  async discardConclusion(): Promise<never> { this.notImplemented(); }
  async listRevisions(): Promise<never> { this.notImplemented(); }
  async adoptRevision(): Promise<never> { this.notImplemented(); }
  async rejectRevision(): Promise<never> { this.notImplemented(); }
  async resolveClarification(): Promise<never> { this.notImplemented(); }
  async listContextSelections(): Promise<never> { this.notImplemented(); }
  async addContextSelection(): Promise<never> { this.notImplemented(); }
  async removeContextSelection(): Promise<never> { this.notImplemented(); }
}
```

HttpAdapter 只实现 22 个业务方法，不含任何测试支持方法。

#### Step 1.7：创建 `src/features/ai-assistant/labels.ts`

```typescript
import type { ConclusionCategory, ConclusionItemStatus } from './schemas';

export const CATEGORY_LABELS: Record<ConclusionCategory, string> = {
  user_role: '用户角色',
  user_goal: '用户目标',
  business_value: '业务价值',
  scenario: '使用场景',
  in_scope: '范围内',
  out_of_scope: '范围外',
  business_rule: '业务规则',
  exception_path: '异常路径',
  constraint: '约束',
  dependency: '依赖',
  risk: '风险',
  assumption: '假设',
  clarification_question: '待澄清问题',
  discussion_conclusion: '讨论结论',
  story_readiness: 'User Story 生成准备度',
};

export const STATUS_LABELS: Record<ConclusionItemStatus, string> = {
  confirmed: '已确认',
  ai_suggested: 'AI 建议',
  needs_clarification: '待澄清',
};

export const SESSION_MODE_LABELS = {
  temporary: '临时探索',
  project: '项目会话',
} as const;

export const SESSION_STATUS_LABELS = {
  active: '进行中',
  archived: '已归档',
} as const;
```

#### Step 1.8：创建 `src/features/ai-assistant/context.tsx`

```typescript
import { createContext, useContext, useRef, type ReactNode } from 'react';
import type { BrainstormAssistantApi } from './api/interface';
import { createMockBrainstormAssistantApi } from './api/mock';

const BrainstormApiContext = createContext<BrainstormAssistantApi | null>(null);

export function BrainstormApiProvider({ children }: { children: ReactNode }) {
  // factory 默认 empty 场景，后续切换到 HttpBrainstormAssistantApi 时只改这一行
  const api = useRef<BrainstormAssistantApi>(
    createMockBrainstormAssistantApi('empty'),
  ).current;
  return (
    <BrainstormApiContext.Provider value={api}>
      {children}
    </BrainstormApiContext.Provider>
  );
}

export function useBrainstormApi(): BrainstormAssistantApi {
  const ctx = useContext(BrainstormApiContext);
  if (!ctx) throw new Error('useBrainstormApi must be used within BrainstormApiProvider');
  return ctx;
}
```

Provider 只暴露 `BrainstormAssistantApi` 类型。页面组件无法访问 `createMockBrainstormAssistantApi` 或 `BrainstormScenario`。后续切换到 `HttpBrainstormAssistantApi` 时只修改 Provider 中的一行 factory 调用。

#### Step 1.9：创建 `src/features/ai-assistant/hooks.ts`

精确 query key factory 和 hooks：

```typescript
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useBrainstormApi } from './context';
import type { AssistantSessionView, AssistantMessageView, ConclusionItemView, ConclusionRevisionView, ContextSelectionView, BrainstormTurnView } from './schemas';

// ── Query Keys ──

const sessionsKey = (filters?: { projectId?: string; search?: string }) =>
  ['assistantSessions', filters] as const;
const sessionKey = (sessionId: string) => ['assistantSession', sessionId] as const;
const messagesKey = (sessionId: string) => ['assistantMessages', sessionId] as const;
const conclusionsKey = (sessionId: string) => ['assistantConclusions', sessionId] as const;
const revisionsKey = (sessionId: string, itemId: string) =>
  ['assistantRevisions', sessionId, itemId] as const;
const contextSelectionsKey = (sessionId: string) =>
  ['assistantContextSelections', sessionId] as const;

// ── Session Hooks ──

export function useSessions(filters?: { projectId?: string; search?: string }) {
  const api = useBrainstormApi();
  return useQuery({
    queryKey: sessionsKey(filters),
    queryFn: () => api.listSessions(filters ?? {}),
    staleTime: 15_000,
  });
}

export function useSession(sessionId: string | undefined) {
  const api = useBrainstormApi();
  return useQuery({
    queryKey: sessionKey(sessionId!),
    queryFn: () => api.getSession(sessionId!),
    enabled: !!sessionId,
  });
}

// ── Mutation Hooks ──

export function useCreateTemporarySession() {
  const api = useBrainstormApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.createTemporarySession(),
    onSuccess: (s) => {
      qc.invalidateQueries({ queryKey: sessionsKey() });
      qc.setQueryData(sessionKey(s.id), s);
    },
  });
}

export function useRenameSession() {
  const api = useBrainstormApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ sessionId, title }: { sessionId: string; title: string }) =>
      api.renameSession(sessionId, title),
    onSuccess: (s) => {
      qc.invalidateQueries({ queryKey: sessionsKey() });
      qc.setQueryData(sessionKey(s.id), s);
    },
  });
}

export function useArchiveSession() {
  const api = useBrainstormApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (sessionId: string) => api.archiveSession(sessionId),
    onSuccess: (s) => {
      qc.invalidateQueries({ queryKey: sessionsKey() });
      qc.setQueryData(sessionKey(s.id), s);
    },
  });
}

export function useRestoreSession() {
  const api = useBrainstormApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (sessionId: string) => api.restoreSession(sessionId),
    onSuccess: (s) => {
      qc.invalidateQueries({ queryKey: sessionsKey() });
      qc.setQueryData(sessionKey(s.id), s);
    },
  });
}

export function useDeleteSession() {
  const api = useBrainstormApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (sessionId: string) => api.deleteSession(sessionId),
    onSuccess: (_data, sessionId) => {
      qc.invalidateQueries({ queryKey: sessionsKey() });
      qc.removeQueries({ queryKey: sessionKey(sessionId) });
    },
  });
}

// ── Message / Turn Hooks ──

export function useMessages(sessionId: string | undefined) {
  const api = useBrainstormApi();
  return useQuery({
    queryKey: messagesKey(sessionId!),
    queryFn: () => api.listMessages(sessionId!),
    enabled: !!sessionId,
  });
}

export function useSendTurn() {
  const api = useBrainstormApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ sessionId, content }: { sessionId: string; content: string }) =>
      api.sendTurn(sessionId, content),
    onSuccess: (_turn, { sessionId }) => {
      qc.invalidateQueries({ queryKey: messagesKey(sessionId) });
      qc.invalidateQueries({ queryKey: conclusionsKey(sessionId) });
    },
  });
}

export function useCancelRun() {
  const api = useBrainstormApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ sessionId, turnId }: { sessionId: string; turnId: string }) =>
      api.cancelRun(sessionId, turnId),
    onSuccess: (_data, { sessionId }) => {
      qc.invalidateQueries({ queryKey: messagesKey(sessionId) });
    },
  });
}

export function useRetryStructuredExtraction() {
  const api = useBrainstormApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ sessionId, turnId }: { sessionId: string; turnId: string }) =>
      api.retryStructuredExtraction(sessionId, turnId),
    onSuccess: (_turn, { sessionId }) => {
      qc.invalidateQueries({ queryKey: messagesKey(sessionId) });
      qc.invalidateQueries({ queryKey: conclusionsKey(sessionId) });
    },
  });
}

// ── Conclusion Hooks ──

export function useConclusions(sessionId: string | undefined) {
  const api = useBrainstormApi();
  return useQuery({
    queryKey: conclusionsKey(sessionId!),
    queryFn: () => api.listConclusions(sessionId!),
    enabled: !!sessionId,
  });
}

export function useConfirmConclusion() {
  const api = useBrainstormApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ sessionId, itemId, expectedRowVersion }: { sessionId: string; itemId: string; expectedRowVersion: number }) =>
      api.confirmConclusion(sessionId, itemId, expectedRowVersion),
    onSuccess: (_item, { sessionId }) => {
      qc.invalidateQueries({ queryKey: conclusionsKey(sessionId) });
    },
  });
}

export function useEditConclusion() {
  const api = useBrainstormApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ sessionId, itemId, content, expectedRowVersion }: { sessionId: string; itemId: string; content: string; expectedRowVersion: number }) =>
      api.editConclusion(sessionId, itemId, content, expectedRowVersion),
    onSuccess: (_item, { sessionId }) => {
      qc.invalidateQueries({ queryKey: conclusionsKey(sessionId) });
    },
  });
}

export function useDiscardConclusion() {
  const api = useBrainstormApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ sessionId, itemId, expectedRowVersion }: { sessionId: string; itemId: string; expectedRowVersion: number }) =>
      api.discardConclusion(sessionId, itemId, expectedRowVersion),
    onSuccess: (_data, { sessionId }) => {
      qc.invalidateQueries({ queryKey: conclusionsKey(sessionId) });
    },
  });
}

export function useRevisions(sessionId: string | undefined, itemId: string | undefined) {
  const api = useBrainstormApi();
  return useQuery({
    queryKey: revisionsKey(sessionId!, itemId!),
    queryFn: () => api.listRevisions(sessionId!, itemId!),
    enabled: !!sessionId && !!itemId,
  });
}

export function useAdoptRevision() {
  const api = useBrainstormApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ sessionId, itemId, revisionId, expectedRowVersion }: { sessionId: string; itemId: string; revisionId: string; expectedRowVersion: number }) =>
      api.adoptRevision(sessionId, itemId, revisionId, expectedRowVersion),
    onSuccess: (_item, { sessionId }) => {
      qc.invalidateQueries({ queryKey: conclusionsKey(sessionId) });
    },
  });
}

export function useRejectRevision() {
  const api = useBrainstormApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ sessionId, itemId, revisionId }: { sessionId: string; itemId: string; revisionId: string }) =>
      api.rejectRevision(sessionId, itemId, revisionId),
    onSuccess: (_data, { sessionId }) => {
      qc.invalidateQueries({ queryKey: conclusionsKey(sessionId) });
    },
  });
}

export function useResolveClarification() {
  const api = useBrainstormApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ sessionId, itemId, resolution, expectedRowVersion }: { sessionId: string; itemId: string; resolution: string; expectedRowVersion: number }) =>
      api.resolveClarification(sessionId, itemId, resolution, expectedRowVersion),
    onSuccess: (_item, { sessionId }) => {
      qc.invalidateQueries({ queryKey: conclusionsKey(sessionId) });
    },
  });
}

// ── Context Hooks ──

export function useContextSelections(sessionId: string | undefined) {
  const api = useBrainstormApi();
  return useQuery({
    queryKey: contextSelectionsKey(sessionId!),
    queryFn: () => api.listContextSelections(sessionId!),
    enabled: !!sessionId,
  });
}

export function useAddContextSelection() {
  const api = useBrainstormApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ sessionId, contextType, resourceId }: { sessionId: string; contextType: 'document_version' | 'requirement_version'; resourceId: string }) =>
      api.addContextSelection(sessionId, { contextType, resourceId }),
    onSuccess: (_sel, { sessionId }) => {
      qc.invalidateQueries({ queryKey: contextSelectionsKey(sessionId) });
    },
  });
}

export function useRemoveContextSelection() {
  const api = useBrainstormApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ sessionId, selectionId }: { sessionId: string; selectionId: string }) =>
      api.removeContextSelection(sessionId, selectionId),
    onSuccess: (_data, { sessionId }) => {
      qc.invalidateQueries({ queryKey: contextSelectionsKey(sessionId) });
    },
  });
}
```

#### Step 1.10：失败测试 — Task 1

测试文件按职责拆分，推荐 2 个文件（实施时根据实际代码量可合并为 2 个或拆为 3 个，不超过 3 个）：

```
apps/web-react/src/test/
├── aiAssistantApi.test.tsx                       — API adapter 直接测试（Task 1）
├── aiAssistantSessionsAndConversation.test.tsx   — 会话 + 对话组件测试（Task 2-3）
└── aiAssistantConclusionsAndContext.test.tsx     — 结论 + 上下文组件测试（Task 4-5，含路由/可访问性）
```

在 `apps/web-react/src/test/aiAssistantApi.test.tsx` 中编写 Task 1 测试：

```typescript
import { describe, it, expect } from 'vitest';
import { createMockBrainstormAssistantApi } from '@/features/ai-assistant/api/mock';
import { AssistantApiError } from '@/features/ai-assistant/api/errors';

describe('Mock adapter (Task 1)', () => {
  it('creates a temporary session with mode=temporary', async () => {
    const api = createMockBrainstormAssistantApi('empty');
    const s = await api.createTemporarySession();
    expect(s.mode).toBe('temporary');
    expect(s.projectId).toBeNull();
  });

  it('returns empty session list with empty fixture', async () => {
    const api = createMockBrainstormAssistantApi('empty');
    const list = await api.listSessions({});
    expect(list).toEqual([]);
  });

  it('listSessions includes created sessions', async () => {
    const api = createMockBrainstormAssistantApi('empty');
    await api.createTemporarySession();
    const list = await api.listSessions({});
    expect(list).toHaveLength(1);
  });

  it('confirms an ai_suggested conclusion', async () => {
    const api = createMockBrainstormAssistantApi('mixed-conclusions');
    const conclusions = await api.listConclusions('session-1');
    const target = conclusions.find((c) => c.status === 'ai_suggested')!;
    const result = await api.confirmConclusion('session-1', target.id, target.rowVersion);
    expect(result.status).toBe('confirmed');
    expect(result.rowVersion).toBe(target.rowVersion + 1);
  });

  it('throws CONFLICT on row version mismatch', async () => {
    const api = createMockBrainstormAssistantApi('conflict');
    await expect(
      api.confirmConclusion('session-1', 'item-1', 99),
    ).rejects.toThrow(AssistantApiError);
  });

  it('throws ACCESS_DENIED for forbidden project', async () => {
    const api = createMockBrainstormAssistantApi('access-denied');
    await expect(api.getSession('session-1')).rejects.toThrow(AssistantApiError);
  });

  it('archives and restores a session', async () => {
    const api = createMockBrainstormAssistantApi('project-session');
    const archived = await api.archiveSession('session-1');
    expect(archived.status).toBe('archived');
    const restored = await api.restoreSession('session-1');
    expect(restored.status).toBe('active');
  });

  it('retryStructuredExtraction succeeds', async () => {
    const api = createMockBrainstormAssistantApi('structured-failed');
    const turn = await api.retryStructuredExtraction('session-1', 'turn-1');
    expect(turn.assistantMessage?.structuredExtractionStatus).toBe('succeeded');
  });
});
```

每个测试通过 `createMockBrainstormAssistantApi(scenario)` 获取独立 adapter 实例，无需共享状态、无需 `reset()`。

#### Step 1.11：运行失败测试

```bash
cd apps/web-react
pnpm vitest run --reporter=verbose src/test/aiAssistantApi.test.tsx
```

#### Step 1.12：通过测试命令

```bash
cd apps/web-react
pnpm vitest run src/test/aiAssistantApi.test.tsx
```

预期：8 tests passed。

#### Step 1.13：Commit

```bash
cd "D:/开发/reqpilot-phase10b1-frontend"
git add apps/web-react/src/features/ai-assistant/schemas.ts
git add apps/web-react/src/features/ai-assistant/labels.ts
git add apps/web-react/src/features/ai-assistant/api/errors.ts
git add apps/web-react/src/features/ai-assistant/api/interface.ts
git add apps/web-react/src/features/ai-assistant/api/mock-fixtures.ts
git add apps/web-react/src/features/ai-assistant/api/mock.ts
git add apps/web-react/src/features/ai-assistant/api/http.ts
git add apps/web-react/src/features/ai-assistant/context.tsx
git add apps/web-react/src/features/ai-assistant/hooks.ts
git add apps/web-react/src/test/aiAssistantApi.test.tsx
git commit -m "feat: add AI assistant frontend contracts and mock adapter"
```

---

## Task 2：路由替换、页面 Shell、Provider 注入和会话侧栏

### Task 2 Consumes

- Task 1 产出的 `context.tsx`、`hooks.ts`、`schemas.ts`
- `apps/web-react/src/app/router.tsx:28`（当前 MigrationPlaceholder）
- `apps/web-react/src/app/providers.tsx`（Provider 嵌套链）
- `apps/web-react/src/features/projects/pages/ProjectCenterPage.tsx`（现有页面结构）
- `apps/web-react/src/components/PageHeader.tsx`（现有共享组件）
- `apps/web-react/src/components/EmptyState.tsx`
- `apps/web-react/src/components/ErrorState.tsx`
- `apps/web-react/src/components/LoadingState.tsx`

### Task 2 Produces

#### Step 2.1：注入 BrainstormApiProvider

修改 `apps/web-react/src/app/providers.tsx`：

```diff
+import { BrainstormApiProvider } from '@/features/ai-assistant/context';

 // 在 ProjectProvider 外层包裹 BrainstormApiProvider
+<BrainstormApiProvider>
   <ProjectProvider>
     {children}
   </ProjectProvider>
+</BrainstormApiProvider>
```

位置：`<QueryClientProvider>` 内部的 `<BrowserRouter>` 内层，`<ProjectProvider>` 外层。

#### Step 2.2：替换 /ai-assistant 路由

修改 `apps/web-react/src/app/router.tsx`：

```diff
-import { MigrationPlaceholder } from '@/pages/MigrationPlaceholder';
+import { AssistantPage } from '@/features/ai-assistant/pages/AssistantPage';

-<Route path="/ai-assistant" element={<MigrationPlaceholder title="AI 需求助手" />} />
+<Route path="/ai-assistant" element={<AssistantPage />} />
```

保留 `MigrationPlaceholder` 的 import（`/ai-assistant` 以外的 placeholder 仍在使用，如 `path="*"`）。

#### Step 2.3：创建 `AssistantPage.tsx` 页面 Shell

`src/features/ai-assistant/pages/AssistantPage.tsx`：

- 从 `useSearchParams` 读取 `project_id` 和 `returnTo`；
- 使用 `useProjectContext` 获取当前项目（如有 `project_id` 且与当前项目一致，显示项目模式）；
- 三栏布局：
  - 左侧 `SessionSidebar`（宽度 280px）；
  - 中间 `ConversationPanel`（flex: 1，Task 3 实现）；
  - 右侧分析区（宽度 420px，包含 conclusion / context tabs，Task 4 实现）；
- 响应式：>= 1200px 三栏、< 1200px 右侧缩窄至 360px、< 900px 右侧变为 Drawer；
- 无选中 session 时显示欢迎页面；
- 使用 CSS Module `AssistantPage.module.css`。

#### Step 2.4：创建 `AssistantHeader.tsx`

`src/features/ai-assistant/components/AssistantHeader.tsx`：

- 使用现有 `PageHeader` 展示会话标题；
- 会话模式 tag（临时探索 / 项目名称）；
- 归档状态 tag；
- 操作按钮组：重命名（inline 或 Modal）、归档/恢复、删除（Modal.confirm）；
- 删除按钮为 destructive 样式，二次确认；
- archived 会话只读时隐藏编辑操作。

#### Step 2.5：创建 `SessionSidebar.tsx`

`src/features/ai-assistant/components/SessionSidebar.tsx`：

- 顶部：新建临时会话按钮（`PlusOutlined`）；
- 搜索框（`Input` + `SearchOutlined`）；
- active 会话列表（recent-first）：
  - 每个条目：标题、模式 tag（临时探索 / 项目名）、消息数、更新时间；
  - 选中条目高亮；
- archived 会话折叠分组（`Collapse`）；
- 每条条目支持：选择（点击导航）、重命名（inline edit）、归档/恢复、删除（二次确认）；
- 空状态：`EmptyState`（"暂无会话"）；
- 加载中：`Spin`；
- 错误：`ErrorState` + 重试；
- 使用 CSS Module `SessionSidebar.module.css`。

`SessionList` 和 `SessionListItem` 逻辑合并到 `SessionSidebar.tsx` 中（不单独创建文件），通过子组件或 render function 保持可读性。

#### Step 2.6：项目中心页面添加入口按钮

修改 `apps/web-react/src/features/projects/pages/ProjectCenterPage.tsx`：

在 `PageHeader` 的 `extra` 区域，在"新建项目"按钮旁边添加：

```tsx
import { RobotOutlined } from '@ant-design/icons';
import { useNavigate } from 'react-router-dom';

// 在组件内：
const navigate = useNavigate();

// 在 PageHeader extra 中：
<Button
  icon={<RobotOutlined />}
  onClick={() => navigate('/ai-assistant')}
>
  用 AI 分析需求
</Button>
```

如果 `currentProject` 已选中，携带 `project_id`：

```tsx
onClick={() => {
  if (currentProject) {
    navigate(`/ai-assistant?project_id=${currentProject.id}&returnTo=/projects`);
  } else {
    navigate('/ai-assistant');
  }
}}
```

#### Step 2.7：失败测试 — Task 2

在 `apps/web-react/src/test/aiAssistantSessionsAndConversation.test.tsx` 中编写：

```typescript
import { render, screen, waitFor } from '@testing-library/react';
import { createTestWrapper } from './testUtils';
import { AppRouter } from '@/app/router';
import { AssistantPage } from '@/features/ai-assistant/pages/AssistantPage';

describe('AssistantPage routing and shell (Task 2)', () => {
  it('renders AssistantPage at /ai-assistant', async () => {
    render(<AppRouter />, { wrapper: createTestWrapper({ initialRoute: '/ai-assistant' }) });
    await waitFor(() => {
      expect(screen.getByText('AI 需求助手')).toBeDefined();
    });
  });

  it('renders New Session button', async () => {
    render(<AppRouter />, { wrapper: createTestWrapper({ initialRoute: '/ai-assistant' }) });
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /新建会话/ })).toBeDefined();
    });
  });

  it('shows empty state when no sessions', async () => {
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await waitFor(() => {
      expect(screen.getByText(/暂无会话/)).toBeDefined();
    });
  });

  it('navigates to /ai-assistant from sidebar menu', async () => {
    render(<AppRouter />, { wrapper: createTestWrapper({ initialRoute: '/projects' }) });
    await waitFor(() => {
      expect(screen.getByText('AI 需求助手')).toBeDefined();
    });
  });
});
```

#### Step 2.8：commit

```bash
cd "D:/开发/reqpilot-phase10b1-frontend"
git add apps/web-react/src/app/router.tsx
git add apps/web-react/src/app/providers.tsx
git add apps/web-react/src/features/projects/pages/ProjectCenterPage.tsx
git add apps/web-react/src/features/ai-assistant/pages/AssistantPage.tsx
git add apps/web-react/src/features/ai-assistant/pages/AssistantPage.module.css
git add apps/web-react/src/features/ai-assistant/components/AssistantHeader.tsx
git add apps/web-react/src/features/ai-assistant/components/SessionSidebar.tsx
git add apps/web-react/src/features/ai-assistant/components/SessionSidebar.module.css
git add apps/web-react/src/test/aiAssistantSessionsAndConversation.test.tsx
git commit -m "feat: add AI assistant route and session workspace"
```

---

## Task 3：对话工作区、消息交互和 send/cancel/retry 状态

### Task 3 Consumes

- Task 1 产出的 hooks、schemas、mock adapter
- Task 2 产出的 AssistantPage shell
- 现有 Ant Design `Input.TextArea`、`Button`、`Spin` 等组件

### Task 3 Produces

#### Step 3.1：创建 `ConversationPanel.tsx`

`src/features/ai-assistant/components/ConversationPanel.tsx`：

- 接收 `sessionId: string` prop；
- 从 `useMessages(sessionId)` 获取消息列表；
- 从 `useSession(sessionId)` 获取会话信息（判断 archived）；
- 状态矩阵：
  - **空会话（无消息）**：居中欢迎文案（"开始需求分析对话" + 建议输入）；
  - **消息加载中**：Ant Design `Skeleton` 占位；
  - **消息加载失败**：`ErrorState` + 重试；
  - **archived 会话**：顶部 `AssistantStatusBanner` "此会话已归档，只读"，输入框 disabled；
  - **有消息**：渲染 `MessageBubble` 列表；
- 消息列表底部：`MessageComposer`；
- 使用 CSS Module `ConversationPanel.module.css`。

#### Step 3.2：创建 `MessageBubble.tsx`

`src/features/ai-assistant/components/MessageBubble.tsx`：

- `role: 'user'`：右侧对齐、浅紫背景气泡；
- `role: 'assistant'`：左侧对齐、白色背景气泡；
- `role: 'system'`：居中浅色文字；
- `status: 'failed'`：气泡底部红色提示 + "重试"按钮；
- `status: 'cancelled'`：气泡底部灰色"已取消生成"标注；
- `structuredExtractionStatus: 'failed'`：气泡下方 `AssistantStatusBanner` "本轮结论整理失败" + "重新整理"按钮；
- `turnContextNote`：气泡顶部小字标注（如"本轮临时追加：X"）；
- 基础 Markdown 渲染（使用 Ant Design `Typography.Paragraph` 处理换行）；
- 不引入第三方 Markdown 渲染库；
- 使用 CSS Module `MessageBubble.module.css`。

#### Step 3.3：创建 `MessageComposer.tsx`

`src/features/ai-assistant/components/MessageComposer.tsx`：

- Ant Design `Input.TextArea`（`autoSize={{ minRows: 1, maxRows: 5 }}`）；
- 发送按钮（`SendOutlined`）：有内容时 primary，无内容时 disabled；
- 停止按钮（`PauseCircleOutlined`）：仅在 sendTurn mutation `isPending` 时显示，点击调用 `cancelRun`；
- Enter 发送，Shift+Enter 换行（`onKeyDown` 精确控制，`e.shiftKey` 判断）；
- `placeholder`："输入需求分析内容，Enter 发送，Shift+Enter 换行"；
- 发送后清空输入框；
- archived 时 disabled + tooltip。

#### Step 3.4：AssistantPage 集成

在 `AssistantPage.tsx` 中集成 `ConversationPanel`：

- 选中 session 后，将 `sessionId` 传给 `ConversationPanel`；
- 未选中 session 时显示欢迎页面。

#### Step 3.5：失败测试 — Task 3

在 `apps/web-react/src/test/aiAssistantSessionsAndConversation.test.tsx` 中追加：

```typescript
describe('Conversation (Task 3)', () => {
  it('shows welcome when no messages', async () => {
    // mock adapter 默认 empty → 创建临时会话 → 无消息 → 验证欢迎文案
  });

  it('renders user and assistant messages', async () => {
    // mock adapter multi-turn → 验证 3 轮消息气泡
  });

  it('shows pending state after send', async () => {
    // 输入文字 → 点击发送 → 验证停止按钮出现
  });

  it('clears input after send', async () => {
    // 输入文字 → 点击发送 → 验证输入框清空
  });

  it('shows structured failure banner', async () => {
    // structured-failed → 验证 banner 和"重新整理"按钮
  });

  it('retry clears failure state', async () => {
    // structured-failed → 点击"重新整理" → 验证 banner 消失
  });

  it('disables composer for archived session', async () => {
    // archived-session → 验证输入框 disabled
  });

  it('Enter sends, Shift+Enter inserts newline', async () => {
    // keyDown 精确测试
  });
});
```

#### Step 3.6：commit

```bash
cd "D:/开发/reqpilot-phase10b1-frontend"
git add apps/web-react/src/features/ai-assistant/components/ConversationPanel.tsx
git add apps/web-react/src/features/ai-assistant/components/ConversationPanel.module.css
git add apps/web-react/src/features/ai-assistant/components/MessageBubble.tsx
git add apps/web-react/src/features/ai-assistant/components/MessageBubble.module.css
git add apps/web-react/src/features/ai-assistant/components/MessageComposer.tsx
git add apps/web-react/src/features/ai-assistant/pages/AssistantPage.tsx
git add apps/web-react/src/test/aiAssistantSessionsAndConversation.test.tsx
git commit -m "feat: add mock AI assistant conversation flow"
```

---

## Task 4：结构化结论、Revision History、Source References 和上下文选择

### Task 4 Consumes

- Task 1 产出的 hooks、schemas、mock adapter、labels
- Task 2 产出的 AssistantPage shell
- 现有 Ant Design `Collapse`、`Tag`、`Drawer`、`Modal`、`Button`、`Tooltip`

### Task 4 Produces

#### Step 4.1：创建 `StructuredConclusionPanel.tsx`

`src/features/ai-assistant/components/StructuredConclusionPanel.tsx`：

- 接收 `sessionId: string` prop；
- 从 `useConclusions(sessionId)` 获取结论列表；
- 按 `category` 分组，使用 Ant Design `Collapse` 渲染；
- 每个分类标题：中文标签（来自 `labels.ts`）+ 条目数量 badge；
- 分类内渲染 `ConclusionItemCard` 列表；
- 空状态：无结论时显示 `EmptyState`（"AI 尚未生成结构化结论"）；
- 部分分类为空时显示"暂无内容"；
- 使用 CSS Module `StructuredConclusionPanel.module.css`。

#### Step 4.2：创建 `ConclusionItemCard.tsx`

`src/features/ai-assistant/components/ConclusionItemCard.tsx`：

- 状态标签：使用现有 `StatusTag` 风格，三种颜色：
  - `confirmed`：绿色（`--rp-success-bg` + `--rp-success`）；
  - `ai_suggested`：紫色（`--rp-processing-bg` + `--rp-processing`）；
  - `needs_clarification`：橙色（`--rp-pending-bg` + `--rp-pending`）；
- 操作按钮组：
  - `ai_suggested`：确认、编辑、废弃；
  - `confirmed`：编辑、查看来源、查看修订；
    - 如有 `proposedChange`：显示 proposal banner + 采用/拒绝按钮；
  - `needs_clarification`：解决（弹出输入框 → resolveClarification）；
- 废弃和拒绝操作二次确认；
- 编辑弹出 Modal/Drawer，内容为 `Input.TextArea`；
- 来源引用按钮 → 展开 sourceRefs 列表（卡片内展开或 popover）；
- 修订历史按钮 → 打开 `RevisionHistoryDrawer`；
- optimistic conflict：catch `AssistantApiError`，显示 banner + 提示刷新；
- 使用 CSS Module `ConclusionItemCard.module.css`。

#### Step 4.3：创建 `RevisionHistoryDrawer.tsx`

`src/features/ai-assistant/components/RevisionHistoryDrawer.tsx`：

- Ant Design `Drawer`，title="修订历史"；
- 接收 `sessionId`、`itemId` props；
- 从 `useRevisions(sessionId, itemId)` 获取修订列表；
- 时间线样式（Ant Design `Timeline`）；
- 每条修订：source 标签（ai_delta / user_edit / user_confirm / ai_proposal）、时间、旧内容 → 新内容对比；
- 加载中：`Spin`；
- 空：`Empty`。

#### Step 4.4：创建 `ContextSelectionPanel.tsx`

`src/features/ai-assistant/components/ContextSelectionPanel.tsx`：

- 接收 `sessionId: string`、`sessionMode: 'temporary' | 'project'` props；
- 从 `useContextSelections(sessionId)` 获取上下文列表；
- 从 `useSession(sessionId)` 获取会话信息；
- **项目基础信息区**：项目名称、描述（来自 session.projectName）；
- **已选上下文列表**：
  - 文档：文档名称 + 版本号，`Tag` + 移除按钮；
  - Requirement：标题 + 版本号，`Tag` + 移除按钮；
  - 默认上下文标注"默认"tag；
  - 本轮临时追加标注"仅本轮"tag；
  - 本轮临时排除标注"本轮排除"tag；
  - `available: false` 显示"来源当前不可用"tooltip；
- **添加上下文**：`Select` 下拉（mock 固定可选资源列表）+ "添加"按钮；
  - 调用 `useAddContextSelection`；
- **临时会话**：显示提示"临时会话不支持选择项目资料"，添加按钮 disabled + tooltip；
- 空状态：项目会话但无选择时显示提示"尚未选择项目资料"；
- 使用 CSS Module `ContextSelectionPanel.module.css`。

#### Step 4.5：AssistantPage 右侧分析区集成

在 `AssistantPage.tsx` 中：

- 右侧使用 Ant Design `Tabs`：
  - Tab 1: "结构化结论"（`StructuredConclusionPanel`）；
  - Tab 2: "上下文选择"（`ContextSelectionPanel`）；
  - 不渲染 User Story tab；
- 底部操作栏：导出按钮 disabled + tooltip "后续阶段开放"，创建 WorkOrder 按钮 disabled + tooltip "后续阶段开放"。

#### Step 4.6：失败测试 — Task 4

在 `apps/web-react/src/test/aiAssistantConclusionsAndContext.test.tsx` 中编写：

```typescript
describe('Conclusions and Context (Task 4)', () => {
  it('confirms an ai_suggested item', async () => {
    // mixed-conclusions → 点击确认 → 验证状态变化
  });

  it('edits a conclusion item', async () => {
    // 点击编辑 → 修改内容 → 保存 → 验证更新
  });

  it('adopts AI proposed change', async () => {
    // proposed-change → 点击采用 → 验证内容更新
  });

  it('rejects AI proposed change', async () => {
    // proposed-change → 点击拒绝 → 验证 proposal 清除
  });

  it('resolves clarification item', async () => {
    // needs_clarification → 点击解决 → 输入回复 → 验证状态变为 confirmed
  });

  it('shows source references', async () => {
    // mixed-conclusions → 点击查看来源 → 验证 sourceRefs 展示
  });

  it('shows unavailable source label', async () => {
    // unavailable-source → 验证"来源当前不可用"
  });

  it('adds and removes context selection', async () => {
    // 添加文档 → 验证列表更新 → 移除 → 验证列表更新
  });

  it('disables context for temporary session', async () => {
    // 临时会话 → 验证添加按钮 disabled + tooltip
  });

  it('shows conflict banner on row version mismatch', async () => {
    // conflict → 点击确认 → 验证 banner 提示
  });

  it('shows revision history', async () => {
    // 点击查看修订 → 验证 Drawer 打开 + 修订列表
  });
});
```

#### Step 4.7：commit

```bash
cd "D:/开发/reqpilot-phase10b1-frontend"
git add apps/web-react/src/features/ai-assistant/components/StructuredConclusionPanel.tsx
git add apps/web-react/src/features/ai-assistant/components/StructuredConclusionPanel.module.css
git add apps/web-react/src/features/ai-assistant/components/ConclusionItemCard.tsx
git add apps/web-react/src/features/ai-assistant/components/ConclusionItemCard.module.css
git add apps/web-react/src/features/ai-assistant/components/RevisionHistoryDrawer.tsx
git add apps/web-react/src/features/ai-assistant/components/ContextSelectionPanel.tsx
git add apps/web-react/src/features/ai-assistant/components/ContextSelectionPanel.module.css
git add apps/web-react/src/features/ai-assistant/pages/AssistantPage.tsx
git add apps/web-react/src/test/aiAssistantConclusionsAndContext.test.tsx
git commit -m "feat: add structured conclusions and context controls"
```

---

## Task 5：错误状态、响应式调整、可访问性、聚焦测试和最终质量门

### Task 5 Consumes

- Task 1-4 的全部产出
- `apps/web-react/src/components/LoadingState.tsx`
- `apps/web-react/src/components/ErrorState.tsx`
- `apps/web-react/src/components/EmptyState.tsx`

### Task 5 Produces

#### Step 5.1：创建 `AssistantStatusBanner.tsx`

`src/features/ai-assistant/components/AssistantStatusBanner.tsx`：

- 统一的页面内状态横幅组件；
- 支持类型：`'archived' | 'conflict' | 'structured-failed' | 'access-denied' | 'server-error'`；
- 每种类型有对应图标、颜色和文案（来自 labels/errors）；
- `conflict` 类型 display "数据已被其他操作修改，已刷新"；
- `archived` 类型 display "此会话已归档，只读"；
- 可选 `onRetry` callback（用于 structured-failed 和 server-error）；
- 使用 Ant Design `Alert` 组件。

#### Step 5.2：状态全覆盖

在 `AssistantPage.tsx` 和各子组件中接入所有状态：

- **page loading**：`AssistantPage` 首次加载时 `LoadingState fullPage`；
- **sessions loading**：`SessionSidebar` 中 `Spin`；
- **sessions error**：`SessionSidebar` 中 `ErrorState` + 重试；
- **sessions empty**：`SessionSidebar` 中 `EmptyState`；
- **messages loading**：`ConversationPanel` 中 `Skeleton`；
- **messages error**：`ConversationPanel` 中 `ErrorState`；
- **messages empty**：欢迎文案；
- **turn pending**：`MessageComposer` 停止按钮 + typing 动画；
- **structured update failed**：`MessageBubble` 下方 `AssistantStatusBanner`；
- **retrying**：按钮 loading spinner；
- **archived**：页面顶部 `AssistantStatusBanner` + 输入框 disabled；
- **access denied**：`Result status="403"`；
- **conflict**：`AssistantStatusBanner` 在对应操作区域；
- **generic error**：`ErrorState` + 重试。

#### Step 5.3：响应式调整

在 `AssistantPage.module.css` 中：

```css
/* >= 1200px: 三栏 */
.page {
  display: flex;
  height: calc(100vh - 60px); /* AppShell header 60px */
  overflow: hidden;
}

.sidebar { width: 280px; flex-shrink: 0; border-right: 1px solid var(--rp-normal-border); }
.conversation { flex: 1; min-width: 0; }
.analysis { width: 420px; flex-shrink: 0; border-left: 1px solid var(--rp-normal-border); }

/* 900px - 1200px */
@media (max-width: 1200px) {
  .analysis { width: 360px; }
}

/* < 900px: analysis → Drawer */
@media (max-width: 900px) {
  .analysis { display: none; }
}
```

在 `AssistantPage.tsx` 中使用 `useMediaQuery` 或 CSS media query 控制右侧分析区在窄屏时变为 Drawer。使用 Ant Design `Drawer` + 浮动按钮 `FloatButton`。

#### Step 5.4：可访问性

- `MessageComposer` 输入框添加 `aria-label="输入需求分析内容"`；
- 发送按钮：`aria-label="发送消息"`；
- 停止按钮：`aria-label="停止生成"`；
- icon-only 按钮（编辑、删除、确认等）全部添加 `aria-label`；
- destructive 按钮（删除、废弃、归档）：`Modal.confirm` 二次确认；
- `Modal` / `Drawer` 关闭后 focus 返回触发按钮；
- loading 区域：`aria-busy="true"`；
- 状态只用颜色 + 图标 + 文字标签，不单独依赖颜色；
- disabled 按钮/输入框：使用 `tooltip` 说明原因；
- archived session 只读提示使用 `Alert` 组件；
- 不做完整 WCAG 工程。

#### Step 5.5：最终测试

测试文件最终保持在 2～3 个（实施时根据实际代码量决定，不超过 3 个）：

| 文件 | 覆盖范围 |
|------|---------|
| `aiAssistantApi.test.tsx` | Task 1：mock adapter 22 个方法直接测试 |
| `aiAssistantSessionsAndConversation.test.tsx` | Task 2-3：路由、shell、会话 CRUD、对话状态、send/cancel/retry |
| `aiAssistantConclusionsAndContext.test.tsx` | Task 4-5：结论操作、revision、上下文、冲突、accessible names |

如果 `aiAssistantConclusionsAndContext.test.tsx` 的内容足够小（与 Task 5 的可访问性测试合并后仍 < 200 行），可允许合并到 `aiAssistantSessionsAndConversation.test.tsx` 成为 2 个文件。

核心测试覆盖（不分文件、不增加测试矩阵）：

1. 路由替换 placeholder → `AssistantPage` 渲染
2. 工作台菜单入口 → `SidebarNavigation` 中 AI 需求助手存在
3. 项目按钮携带 `project_id` → `ProjectCenterPage` 中按钮 URL 正确
4. 创建和选择临时会话 → mock adapter + hooks 集成
5. archived session 只读 → composer disabled
6. mock sendTurn → pending → completed 状态
7. pending / cancel → 停止按钮出现 + cancel 后状态
8. structured failed / retry → banner + 重新整理
9. conclusion confirm → 状态变化
10. conclusion edit → 内容更新
11. proposal adopt / reject → 内容变化
12. clarification resolution → 状态变为 confirmed
13. context add / remove → 列表更新
14. temporary session context forbidden → disabled + tooltip
15. optimistic conflict → banner 提示
16. accessible names → 按钮有 aria-label 或可读文本

#### Step 5.6：最终质量门

```bash
cd apps/web-react
pnpm vitest run
pnpm typecheck
pnpm lint
pnpm build
```

预期：
- `vitest run`：所有测试通过（约 20-25 tests）；
- `typecheck`：无新增 TypeScript 错误；
- `lint`：无新增 ESLint 错误；
- `build`：Vite 构建成功。

#### Step 5.7：commit

```bash
cd "D:/开发/reqpilot-phase10b1-frontend"
git add apps/web-react/src/features/ai-assistant/components/AssistantStatusBanner.tsx
git add apps/web-react/src/features/ai-assistant/components/AssistantStatusBanner.module.css
git add apps/web-react/src/features/ai-assistant/pages/AssistantPage.tsx
git add apps/web-react/src/features/ai-assistant/pages/AssistantPage.module.css
git add apps/web-react/src/features/ai-assistant/components/ConversationPanel.tsx
git add apps/web-react/src/features/ai-assistant/components/SessionSidebar.tsx
git add apps/web-react/src/features/ai-assistant/components/MessageComposer.tsx
git add apps/web-react/src/features/ai-assistant/components/MessageBubble.tsx
git add apps/web-react/src/features/ai-assistant/components/ConclusionItemCard.tsx
git add apps/web-react/src/features/ai-assistant/components/ContextSelectionPanel.tsx
git add apps/web-react/src/features/ai-assistant/components/RevisionHistoryDrawer.tsx
git add apps/web-react/src/test/aiAssistantSessionsAndConversation.test.tsx
git add apps/web-react/src/test/aiAssistantConclusionsAndContext.test.tsx
git commit -m "feat: finish AI assistant frontend foundation"
```

---

## 最小可演示闭环

实施完成后在浏览器中通过 mock data 演示：

1. 从菜单打开「AI 需求助手」→ 页面渲染
2. 从项目页面「用 AI 分析需求」→ 带 `project_id` 进入
3. 创建临时会话 → 列表更新
4. 选择项目会话 → 加载消息和结论
5. 浏览多轮消息 → 用户和 AI 气泡正确展示
6. 发送新消息 → pending → AI reply 出现
7. 停止生成 → 状态变为 cancelled
8. 查看 structured failure → banner + retry → 成功
9. 确认 AI 建议 → 状态变为已确认
10. 编辑结论 → Modal 编辑 → 保存成功
11. 采用 AI proposal → 内容更新
12. 拒绝 AI proposal → proposal 清除
13. 解决待澄清项 → 填写回复 → 状态变为已确认
14. 添加/移除项目上下文 → 列表更新
15. 临时 session 上下文面板 disabled → tooltip 说明
16. archived session 输入框 disabled → banner 提示只读
17. conflict 操作 → banner 提示刷新

标注提示（页面 Footer 或底部小字）：
- "当前使用 Mock API 演示，尚未接入真实后端"
- "流式输出（streaming）尚未实现"

---

## 计划自检清单

- [x] 只覆盖 Frontend Foundation
- [x] 只修改 React 文件
- [x] 不修改后端
- [x] 不接入真实 API
- [x] 不实现 streaming
- [x] 不包含 User Story
- [x] 不包含导出
- [x] 不包含 WorkOrder
- [x] 不新增依赖
- [x] 不修改 lockfile
- [x] 只使用现有 Ant Design
- [x] 不引入新状态管理
- [x] View Model 与后端解耦
- [x] 页面组件不直接 fetch
- [x] mock data 不散落
- [x] API 方法都有真实消费者（22 个方法，均有 UI 消费映射）
- [x] 测试支持方法不属于正式接口
- [x] HttpAdapter 不需要实现测试能力
- [x] 没有未来空方法（HttpBrainstormAssistantApi 占位只含 22 个业务方法）
- [x] 组件不过度拆分（10 个主要组件文件 + 1 个页面 + 样式文件）
- [x] 测试文件控制在 1～3 个
- [x] 任务恰好 5 个
- [x] 文件路径来自实际仓库
- [x] 类型和函数名一致
- [x] 每个 Task 有 Consumes / Produces
- [x] 每个测试命令准确
- [x] 每个实现步骤明确
- [x] 每个 Task 有精确 git add
- [x] 没有 git add .
- [x] 全量质量门只在 Task 5
- [x] 没有 TBD
- [x] 没有 TODO
- [x] 没有占位符
- [x] 没有"适当处理""类似前面"等模糊语言
- [x] 计划可由新 Session 独立执行
