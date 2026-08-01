# Phase 10B1-F4 User Story AI Refinement UI 设计

## 1. 背景和目标

### 1.1 当前状态

Phase 10B1-Frontend Foundation 已完成以下 UI 能力：

- **AI 需求助手**（Chat-first）：Session 管理、Turn-based 对话、结论分析面板、Context Selection。
- **User Story Workspace**：Story 列表面板（[StoryListPanel.tsx](../../../apps/web-react/src/features/ai-assistant/components/StoryListPanel.tsx)）、详情面板（[StoryDetailPanel.tsx](../../../apps/web-react/src/features/ai-assistant/components/StoryDetailPanel.tsx)）、版本时间线（[StoryVersionTimeline.tsx](../../../apps/web-react/src/features/ai-assistant/components/StoryVersionTimeline.tsx)）、版本 diff（[StoryVersionDiff.tsx](../../../apps/web-react/src/features/ai-assistant/components/StoryVersionDiff.tsx)）、编辑抽屉（[StoryEditDrawer.tsx](../../../apps/web-react/src/features/ai-assistant/components/StoryEditDrawer.tsx)）、确认/废弃/adopt 操作。
- **Work Order**：F3 已实现从已确认 Story 创建 WorkOrder。

Phase 10B1-F3 的 API 接口设计遵守以下原则（F4 延续）：
- 新增独立 API Adapter 接口，不扩展已有接口。
- Mock 与 HTTP Adapter 分别实现，通过 `VITE_API_MODE` 切换。
- 所有 View 类型使用 Zod schema 校验。

当前缺失的能力是：**用户对单条 User Story 发起 AI 优化，创建新版本，预览变更，并显式决定是否采用**。这就是 Phase 10B1-F4 的范围。

### 1.2 后端已实现能力

Phase 10B1-C 提供以下能力（从只读目录 `D:/开发/reqpilot-phase10b1` 实际代码确认）：

| 端点 | 方法 | 说明 |
|------|------|------|
| `/brainstorm/sessions/{session_id}/stories/{story_id}/refine` | POST | AI 优化（调用 `user_story_refinement` Skill） |
| `/brainstorm/sessions/{session_id}/stories/{story_id}/versions` | GET | 版本列表 |
| `/brainstorm/sessions/{session_id}/stories/{story_id}/versions/compare` | GET | 版本对比 |

### 1.3 设计目标

1. 在 Story 详情面板的「内容」Tab 操作区增加「AI 优化」入口。
2. 打开 Modal，用户输入自由文本「优化要求」并提交。
3. 调用后端 refinement endpoint，创建新的不可变 Story Version。
4. 自动切换到新版本，复用现有 `StoryVersionDiff` 展示版本差异。
5. 用户后续显式 Adopt，不自动 Adopt。
6. 完整覆盖资格检查、错误处理、并发保护、Mock 模式和幂等约束。

### 1.4 明确非目标

| 非目标 | 说明 |
|--------|------|
| regenerate all / selected | 整个 Story 重新生成，不在 F4 范围 |
| split / merge | 拆分和合并 Story，不在 F4 范围 |
| manual create | 手动创建 Story，不在 F4 范围 |
| 批量 AI 优化 | 仅支持单条，不支持多选 |
| 预设优化指令 | 用户必须自行输入，不提供模板下拉 |
| 自动 Adopt | 新版本必须由用户显式 Adopt |
| 自动改变 Story status | 优化不改变 Story 确认状态 |
| 后端修改 | F4 仅做前端设计和后续实施 |
| 新依赖 | 不引入新 npm 包 |
| WorkOrder 修改 | 不修改任何 WorkOrder 相关代码 |
| 修复 F3-001 | 继续登记为已知问题（见第 11 节） |

---

## 2. 后端 API 确认

以下信息从只读目录 `D:/开发/reqpilot-phase10b1` 实际代码确认，未经猜测。

### 2.1 Refinement Endpoint

```
POST /brainstorm/sessions/{session_id}/stories/{story_id}/refine
```

Status：**201 Created** on success。

**来源文件：** [apps/api/routers/user_stories.py](../../../D:/开发/reqpilot-phase10b1/apps/api/routers/user_stories.py) 行 301–337。

#### Request Body（`StoryRefineRequest`）

来源：[apps/api/schemas/brainstorm.py](../../../D:/开发/reqpilot-phase10b1/apps/api/schemas/brainstorm.py) 行 304–310。

```json
{
  "operation": "rewrite",
  "request_id": "uuid",
  "generation_intent_id": "uuid",
  "user_instruction": "请把验收标准写得更具体，补充边界条件",
  "related_story_ids": []
}
```

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| `operation` | `str` | 必填 | 后端 Skill 定义的合法值：`rewrite`、`supplement`、`change_role`、`improve_ac`、`split`、`merge`、`adjust`。F4 前端固定为 `"rewrite"` |
| `request_id` | `UUID` | 必填 | 每次调用生成新 UUID，用于幂等追踪 |
| `generation_intent_id` | `UUID` | 必填 | 生成意图 ID，每次调用生成新 UUID |
| `user_instruction` | `str` | 可选（默认 `""`） | 用户的自由文本优化要求 |
| `related_story_ids` | `list[UUID]` | 可选（默认 `[]`） | 关联 Story ID，F4 传空列表 |

#### Response Body（`StoryRefinementRead`）

来源：[apps/api/schemas/brainstorm.py](../../../D:/开发/reqpilot-phase10b1/apps/api/schemas/brainstorm.py) 行 367–374。

```json
{
  "skill_run_id": "uuid",
  "operation": "rewrite",
  "new_version": null,
  "new_stories": [],
  "change_summary": "",
  "warnings": []
}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| `skill_run_id` | `UUID` | Skill 执行记录 ID |
| `operation` | `str` | 回显请求的 operation |
| `new_version` | `StoryVersionRead \| null` | **当前后端实现：始终为 `null`**（路由处理器未映射服务层返回的 `new_version_id` 为完整版本对象） |
| `new_stories` | `list[UserStoryRead]` | **当前后端实现：始终为 `[]`**（split/merge 才会填充） |
| `change_summary` | `str` | **当前后端实现：始终为 `""`**（路由处理器未从服务层传播） |
| `warnings` | `list[str]` | 模型输出的警告信息 |

**关键确认：**

1. `new_version` 在当前后端路由处理器中为 `None`（行 332-337：`StoryRefinementRead(...)` 未将 `new_version` 赋值为实际版本对象）。因为 F4 不做后端修改，前端在成功后必须通过 `GET /sessions/{session_id}/stories/{story_id}/versions` 刷新版本列表，从中定位新版本。
2. `operation` 对 F4 单条 Story 优化固定为 `"rewrite"`。
3. `related_story_ids` 对 F4 传空列表。
4. 后端 **不提供幂等 key 机制**：`request_id` 仅作为 Skill 执行记录的追踪字段，不用于幂等去重。前端不得依赖后端去重，只能在 UI 层面防止重复提交。

#### Error Responses

来源行 322–331。

| HTTP Status | 异常类 | 触发条件 | 前端错误码 |
|-------------|--------|----------|-----------|
| 404 | `StoryNotFoundError` | Story 或 Session 不存在 | `STORY_NOT_FOUND` |
| 409 | `StoryDiscardedError` | Story 已废弃 | `STORY_DISCARDED` |
| 422 | `StoryRefinementOutputInvalidError` | Skill 执行失败或输出校验失败 | `REFINEMENT_OUTPUT_INVALID` |
| 422 | `StorySplitInvalidError` | split 操作未产生 ≥2 个 Story（F4 不会触发） | `REFINEMENT_OUTPUT_INVALID` |
| 422 | `StoryMergeRequiresMultipleStoriesError` | merge 缺少多个 Story（F4 不会触发） | `REFINEMENT_OUTPUT_INVALID` |
| 500 | 未捕获异常 | 模型调用失败、DB 写入失败等 | `REFINEMENT_FAILED`（前端映射） |

后端未定义 `request_id` 幂等机制：重复提交会创建多个独立版本。前端必须通过 UI 锁防止双击重复创建。

### 2.2 Skill 调用方式

来源：[src/reqpilot/ai/skills/definitions.py](../../../D:/开发/reqpilot-phase10b1/src/reqpilot/ai/skills/definitions.py) 行 61–69。

- Skill 名称：`user_story_refinement`（版本 `1.0.0`）
- 模型角色：`ModelRole.STANDARD`
- 输入 Schema：`StoryRefinementInput`（Pydantic）
- 输出 Schema：`StoryRefinementOutput`（Pydantic）
- 超时：90 秒

来源：[src/reqpilot/application/services/story_refinement_service.py](../../../D:/开发/reqpilot-phase10b1/src/reqpilot/application/services/story_refinement_service.py) 行 48–160。

服务层 `refine()` 流程：
1. 校验 Story 存在且未废弃（否则抛出 `StoryNotFoundError` / `StoryDiscardedError`）
2. 加载 adopted version summary（若存在）作为基础版本参考
3. 加载关联 Story summaries 和当前 conclusions
4. 构造 `StoryRefinementInput`，调用 `SkillExecutor.execute()`
5. 校验输出类型为 `StoryRefinementOutput`
6. 对单条修改（`new_candidate_version` not None）：创建新 `UserStoryVersion`（`change_source=AI_REFINEMENT`）、创建 source refs、commit
7. 返回 `{"refined_stories": [story_id], "new_version_id": version.id, "warnings": [...]}`

### 2.3 Version 对比端点（复用）

```
GET /brainstorm/sessions/{session_id}/stories/{story_id}/versions/compare?version_a={vA}&version_b={vB}
```

来源：[apps/api/routers/user_stories.py](../../../D:/开发/reqpilot-phase10b1/apps/api/routers/user_stories.py) 行 406–431。

此端点已在 F1 中由 `HttpUserStoryAssistantApi.compareStoryVersions()` 和 `MockUserStoryAssistantApiImpl.compareStoryVersions()` 实现，F4 直接复用，不需新增。

### 2.4 基础 Version ID 并发字段

`StoryRefinementService.refine()` 在第一个 UoW 中加载 Story 和 adopted version，但未在第二个 UoW（持久化）中对 Story `row_version` 做 CAS 校验。当前实现无乐观锁保护——这意味着两次并发 refine 各自成功创建独立版本，不会 409。

F4 前端不依赖后端并发保护：通过 UI 提交锁（`submitting` flag）和 Modal 打开时固定 `baseVersionId` 防止并发。

---

## 3. 用户流程

```
用户在 Story 详情页
  │
  ├─ 查看 Story #N 的「内容」Tab
  │    │
  │    ├─ 看到 "AI 优化" 按钮
  │    │    ├─ 可用：Story 状态为 draft 或 confirmed，有可用版本
  │    │    └─ 禁用：Story 已废弃 / 无版本 / Session 不存在
  │    │         → Tooltip 显示阻断原因
  │    │
  │    └─ 点击按钮 → 打开 StoryRefineModal
  │         │
  │         ├─ 展示：Story 编号、标题、当前基础版本号
  │         ├─ 展示：多行输入框（必填），placeholder 提示
  │         ├─ 展示：Info alert "AI 将创建新版本，不会覆盖或自动采用"
  │         │
  │         ├─ 用户输入优化要求 → 点击「提交优化」
  │         │    │
  │         │    ├─ 输入验证失败（空白/仅空格）
  │         │    │    → 表单内 inline error "请输入优化要求"
  │         │    │
  │         │    └─ 验证通过
  │         │         │
  │         │         ├─ 锁定 baseVersionId（当前查看版本）
  │         │         ├─ 按钮 disabled + loading
  │         │         ├─ 调用 POST /refine
  │         │         │
  │         │         ├─ 201 成功
  │         │         │    ├─ 关闭 Modal
  │         │         │    ├─ 刷新版本列表（GET /versions）
  │         │         │    ├─ 定位新版本（最高 versionNumber）
  │         │         │    ├─ 自动选中新版本
  │         │         │    └─ 打开 StoryVersionDiff（base vs 新版本）
  │         │         │
  │         │         ├─ 404 / 409 / 422
  │         │         │    → Modal 内 inline error，保留输入，不关闭 Modal
  │         │         │
  │         │         ├─ 500 / 网络错误
  │         │         │    → Modal 内 inline error "服务异常，请稍后重试"，保留输入
  │         │         │
  │         │         └─ 模型输出校验失败（422 子类）
  │         │              → Modal 内 inline error "AI 输出不符合预期，请更换描述后重试"
  │         │
  │         └─ 用户可随时点击「取消」或 X 关闭 Modal（确认丢弃输入）
  │
  └─ 用户在版本 Tab 看到新版本 v{N+1}（changeSource: ai_refinement）
       │
       ├─ 点「与当前版本比较」→ 看到 Diff
       └─ 点「采用此版本」→ Adopt（走已有流程，F4 不修改）
```

---

## 4. 页面与组件结构

### 4.1 新增组件

```
apps/web-react/src/features/ai-assistant/
├── api/
│   ├── refinement-interface.ts    # UserStoryRefinementApi 接口定义
│   ├── refinement-mock.ts         # MockUserStoryRefinementApiImpl
│   ├── refinement-http.ts         # HttpUserStoryRefinementApi
│   └── refinement-errors.ts       # RefinementApiError（如需要独立错误码）
├── components/
│   └── StoryRefineModal.tsx       # AI 优化 Modal
├── refinement-hooks.ts            # useRefineStory mutation hook
└── refinement-context.tsx         # RefinementApiProvider + Context
```

### 4.2 修改组件

| 文件 | 修改内容 |
|------|----------|
| [StoryDetailPanel.tsx](../../../apps/web-react/src/features/ai-assistant/components/StoryDetailPanel.tsx) | 在「内容」Tab 操作区增加「AI 优化」按钮（`EditOutlined` 或 `RobotOutlined`）；管理 `refineModalOpen` 和新版本选中状态 |
| [story-labels.ts](../../../apps/web-react/src/features/ai-assistant/story-labels.ts) | 新增 `refinement` label 组（可选，用于提示文案） |
| [story-schemas.ts](../../../apps/web-react/src/features/ai-assistant/story-schemas.ts) | 新增 `refinementErrorCodeSchema` 和 `refinementResultViewSchema`（如需要） |

### 4.3 StoryRefineModal Props

```ts
interface StoryRefineModalProps {
  open: boolean;
  storyId: string;
  storyNumber: number;
  storyTitle: string;
  /** 当前查看的版本号（用于展示） */
  baseVersionNumber: number;
  /** 当前查看的版本 ID（锁定为基础版本） */
  baseVersionId: string;
  onClose: () => void;
  /** 成功后回调：传递新版本 ID，由父组件切换并打开 Diff */
  onSuccess: (newVersionId: string) => void;
}
```

### 4.4 StoryDetailPanel 集成

在「内容」Tab 操作区（现有「编辑并创建新版本」按钮旁）增加 AI 优化按钮：

```tsx
// 在 actions 区域增加
<Button
  icon={<RobotOutlined />}
  onClick={() => setRefineModalOpen(true)}
  disabled={refineDisabled}
  title={refineDisabledReason}
>
  AI 优化
</Button>
```

资格判断逻辑：

```ts
const isDiscarded = story.status === 'discarded';
const hasCurrentVersion = currentVersion != null; // 当前查看的版本
const refineDisabled = isDiscarded || !hasCurrentVersion;
const refineDisabledReason =
  isDiscarded ? '已废弃的 Story 不支持优化'
  : !hasCurrentVersion ? '无可用版本'
  : undefined;
```

关于「当前查看的版本」：F4 初始版本中，当前查看版本即为当前 adopted version。如果用户从版本时间线中选择了非 adopted 版本查看（未来功能），则以用户当前查看版本为基础。F4 中 `baseVersionId` = `story.adoptedVersionId` 对应的版本。

成功后行为：

```ts
const handleRefineSuccess = (newVersionId: string) => {
  // 1. 刷新版本列表（React Query invalidation）
  // 2. 关闭 Modal
  setRefineModalOpen(false);
  // 3. 切换到版本 Tab
  setActiveTab('versions');
  // 4. 在版本列表中定位新版本，打开 Diff
  setDiffVersions({
    leftId: baseVersionId,
    rightId: newVersionId,
    leftLabel: `v${baseVersionNumber} (优化前)`,
    rightLabel: `v{newVersionNumber} (AI 优化)`,
  });
  setDiffOpen(true);
};
```

---

## 5. API Adapter 边界

### 5.1 `UserStoryRefinementApi` 接口

新建独立接口文件 [refinement-interface.ts](../../../apps/web-react/src/features/ai-assistant/api/refinement-interface.ts)，不扩展以下已有接口：

- `BrainstormAssistantApi`
- `UserStoryAssistantApi`
- `UserStoryExportApi`
- `WorkOrderGroupingApi`

```ts
/** User Story AI Refinement API —— Phase 10B1-F4 */
export interface UserStoryRefinementApi {
  /**
   * 对指定 Story 调用 AI 优化。
   * @returns 优化结果（包含新版本 ID，若后端未返回则需后续刷新版本列表获取）
   */
  refineStory(
    storyId: string,
    data: StoryRefineInput,
  ): Promise<StoryRefinementResultView>;
}

export interface StoryRefineInput {
  /** F4 固定为 "rewrite" */
  operation: string;
  /** 每调用生成新 UUID */
  requestId: string;
  /** 每调用生成新 UUID */
  generationIntentId: string;
  /** 用户自由文本，trim 后不能为空 */
  userInstruction: string;
  /** F4 传 [] */
  relatedStoryIds: string[];
}

export interface StoryRefinementResultView {
  skillRunId: string;
  operation: string;
  /** 新版本（后端暂不返回，标记为 optional） */
  newVersion?: unknown;
  /** 新 Story 列表（split/merge 用，F4 不关注） */
  newStories: unknown[];
  changeSummary: string;
  warnings: string[];
}
```

### 5.2 HTTP Adapter（[refinement-http.ts](../../../apps/web-react/src/features/ai-assistant/api/refinement-http.ts)）

```ts
export class HttpUserStoryRefinementApi implements UserStoryRefinementApi {
  private basePath = '/brainstorm';
  private _sessionIdGetter: (() => string) | null = null;

  setSessionIdGetter(getter: () => string): void { ... }

  async refineStory(
    storyId: string,
    data: StoryRefineInput,
  ): Promise<StoryRefinementResultView> {
    const sessionId = this.activeSessionId();
    const path = `${this.basePath}/sessions/${sessionId}/stories/${storyId}/refine`;
    const body = {
      operation: data.operation,
      request_id: data.requestId,
      generation_intent_id: data.generationIntentId,
      user_instruction: data.userInstruction,
      related_story_ids: data.relatedStoryIds,
    };
    try {
      const raw = await apiClient.post<unknown>(path, body);
      return mapRefinementResult(raw as Record<string, unknown>);
    } catch (e) {
      handleRefinementError(e);
    }
  }
}
```

错误映射（`mapRefinementHttpError`）：

| HTTP Status | detail 包含 | 前端错误码 |
|-------------|-------------|-----------|
| 404 | `story` | `STORY_NOT_FOUND` |
| 404 | `session` | `SESSION_NOT_FOUND` |
| 404 | `version` | `VERSION_NOT_FOUND` |
| 409 | `discarded` | `STORY_DISCARDED` |
| 422 | `output` / `invalid` | `REFINEMENT_OUTPUT_INVALID` |
| 422 | `split` / `merge` | `REFINEMENT_OUTPUT_INVALID` |
| 500 | — | `REFINEMENT_FAILED` |
| Network timeout | — | `NETWORK_ERROR` |

### 5.3 Mock Adapter（[refinement-mock.ts](../../../apps/web-react/src/features/ai-assistant/api/refinement-mock.ts)）

5 个确定性 Mock Scenario：

| Scenario | 触发条件 | 行为 |
|----------|----------|------|
| `success` | 默认 | 150ms 后返回成功，内存在版本列表追加新版本 v{N+1} |
| `version-conflict` | state 标记 | 抛出 `STORY_DISCARDED` 错误 |
| `discarded` | story status=discarded | 抛出 `STORY_DISCARDED` 错误 |
| `validation-error` | 空 instruction | 抛出 `REFINEMENT_OUTPUT_INVALID` 错误 |
| `network-error` | state 标记 | 模拟网络断开，`ConnectionError` |

Mock 状态管理：

```ts
interface RefinementMockState {
  /** 按 storyId 存储版本列表（与 story-mock 共享引用时需协调） */
  versions: Map<string, UserStoryVersionView[]>;
  versionDetails: Map<string, UserStoryVersionView>;
  scenarios: Set<string>; // 'conflict', 'network-error'
}
```

Mock 成功时：
1. 创建新版本（versionNumber = 现有最高 + 1, changeSource = `ai_refinement`）
2. 追加到版本列表
3. 返回 `StoryRefinementResultView`

### 5.4 Context Provider（[refinement-context.tsx](../../../apps/web-react/src/features/ai-assistant/refinement-context.tsx)）

跟随 [story-context.tsx](../../../apps/web-react/src/features/ai-assistant/story-context.tsx) 模式：

```tsx
const RefinementApiContext = createContext<UserStoryRefinementApi | null>(null);

export function RefinementApiProvider({ children }: { children: ReactNode }) {
  // 从 StorySessionContext 读取 session getter
  // 创建 HttpUserStoryRefinementApi 或 MockUserStoryRefinementApiImpl
  // 注入 sessionIdGetter
  // 通过 Context 向下提供
}

export function useRefinementApi(): UserStoryRefinementApi {
  // 从 Context 读取
}
```

### 5.5 React Query Hook（[refinement-hooks.ts](../../../apps/web-react/src/features/ai-assistant/refinement-hooks.ts)）

```ts
export function useRefineStory() {
  const api = useRefinementApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      storyId,
      data,
    }: {
      storyId: string;
      data: StoryRefineInput;
    }) => api.refineStory(storyId, data),
    onSuccess: (_data, { storyId }) => {
      qc.invalidateQueries({ queryKey: versionsKey(storyId) });
      qc.invalidateQueries({ queryKey: storyKey(storyId) });
    },
  });
}
```

---

## 6. 状态机与数据流

### 6.1 Modal 状态机

```
                    ┌─────────┐
                    │  CLOSED │
                    └────┬────┘
                         │ open=true
                         ▼
                    ┌─────────┐
                    │  IDLE   │ (锁定 baseVersionId, 清空输入)
                    └────┬────┘
                         │ 用户输入 → 输入验证
                         │  ┌─── validation error ──→ IDLE (inline error)
                         │  │   用户修改输入 → 清除 error
                         │  └─── validation pass ──→ 用户点击提交
                         ▼
                    ┌──────────┐
                    │SUBMITTING│ (按钮 disabled + loading)
                    └────┬─────┘
                         │
              ┌──────────┼──────────┐
              │          │          │
          成功 201    4xx 错误   5xx / 网络错误
              │          │          │
              ▼          ▼          ▼
         ┌────────┐ ┌────────┐ ┌────────┐
         │SUCCESS │ │ ERROR  │ │ ERROR  │
         └───┬────┘ └───┬────┘ └───┬────┘
             │           │           │
             │    保留输入+        保留输入+
             │    inline error    inline error
             │    可重试           可重试
             │           │           │
             ▼           ▼           ▼
         关闭 Modal   IDLE        IDLE
         刷新列表
         打开 Diff
```

### 6.2 版本定位流程

```
refine 成功 → 返回 201
  │
  ├─ new_version != null?
  │    ├─ YES → 直接使用 new_version.id（未来后端修复后启用）
  │    └─ NO  → 执行当前回退逻辑（见下）
  │
  └─ 回退逻辑：
       1. invalidateQueries(versionsKey(storyId))
       2. 等待 refetch 完成 → 获取所有版本
       3. 按 versionNumber 降序排列
       4. 取 versionNumber 最高且 changeSource === 'ai_refinement' 的版本
       5. 如匹配不到，取 versionNumber 最高且 id !== baseVersionId 的版本
       6. 该版本即为新版本
```

### 6.3 版本不可变规则

| 规则 | 前端保证 | 后端保证 |
|------|----------|----------|
| 新版本不可变 | 版本列表不提供编辑/删除入口；StoryEditDrawer 创建的是新 user_edit 版本，不修改 AI 优化版本 | `UserStoryVersion` 为不可变 record，`is_version_readonly()` 始终返回 `True` |
| 不覆盖原版本 | `baseVersionId` 在 Modal 打开时固定；始终传给后端作为对比基础 | Skill 基于 `selected_version_summary` 生成新版本，旧版本不修改 |
| 不自动 Adopt | 成功后不调用 `adoptStoryVersion`；用户后续在版本时间线手动 Adopt | `refine()` 不调用 `story.adopt_version()` |
| 不改变 Story status | 成功后不调用 `confirmStory` | `refine()` 不修改 `story.status` |

### 6.4 StorySelection 变化时的处理

用户可能在 Modal 打开期间切换左侧 Story 列表选中项。

**策略 A（推荐）：阻止 Modal 期间切换 Story。**
- Modal 打开时，StoryListPanel 禁用 item 点击 / 通过 overlay 阻挡。
- 用户必须先关闭 Modal 才能切换 Story。

**策略 B：允许切换但忽略过期响应。**
- 用户可切换 Story，但 Modal 提示「当前操作针对 Story #N 进行中」。
- 提交成功后不基于过期 storyId 刷新列表。

F4 选择策略 A：实现简单，用户体验清晰。Modal 打开期间 StoryListPanel 的 `pointer-events` 设为 `none` 但保留 visual，或直接在 StoryWorkspace 层通过 overlay 遮挡左侧面板。

### 6.5 并发与重复提交

| 场景 | 策略 |
|------|------|
| 双击「提交优化」 | `submitting` flag：按钮在 `SUBMITTING` 状态 `disabled + loading`，点击无效 |
| Modal 内提交未完成时关闭 | Modal `maskClosable={false}`，`destroyOnClose` 不生效直到 mutation settled；提供「取消」按钮但提交中 disabled |
| Mutation 结束后未清理 | `onSettled` 重置 submitting flag，无论成功或失败 |
| 成功后再打开 Modal | 重新固定当时的 `baseVersionId`（从 `currentVersion` 读取最新 adopted），清空输入 |
| 后端无幂等机制 | 前端不自动重放 5xx / network error；失败后用户必须手动重新点击提交（此时会生成新的 `request_id`） |
| 模型请求失败 | 前端不静默重试；展示 inline error「AI 处理失败，可更换描述后重试」 |
| 成功后版本列表未刷新 | `onSuccess` 中 invalidate 并 await refetch；若 refetch 超时或失败，展示 toast 提示「版本列表刷新失败，请手动刷新页面」 |

---

## 7. Mock / HTTP 模式

遵循既有 `VITE_API_MODE` 环境变量切换。

### 7.1 Mock Mode

- `VITE_API_MODE=mock`（或未设置）：使用 `createMockUserStoryRefinementApi()`。
- 新版本在内存中创建，`changeSource='ai_refinement'`。
- 5 个确定性 scenario（见 5.3）。
- 因为 Mock API 与 `MockUserStoryAssistantApiImpl` 共享版本状态，`listStoryVersions` 已可返回 Mock 优化版本。

### 7.2 HTTP Mode

- `VITE_API_MODE=http`：使用 `HttpUserStoryRefinementApi`。
- 需要注入 `sessionIdGetter`（从 `RefinementApiProvider` 读取 `StorySessionContext`）。
- 成功后通过 `GET /versions` 刷新版本列表。

### 7.3 Provider 注册顺序

```
StoryApiProvider
  └─ RefinementApiProvider     ← 读取 StorySessionContext
       └─ StoryWorkspace       ← useStoryApi() + useRefinementApi()
```

`RefinementApiProvider` 从 `StorySessionContext` 读取 session getter，注入到 HTTP adapter。这避免在 `refinement-context.tsx` 中重复维护 session ref。

---

## 8. 错误处理

### 8.1 错误展示策略

所有错误在 **Modal 内以 inline error 形式展示**，不仅 toast。

- **位置**：Modal body 顶部，`Alert type="error"`。
- **保留输入**：错误不重置 `userInstruction`。
- **允许重试**：错误后「提交优化」按钮恢复可用（submitting=false）。
- **5xx/network 不自动重试**：用户决定是否重试。

### 8.2 错误场景汇总

| 场景 | 错误码 | 展示文案 | 可重试？ |
|------|--------|----------|---------|
| 404 Session 不存在 | `SESSION_NOT_FOUND` | 会话不存在，请刷新页面后重试 | 否，建议关闭 |
| 404 Story 不存在 | `STORY_NOT_FOUND` | Story 不存在，可能已被删除 | 否 |
| 404 Version 不存在 | `VERSION_NOT_FOUND` | 基础版本不存在，可能已被删除 | 否 |
| 409 Story 已废弃 | `STORY_DISCARDED` | Story 已废弃，不支持优化 | 否 |
| 422 优化要求为空 | 前端校验 | 请输入优化要求 | 是（修改后） |
| 422 优化要求仅空格 | 前端校验 | 优化要求不能为空 | 是（修改后） |
| 422 AI 输出无效 | `REFINEMENT_OUTPUT_INVALID` | AI 输出不符合预期，请更换描述后重试 | 是 |
| 422 业务校验失败 | `REFINEMENT_OUTPUT_INVALID` | 操作不被允许，请确认 Story 状态 | 是（修复后） |
| 500 服务错误 | `REFINEMENT_FAILED` | 服务异常，请稍后重试 | 是 |
| 网络超时/断开 | `NETWORK_ERROR` | 网络连接异常，请检查连接后重试 | 是 |

### 8.3 错误码扩展

在 [story-schemas.ts](../../../apps/web-react/src/features/ai-assistant/story-schemas.ts) `storyErrorCodeSchema` 中新增：

```ts
'REFINEMENT_OUTPUT_INVALID',
'REFINEMENT_FAILED',
'NETWORK_ERROR',
```

在 [story-errors.ts](../../../apps/web-react/src/features/ai-assistant/api/story-errors.ts) `ERROR_MESSAGES` 中新增对应文案。

---

## 9. 最小测试范围

F4 前端实施时需覆盖以下测试：

### 9.1 单元测试（Mock Mode）

| 测试项 | 覆盖内容 |
|--------|----------|
| `MockUserStoryRefinementApiImpl` 成功 | 调用 `refineStory` → 返回结果 → 版本列表新增一条 |
| `MockUserStoryRefinementApiImpl` discarded | story status=discarded → throw `STORY_DISCARDED` |
| `MockUserStoryRefinementApiImpl` validation error | 空 instruction → throw `REFINEMENT_OUTPUT_INVALID` |
| `MockUserStoryRefinementApiImpl` network error | scenario → throw `NETWORK_ERROR` |
| `StoryRefineModal` 输入校验 | 空输入 → 显示「请输入优化要求」+ 按钮 disabled |
| `StoryRefineModal` 提交锁 | 按钮 loading 状态 → 不可二次点击 |
| `StoryDetailPanel` 入口禁用 | discarded Story → 按钮 disabled + tooltip |
| `StoryDetailPanel` 入口可用 | draft/confirmed Story → 按钮 enabled |

### 9.2 浏览器验收标准

| 验收项 | 操作 | 预期 |
|--------|------|------|
| AC-01 正常流程 | 选中 draft Story → 点击「AI 优化」→ 输入要求 → 提交 | Modal loading → 关闭 → 版本列表刷新 → 新版本可见（v{N+1}, ai_refinement）→ Diff 自动打开 |
| AC-02 禁用入口 | 选中 discarded Story | 「AI 优化」按钮 disabled，tooltip 显示原因 |
| AC-03 空输入阻断 | 打开 Modal → 不输入 → 点击提交 | 表单内 inline error「请输入优化要求」 |
| AC-04 仅空格阻断 | 输入 `"   "` → 点击提交 | 表单内 inline error「优化要求不能为空」 |
| AC-05 后端错误展示 | Mock validation-error scenario → 提交 | 不关闭 Modal → inline error 展示 → 输入保留 |
| AC-06 不自动 Adopt | 优化成功 → 查看版本 Tab | 新版本未被 Adopt（非绿色点，有「采用此版本」按钮） |
| AC-07 Story status 不变 | draft Story 优化成功 | Story 状态仍为 draft |
| AC-08 重复提交防护 | 快速双击「提交优化」 | 仅发送一次请求 |
| AC-09 Diff 展示 | 优化成功后自动打开 Diff | 左右两侧对比中可见 base 版本与新版本差异 |
| AC-10 用户取消 | 打开 Modal → 输入 → 点取消 | Modal 关闭，版本无变化 |

---

## 10. F3-001 已知问题登记

> **F3-001**：手动创建 Story 未继承 Session 的 `project_id`。
>
> **影响**：F4 无需手动创建 Story，但此问题仍然影响 `StoryManualCreateRequest` 路径。
>
> **处理**：F3 已在设计文档第 10 节登记，F4 继续登记。在 Manual Story Create 功能开放前修复。F4 不修复此问题。

---

## 11. 设计自检

| 检查项 | 状态 |
|--------|------|
| 无 TBD、TODO 或含糊占位 | ✅ 所有字段从后端实际代码确认 |
| 所有 endpoint 和 DTO 均来自后端真实代码 | ✅ 端点路径、Request、Response 均从路由处理器和 Pydantic model 实际读取 |
| 不扩大 F4 范围 | ✅ 仅覆盖单条 Story AI 优化（operation=rewrite），未涉及 split/merge/批量/regenerate |
| 不修改生产代码、测试、依赖或 lockfile | ✅ 本轮仅设计文档，不实施 |
| `new_version` 为空时的回退方案 | ✅ 通过刷新版本列表定位新版本 |
| 幂等约束清晰 | ✅ 后端无幂等机制，前端 UI 锁防止重复创建 |
| 错误全部在 Modal 内可恢复 | ✅ inline error + 保留输入 + 可重试 |
| Mock 覆盖 5 个 scenario | ✅ success, version-conflict, discarded, validation-error, network-error |
| API Adapter 独立 | ✅ `UserStoryRefinementApi` 不扩展已有接口 |
| 并发处理明确 | ✅ 固定 `baseVersionId` + 提交锁 + Modal 期间阻止切换 Story |
| Version 不可变 | ✅ 后端 `is_version_readonly()` 始终 True + 前端不提供编辑入口 |
| Session / Story 不存在 | ✅ 404 展示 + 建议关闭 |
| 版本冲突 / 409 | ✅ 展示 detail + 保留输入 |
| 模型失败 / 500 / 网络断开 | ✅ 可恢复 error + 不自动重试非幂等请求 |
