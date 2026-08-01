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

### 1.2 后端现有端点

Phase 10B1-C 提供以下端点（从只读目录 `D:/开发/reqpilot-phase10b1` 实际代码确认）：

| 端点 | 方法 | 状态 |
|------|------|------|
| `/brainstorm/sessions/{session_id}/stories/{story_id}/refine` | POST | **路由处理器不完整**（见 2.1.1） |
| `/brainstorm/sessions/{session_id}/stories/{story_id}/versions` | GET | 已实现 |
| `/brainstorm/sessions/{session_id}/stories/{story_id}/versions/compare` | GET | 已实现 |

### 1.3 设计目标

1. 在 Story 详情面板的「内容」Tab 操作区增加「AI 优化」入口。
2. 打开 Modal，用户输入自由文本「优化要求」并提交。
3. 调用 refinement endpoint，创建新的不可变 Story Version。
4. 直接使用响应中的 `new_version` 定位新版本，不依赖「刷新列表取最高 versionNumber」。
5. 复用现有 `StoryVersionDiff` 展示版本差异。
6. 用户后续显式 Adopt，不自动 Adopt。
7. 完整覆盖资格检查、错误处理、并发保护、Mock 模式和幂等约束。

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
| 新依赖 | 不引入新 npm 包 |
| WorkOrder 修改 | 不修改任何 WorkOrder 相关代码 |
| 修复 F3-001 | 继续登记为已知问题（见第 11 节） |
| 超出最小契约的后端修改 | 仅允许第 2.3 节定义的后端补充 |

---

## 2. 后端实际行为核查

以下信息从只读目录 `D:/开发/reqpilot-phase10b1` 实际代码逐项核查。

### 2.1 核查结果

#### 2.1.1 Refinement 路由处理器 — 存在缺陷

**文件**：[apps/api/routers/user_stories.py](../../../D:/开发/reqpilot-phase10b1/apps/api/routers/user_stories.py) 行 301–337。

**`refine_story()` 当前行为：**

```python
result = svc.refine(...)
# result = {"refined_stories": [story_id], "new_version_id": "uuid", "warnings": [...]}
return StoryRefinementRead(
    skill_run_id=uuid4(),
    operation=body.operation,
    change_summary=str(result.get("change_summary", "")),  # ← 键名错误，服务层返回的键是 "new_version_id"，不是 "change_summary"
    warnings=cast(list[str], result.get("warnings", [])),
)
# new_version 和 new_stories 未赋值，使用 Pydantic 默认值 None / []
```

**确认结论：**

| 问题 | 现状 |
|------|------|
| `new_version` | 始终为 `None`——路由处理器未用 `new_version_id` 查询并构建 `StoryVersionRead` |
| `change_summary` | 始终为 `""`——路由处理器从 result 读取 `change_summary`，但服务层返回的键中没有这个 key（服务层返回 `refined_stories`、`new_version_id`、`warnings`） |
| `new_stories` | 始终为 `[]`——split/merge 路径才填充，rewrite 路径不需要 |

`StoryRefinementRead` 的 Pydantic schema（[schemas/brainstorm.py](../../../D:/开发/reqpilot-phase10b1/apps/api/schemas/brainstorm.py) 行 367–374）**已正确定义了 `new_version: StoryVersionRead | None` 字段**，类型正确。问题仅在路由处理器的构造代码未赋值。

#### 2.1.2 服务层 — 确实创建并持久化版本

**文件**：[src/reqpilot/application/services/story_refinement_service.py](../../../D:/开发/reqpilot-phase10b1/src/reqpilot/application/services/story_refinement_service.py) 行 48–160。

`refine()` 对 rewrite 操作的完整流程：

1. **读取 Story**（行 61）→ 校验存在且未废弃（否则抛出 `StoryNotFoundError` / `StoryDiscardedError`）
2. **读取 adopted version**（行 67–71）：加载 `story.adopted_version_id` 对应的版本，构造 `version_summary` dict
3. **读取关联 Story 和 conclusions**
4. **构造 Skill 输入**：`StoryRefinementInput` 包含 `selected_version_summary`（来自 adopted version）
5. **调用 `SkillExecutor.execute()`**（行 110）——绕过 `SkillRunService`
6. **校验输出类型**（行 113–114）：必须是 `StoryRefinementOutput`
7. **持久化新版本**（行 122–131）：调用 `_create_new_version()` 创建 `UserStoryVersion` 实体（`change_source=AI_REFINEMENT`），创建 source refs，`uow.commit()`
8. **返回 dict**（行 156–160）：`{"refined_stories": [str(story_id)], "new_version_id": str(version.id), "warnings": [...]}`

**确认：服务层确实创建并持久化了 `UserStoryVersion`。`_create_new_version()`（行 353–380）构造完整实体，`uow.commit()` 写入数据库。**

#### 2.1.3 基础版本来源 — 始终使用 adopted version，无法指定

服务层行 67–71：

```python
version_summary: dict[str, object] = {}
if story.adopted_version_id is not None:
    v = uow.user_story_versions.get_by_id(story.adopted_version_id)
    if v is not None:
        version_summary = _build_version_summary(v)
```

**确认：refinement 始终基于 `story.adopted_version_id`。如果 Story 没有 adopted version，`version_summary` 为空 `{}`。调用方无法通过请求参数指定其他版本作为基础。**

#### 2.1.4 `StoryRefineRequest` 缺少 `base_version_id`

**文件**：[apps/api/schemas/brainstorm.py](../../../D:/开发/reqpilot-phase10b1/apps/api/schemas/brainstorm.py) 行 304–310。

```python
class StoryRefineRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: str
    request_id: UUID
    generation_intent_id: UUID
    user_instruction: str = ""
    related_story_ids: list[UUID] = Field(default_factory=list)
```

**确认：请求体中没有 `base_version_id` 字段。服务层硬编码使用 `story.adopted_version_id`。前端无法传递用户当前查看的版本。**

#### 2.1.5 无版本并发校验

服务层 `refine()` 的 UoW 使用模式：

```
UoW #1: 读取 Story + adopted version + related + conclusions
   ↓ (UoW 关闭)
模型调用（在 UoW 外）
   ↓
UoW #2: 创建新版本 + refs + commit（无 row_version CAS）
```

**确认：第二个 UoW 中对 Story 不做 `row_version` 乐观锁检查，也不对 `adopted_version_id` 做快照比对。两次并发的 refine 各自成功创建独立版本，不会产生 409。`StoryVersionRowConflictError` 仅用于 `manual_edit()` 路径。**

#### 2.1.6 `request_id` — 当前仅用于 trace，未启用幂等

在 `SkillExecutor.execute()` 中（[executor.py](../../../D:/开发/reqpilot-phase10b1/src/reqpilot/ai/skills/executor.py) 行 76）：

```python
context = ModelCallContext(
    trace_id=request.request_id,   # ← 仅作为链路追踪 ID
    ...
)
```

`SkillRunService`（[skill_run_service.py](../../../D:/开发/reqpilot-phase10b1/src/reqpilot/application/services/skill_run_service.py) 行 48–161）**确实提供了幂等机制**：`find_by_request_id()` 检查 + `find_newer_intent()` 迟到结果拒绝。但 `StoryRefinementService.refine()` 直接调用 `self._executor.execute()`，**绕过了 `SkillRunService`**。

**确认：当前 refine 路径中 `request_id` 不提供幂等保护。重复提交会创建多个独立版本。`SkillRunService` 已有幂等能力但未接入 refine 流程。**

#### 2.1.7 `generation_intent_id` — Skill 输入强依赖，但 refine 路径无迟到拒绝

`generation_intent_id` 的角色：

| 位置 | 用途 |
|------|------|
| `StoryRefinementInput.generation_intent_id`（行 32 of schemas） | **必填字段**——Skill 输入 Schema 的强制要求 |
| `SkillExecutor.execute()` 成功路径（行 94） | 作为 `task_id` 的 fallback |
| `SkillExecutor.execute()` 失败路径（行 105） | 直接作为 `task_id` |
| `SkillRunService.find_newer_intent()`（行 120） | 迟到结果拒绝——如果有更新的 intent，当前结果标记为 STALE |

**确认：`generation_intent_id` 是 `StoryRefinementInput` 的必填字段，前端必须传递。但在当前 refine 路径中（绕过 `SkillRunService`），迟到结果拒绝未生效。每次前端调用生成新 UUID 即可。**

### 2.2 当前后端错误覆盖

来源：行 322–331 of [user_stories.py](../../../D:/开发/reqpilot-phase10b1/apps/api/routers/user_stories.py)。

| HTTP Status | 异常类 | 触发条件 |
|-------------|--------|----------|
| 404 | `StoryNotFoundError` | Story 不存在 |
| 409 | `StoryDiscardedError` | Story 已废弃（`discarded_at is not None`） |
| 422 | `StoryRefinementOutputInvalidError` | Skill 输出不是 `StoryRefinementOutput` 类型 |
| 422 | `StorySplitInvalidError` | split 未产生 ≥2 个 Story |
| 422 | `StoryMergeRequiresMultipleStoriesError` | merge 缺少 ≥2 个关联 Story |
| 500 | 任意未捕获异常 | 模型调用失败、DB 写入失败等 |

**当前不存在的错误类型（本次需新增）：**

| 错误 | 用途 |
|------|------|
| `base_version_id` 不属于目标 Story | 409 或 422 |
| `base_version_id` 对应的版本不存在 | 404 |
| `base_version_id` 对应的版本已被删除/失效 | 422 |

---

## 3. 最小后端契约补充

本节定义 F4 实施所需的**最小后端变更**。仅包含前端正确运行所必需的补充，不扩展其他后端范围。

### 3.1 `StoryRefineRequest` 增加 `base_version_id`

```python
class StoryRefineRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: str
    request_id: UUID
    generation_intent_id: UUID
    user_instruction: str = ""
    related_story_ids: list[UUID] = Field(default_factory=list)
    base_version_id: UUID | None = None   # ← 新增
```

| 字段 | 约束 | 说明 |
|------|------|------|
| `base_version_id` | optional，默认 `None` | 指定 refinement 基础版本。为 `None` 时回退使用 `story.adopted_version_id`（保持向后兼容） |

### 3.2 服务层接受 `base_version_id` 并校验

`StoryRefinementService.refine()` 增加参数 `base_version_id: UUID | None = None`：

1. **若 `base_version_id` 不为 `None`**：
   - 校验该版本存在且 `story_id` 等于目标 Story → 否则 `404 StoryVersionNotFoundError`
   - 校验该版本未被删除/失效 → 否则 `422`（含明确 detail）
   - 使用该版本构造 `selected_version_summary`（代替 adopted version）
2. **若 `base_version_id` 为 `None`**：
   - 保持现有行为：使用 `story.adopted_version_id`

### 3.3 路由处理器返回非空 `new_version`

`refine_story()` 路由处理器：

```python
return StoryRefinementRead(
    skill_run_id=uuid4(),
    operation=body.operation,
    new_version=_version_to_read(new_version),   # ← 用 new_version_id 查询并构建 StoryVersionRead
    change_summary=output.change_summary,         # ← 从 StoryRefinementOutput 直接读取
    warnings=cast(list[str], result.get("warnings", [])),
)
```

**注意**：`_version_to_read()` 需调用 repository 获取完整 version 并映射为 `StoryVersionRead`。`change_summary` 应从 `StoryRefinementOutput.change_summary` 传播（该字段在 Skill 输出中已存在，见 [story_refinement_schemas.py](../../../D:/开发/reqpilot-phase10b1/src/reqpilot/ai/skills/story_refinement_schemas.py) 行 62），路由处理器当前从 `result.get("change_summary")` 读取但服务层 dict 中无此键——应从 `output.change_summary` 直接传播。

### 3.4 错误契约补充

| HTTP Status | 异常类 | 触发条件 | 本次新增？ |
|-------------|--------|----------|-----------|
| 404 | `StoryVersionNotFoundError` | `base_version_id` 对应的版本不存在或不属于目标 Story | **是** |
| 422 | `StoryBaseVersionInvalidError`（新） | `base_version_id` 对应的版本已失效 | **是** |
| 409 | `StoryDiscardedError` | Story 已废弃 | 已有 |
| 422 | `StoryRefinementOutputInvalidError` | Skill 输出无效 | 已有 |

### 3.5 不改变的行为

| 行为 | 说明 |
|------|------|
| 新版本不可变 | `UserStoryVersion` 为不可变 record |
| 不自动 Adopt | `refine()` 不调用 `story.adopt_version()` |
| 不改变 Story status | `refine()` 不修改 `story.status` |
| `request_id` 不启用幂等 | 当前 refine 路径仍不接入 `SkillRunService`——F4 不要求此变更。前端通过 UI 提交锁自行防护 |
| 不增加自动重试 | 失败由用户手动重试 |

---

## 4. 用户流程

```
用户在 Story 详情页
  │
  ├─ 查看 Story #N 的「内容」Tab
  │    │
  │    ├─ 看到 "AI 优化" 按钮
  │    │    ├─ 可用：Story 状态为 draft 或 confirmed，有 adopted version
  │    │    └─ 禁用：Story 已废弃 / 无 adopted version
  │    │         → Tooltip 显示阻断原因
  │    │
  │    └─ 点击按钮 → 打开 StoryRefineModal
  │         │
  │         ├─ 展示：Story 编号、标题、基础版本号（adopted version）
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
  │         │         ├─ 锁定 baseVersionId（Modal 打开时固定的 adopted version ID）
  │         │         ├─ 按钮 disabled + loading
  │         │         ├─ 调用 POST /refine（带 base_version_id）
  │         │         │
  │         │         ├─ 201 成功（response.new_version 非空）
  │         │         │    ├─ 关闭 Modal
  │         │         │    ├─ 从 response.new_version 直接获取新版本 ID
  │         │         │    ├─ 刷新版本列表（React Query invalidation）
  │         │         │    ├─ 自动选中新版本
  │         │         │    └─ 打开 StoryVersionDiff（base vs 新版本）
  │         │         │
  │         │         ├─ 404 base_version 不存在
  │         │         │    → Modal 内 inline error "基础版本已失效，请关闭后重新打开"
  │         │         │
  │         │         ├─ 409 Story 已废弃
  │         │         │    → Modal 内 inline error "Story 已废弃，不支持优化"
  │         │         │
  │         │         ├─ 422 模型输出无效 / 基础版本失效 / 业务校验
  │         │         │    → Modal 内 inline error，保留输入，可重试
  │         │         │
  │         │         ├─ 500 / 网络错误
  │         │         │    → Modal 内 inline error "服务异常，请稍后重试"，保留输入
  │         │         │
  │         │         └─ 模型输出校验失败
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

## 5. 前端 API 契约

### 5.1 `UserStoryRefinementApi` 接口

新建 [refinement-interface.ts](../../../apps/web-react/src/features/ai-assistant/api/refinement-interface.ts)，独立于以下已有接口：

- `BrainstormAssistantApi`
- `UserStoryAssistantApi`
- `UserStoryExportApi`
- `WorkOrderGroupingApi`

```ts
/** User Story AI Refinement API —— Phase 10B1-F4 */
export interface UserStoryRefinementApi {
  refineStory(
    storyId: string,
    data: StoryRefineInput,
  ): Promise<StoryRefinementResultView>;
}

export interface StoryRefineInput {
  /** F4 固定为 "rewrite" */
  operation: string;
  /** 每调用生成新 UUID（仅追踪，当前 refine 路径未启用幂等） */
  requestId: string;
  /** 每调用生成新 UUID（Skill 输入必填，用于生成意图追踪） */
  generationIntentId: string;
  /** 用户自由文本，trim 后不能为空 */
  userInstruction: string;
  /** F4 传 [] */
  relatedStoryIds: string[];
  /** 本次优化基础版本 ID（Modal 打开时固定） */
  baseVersionId: string;
}

export interface StoryRefinementResultView {
  skillRunId: string;
  operation: string;
  /** 新创建的版本（后端最小契约补充后非空） */
  newVersion: UserStoryVersionView;
  /** split/merge 场景的新 Story 列表（F4 不使用） */
  newStories: unknown[];
  /** 模型输出的变更摘要 */
  changeSummary: string;
  /** 模型输出的警告 */
  warnings: string[];
}
```

### 5.2 HTTP Adapter

```ts
// refinement-http.ts
async refineStory(storyId: string, data: StoryRefineInput): Promise<StoryRefinementResultView> {
  const sessionId = this.activeSessionId();
  const path = `${this.basePath}/sessions/${sessionId}/stories/${storyId}/refine`;
  const body = {
    operation: data.operation,
    request_id: data.requestId,
    generation_intent_id: data.generationIntentId,
    user_instruction: data.userInstruction,
    related_story_ids: data.relatedStoryIds,
    base_version_id: data.baseVersionId,   // ← 新增
  };
  try {
    const raw = await apiClient.post<unknown>(path, body);
    return mapRefinementResult(raw as Record<string, unknown>);
  } catch (e) {
    handleRefinementError(e);
  }
}
```

错误映射（HTTP status → detail 关键词 → 前端错误码）：

| HTTP Status | detail 关键词 | 前端错误码 |
|-------------|---------------|-----------|
| 404 | `story` | `STORY_NOT_FOUND` |
| 404 | `session` | `SESSION_NOT_FOUND` |
| 404 | `version` | `VERSION_NOT_FOUND` |
| 409 | `discarded` | `STORY_DISCARDED` |
| 422 | `base_version` / `失效` | `BASE_VERSION_INVALID` |
| 422 | `output` / `invalid` | `REFINEMENT_OUTPUT_INVALID` |
| 422 | `split` / `merge` | `REFINEMENT_OUTPUT_INVALID` |
| 500 | — | `REFINEMENT_FAILED` |
| Network timeout | — | `NETWORK_ERROR` |

### 5.3 Mock Adapter

**4 个确定性 Mock Scenario**（与修订后的真实契约一致）：

| Scenario | 触发条件 | 行为 |
|----------|----------|------|
| `success` | 默认 | 150ms 后返回成功，`newVersion` 携带新版本 v{N+1}（changeSource=`ai_refinement`），追加到内存版本列表 |
| `discarded` | story status=discarded | 抛出 `STORY_DISCARDED`（409） |
| `validation-error` | `baseVersionId` 不存在或空 instruction | 抛出对应 error |
| `network-error` | state 标记 | 模拟网络断开，`ConnectionError` |

**本次明确移除的 Mock scenario**：`version-conflict`。当前后端 refine 路径无版本冲突（409 row_version CAS）错误——该机制仅存在于 `manual_edit()` 路径。Mock 场景不得虚构后端不存在的契约。

Mock 成功时：
1. 创建新版本（versionNumber = 现有最高 + 1, changeSource = `ai_refinement`）
2. 追加到内存版本列表
3. 返回 `StoryRefinementResultView` 含完整 `newVersion`

### 5.4 React Query Hook

```ts
// refinement-hooks.ts
export function useRefineStory() {
  const api = useRefinementApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ storyId, data }: { storyId: string; data: StoryRefineInput }) =>
      api.refineStory(storyId, data),
    onSuccess: (_data, { storyId }) => {
      // 刷新版本列表和 Story 详情缓存
      qc.invalidateQueries({ queryKey: versionsKey(storyId) });
      qc.invalidateQueries({ queryKey: storyKey(storyId) });
    },
  });
}
```

### 5.5 Context Provider

跟随 [story-context.tsx](../../../apps/web-react/src/features/ai-assistant/story-context.tsx) 模式：

```
StoryApiProvider
  └─ RefinementApiProvider     ← 读取 StorySessionContext 的 session getter
       └─ StoryWorkspace       ← useStoryApi() + useRefinementApi()
```

---

## 6. 页面与组件结构

### 6.1 新增文件

```
apps/web-react/src/features/ai-assistant/
├── api/
│   ├── refinement-interface.ts    # UserStoryRefinementApi 接口
│   ├── refinement-mock.ts         # MockUserStoryRefinementApiImpl（4 scenarios）
│   └── refinement-http.ts         # HttpUserStoryRefinementApi
├── components/
│   └── StoryRefineModal.tsx       # AI 优化 Modal
├── refinement-hooks.ts            # useRefineStory mutation
└── refinement-context.tsx         # RefinementApiProvider + Context
```

### 6.2 修改文件

| 文件 | 修改内容 |
|------|----------|
| [StoryDetailPanel.tsx](../../../apps/web-react/src/features/ai-assistant/components/StoryDetailPanel.tsx) | 操作区增加「AI 优化」按钮；管理 `refineModalOpen` 状态和新版本 Diff 打开 |
| [story-schemas.ts](../../../apps/web-react/src/features/ai-assistant/story-schemas.ts) | `storyErrorCodeSchema` 新增 `REFINEMENT_OUTPUT_INVALID`、`REFINEMENT_FAILED`、`NETWORK_ERROR`、`BASE_VERSION_INVALID` |
| [story-errors.ts](../../../apps/web-react/src/features/ai-assistant/api/story-errors.ts) | `ERROR_MESSAGES` 新增对应文案 |

### 6.3 StoryRefineModal Props

```ts
interface StoryRefineModalProps {
  open: boolean;
  storyId: string;
  storyNumber: number;
  storyTitle: string;
  /** Modal 打开时固定的 adopted version ID */
  baseVersionId: string;
  /** Modal 打开时固定的 adopted version 号（展示用） */
  baseVersionNumber: number;
  onClose: () => void;
  /** 成功后回调，传递 response.newVersion.id */
  onSuccess: (newVersionId: string) => void;
}
```

### 6.4 StoryDetailPanel 集成

资格判断：

```ts
const currentVersion = versions?.find((v) => v.isAdopted);
const isDiscarded = story.status === 'discarded';
const hasBaseVersion = currentVersion != null;
const refineDisabled = isDiscarded || !hasBaseVersion;
const refineDisabledReason =
  isDiscarded ? '已废弃的 Story 不支持优化'
  : !hasBaseVersion ? '无 adopted 版本，请先在版本 Tab 采用一个版本'
  : undefined;
```

按钮放置在操作区「编辑并创建新版本」按钮旁：

```tsx
<Button
  icon={<RobotOutlined />}
  onClick={() => setRefineModalOpen(true)}
  disabled={refineDisabled}
  title={refineDisabledReason}
>
  AI 优化
</Button>
```

成功后处理：

```ts
const handleRefineSuccess = (newVersionId: string) => {
  setRefineModalOpen(false);
  // 切换到版本 Tab 并打开 Diff
  setActiveTab('versions');
  setDiffVersions({
    leftId: baseVersionId,     // Modal 打开时固定的 adopted version
    rightId: newVersionId,     // response.newVersion.id
    leftLabel: `v${baseVersionNumber} (优化前)`,
    rightLabel: `v${newVersionNumber} (AI 优化)`,
  });
  setDiffOpen(true);
};
```

**不再执行「刷新列表取最高 versionNumber 回退」**：成功后 `newVersionId` 直接从 `response.newVersion.id` 获取。

---

## 7. 状态机与数据流

### 7.1 Modal 状态机

```
                    ┌─────────┐
                    │  CLOSED │
                    └────┬────┘
                         │ open=true → 锁定 baseVersionId（当前 adopted version）
                         ▼
                    ┌─────────┐
                    │  IDLE   │
                    └────┬────┘
                         │ 输入校验
                         │  ┌─── 空白/仅空格 → IDLE (inline error)
                         │  └─── 通过 → 用户点击提交
                         ▼
                    ┌──────────┐
                    │SUBMITTING│ (按钮 disabled + loading, maskClosable=false)
                    └────┬─────┘
                         │
              ┌──────────┼──────────────┐
              │          │              │
          201 成功    4xx 错误     5xx / 网络错误
              │          │              │
              ▼          ▼              ▼
         ┌────────┐ ┌────────┐    ┌────────┐
         │SUCCESS │ │ ERROR  │    │ ERROR  │
         └───┬────┘ └───┬────┘    └───┬────┘
             │           │              │
             │    保留输入 +         保留输入 +
             │    inline error      inline error
             │    可重试             可重试
             │           │              │
             ▼           ▼              ▼
         关闭 Modal    IDLE           IDLE
         使用 response
         .newVersion
         打开 Diff
```

### 7.2 版本定位

```
POST /refine → 201 response
  │
  └─ response.newVersion != null
       │
       └─ newVersionId = response.newVersion.id
          → invalidateQueries(versionsKey)
          → 前端直接打开 Diff（baseVersionId vs newVersionId）
```

**说明**：`invalidateQueries` 确保后续渲染中版本列表包含新版本；Diff 打开不依赖 refetch 结果。

### 7.3 版本不可变规则

| 规则 | 前端 | 后端 |
|------|------|------|
| 新版本不可变 | 不提供编辑 AI 优化版本的入口 | `UserStoryVersion` 不可变 record |
| 不覆盖基础版本 | `baseVersionId` 在 Modal 打开时固定，作为 `base_version_id` 传入请求 | 基于指定版本生成新版本，旧版本不修改 |
| 不自动 Adopt | 成功后不调用 `adoptStoryVersion` | `refine()` 不调用 `story.adopt_version()` |
| 不改变 Story status | 成功后不调用 `confirmStory` | `refine()` 不修改 `story.status` |

### 7.4 StorySelection 变化

**策略 A（选用）**：Modal 打开期间阻止 StoryListPanel 切换选中项。

- 实现：StoryWorkspace 层在 Modal 打开时通过 overlay 遮挡左侧面板。
- 理由：实现简单，避免 Modal 内展示的 Story 信息与当前选中 Story 不一致。

### 7.5 并发与重复提交

| 场景 | 策略 |
|------|------|
| 双击提交 | `submitting` flag：按钮 `disabled + loading` |
| 提交中关闭 Modal | `maskClosable={false}`；取消按钮在 submitting 时 disabled |
| `onSettled` 清理 | mutation settled 后重置 submitting flag |
| 成功后再打开 Modal | 重新读取当前 `adoptedVersionId` 作为新 `baseVersionId`，清空输入 |
| 失败后重试 | 用户手动点击提交（生成新的 `request_id`）；不自动重放 |
| `request_id` 非幂等 | 当前 refine 路径未接入 `SkillRunService` 的 `find_by_request_id` 去重——前端 UI 提交锁为唯一防护 |

---

## 8. 错误处理

### 8.1 展示策略

- **所有错误在 Modal 内以 inline `Alert type="error"` 展示**，不仅 toast。
- 错误不重置 `userInstruction`。
- 可重试的错误允许用户修改输入后重新提交。
- 不可重试的错误提示关闭 Modal 或刷新页面。

### 8.2 场景汇总

| 场景 | 前端错误码 | 展示文案 | 可重试？ |
|------|-----------|----------|---------|
| 404 Session 不存在 | `SESSION_NOT_FOUND` | 会话不存在，请刷新页面后重试 | 否，建议关闭 |
| 404 Story 不存在 | `STORY_NOT_FOUND` | Story 不存在，可能已被删除 | 否 |
| 404 base_version 不存在 | `VERSION_NOT_FOUND` | 基础版本已失效，请关闭窗口后重新打开 | 否 |
| 409 Story 已废弃 | `STORY_DISCARDED` | Story 已废弃，不支持优化 | 否 |
| 422 base_version 失效 | `BASE_VERSION_INVALID` | 基础版本已失效（可能已被新版本取代），请关闭后重新打开 | 否 |
| 422 输入为空（前端校验） | — | 请输入优化要求 | 是 |
| 422 输入仅空格（前端校验） | — | 优化要求不能为空 | 是 |
| 422 AI 输出无效 | `REFINEMENT_OUTPUT_INVALID` | AI 输出不符合预期，请更换描述后重试 | 是 |
| 500 | `REFINEMENT_FAILED` | 服务异常，请稍后重试 | 是 |
| 网络超时/断开 | `NETWORK_ERROR` | 网络连接异常，请检查连接后重试 | 是 |

### 8.3 错误码扩展

在 [story-schemas.ts](../../../apps/web-react/src/features/ai-assistant/story-schemas.ts) 的 `storyErrorCodeSchema` 新增：

```ts
'REFINEMENT_OUTPUT_INVALID',
'BASE_VERSION_INVALID',
'REFINEMENT_FAILED',
'NETWORK_ERROR',
```

在 [story-errors.ts](../../../apps/web-react/src/features/ai-assistant/api/story-errors.ts) 的 `ERROR_MESSAGES` 新增对应文案。

---

## 9. Mock / HTTP 模式

遵循既有 `VITE_API_MODE` 切换。

- **Mock**（`VITE_API_MODE=mock` 或未设置）：`createMockUserStoryRefinementApi()`，4 个 scenario，成功时返回完整 `newVersion`。
- **HTTP**（`VITE_API_MODE=http`）：`HttpUserStoryRefinementApi`，注入 session getter，请求体含 `base_version_id`。

Mock 与 `MockUserStoryAssistantApiImpl` 共享版本内存状态，`listStoryVersions` 即可反映优化结果。

---

## 10. 最小测试范围

### 10.1 单元测试（Mock）

| 测试项 | 覆盖内容 |
|--------|----------|
| `MockUserStoryRefinementApiImpl` 成功 | `refineStory` → 返回 `newVersion` + 版本列表新增一条 |
| `MockUserStoryRefinementApiImpl` discarded | story status=discarded → `STORY_DISCARDED` |
| `MockUserStoryRefinementApiImpl` validation error | 空 instruction → `REFINEMENT_OUTPUT_INVALID` |
| `MockUserStoryRefinementApiImpl` network error | scenario → `NETWORK_ERROR` |
| `StoryRefineModal` 输入校验 | 空输入 / 仅空格 → inline error |
| `StoryRefineModal` 提交锁 | loading 状态 → 不可二次点击 |
| `StoryDetailPanel` 入口禁用 | discarded / 无 adopted version → 按钮 disabled |

### 10.2 浏览器验收标准

| 验收项 | 操作 | 预期 |
|--------|------|------|
| AC-01 正常流程 | draft Story + adopted version → 点击「AI 优化」→ 输入要求 → 提交 | Modal loading → 关闭 → 版本列表刷新 → 新版本可见（v{N+1}, ai_refinement）→ Diff 自动打开 |
| AC-02 禁用入口 | discarded Story | 按钮 disabled + tooltip |
| AC-03 禁用入口 | Story 无 adopted version | 按钮 disabled + tooltip |
| AC-04 空输入阻断 | 不输入直接提交 | inline error「请输入优化要求」 |
| AC-05 仅空格阻断 | 输入空格提交 | inline error「优化要求不能为空」 |
| AC-06 后端错误保留输入 | validation-error scenario → 提交 | Modal 不关闭 → inline error → 输入保留 |
| AC-07 不自动 Adopt | 优化成功 → 查看版本 Tab | 新版本未被 Adopt（非绿色点） |
| AC-08 Story status 不变 | draft Story 优化成功 | 状态仍为 draft |
| AC-09 重复提交防护 | 快速双击提交 | 仅一次请求 |
| AC-10 Diff 打开 | 优化成功 | 左右两侧对比 base 版本与新版本 |

---

## 11. F3-001 已知问题登记

> **F3-001**：手动创建 Story 未继承 Session 的 `project_id`。
>
> **影响**：F4 无需手动创建 Story，但此问题仍然影响 `StoryManualCreateRequest` 路径。
>
> **处理**：F3 已在设计文档登记，F4 继续登记。在 Manual Story Create 功能开放前修复。F4 不修复此问题。

---

## 12. 设计自检

| 检查项 | 状态 |
|--------|------|
| 请求传 `base_version_id` + 响应返 `new_version` → 版本流闭环 | ✅ 前端锁定 base → 传入请求 → 后端校验并基于此版本生成 → 返回新版本 → 前端直接使用 |
| 不再声称「基于当前查看版本」但请求不传版本 | ✅ `StoryRefineRequest` 含 `base_version_id` |
| 不再声称「自动选中新版本」但响应不返回版本 | ✅ `StoryRefinementRead.new_version` 非空 |
| 所有端点路径和 DTO 字段来自后端实际代码或标注为本次新增 | ✅ 现有字段来自 `StoryRefineRequest`/`StoryRefinementRead`；`base_version_id` 标注为新增 |
| Mock scenario 匹配真实后端契约 | ✅ 已移除不存在的 `version-conflict` scenario；仅保留 4 个真实可触发的 scenario |
| 无 TBD / TODO / 含糊占位 | ✅ |
| `request_id` 仅追踪，不承诺幂等 | ✅ 明确说明 `SkillRunService` 有幂等能力但 refine 路径未接入 |
| `generation_intent_id` 必填原因已说明 | ✅ Skill 输入 Schema 强制要求 |
| `change_summary` 来源明确 | ✅ 应从 `StoryRefinementOutput.change_summary` 传播（Skill 输出字段） |
| 后端最小补充范围受控 | ✅ 仅 3 项：Request 加 `base_version_id`、服务层接受并校验、路由返回非空 `new_version` + 正确 `change_summary` |
| 不扩大 F4 范围 | ✅ 无 split/merge/批量/regenerate/auto-adopt/F3-001 |
| 并发路径明确 | ✅ 后端无 CAS；前端 UI 锁为唯一防护 |
