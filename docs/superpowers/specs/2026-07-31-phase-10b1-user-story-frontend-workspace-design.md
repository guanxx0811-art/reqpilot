# Phase 10B1 User Story Frontend Workspace 设计

## 1. 背景和目标

### 1.1 当前状态

Phase 10B1 Frontend Foundation 已实现 AI 需求助手的 Chat-first 页面：

- 会话列表默认隐藏在 Ant Design Drawer；
- 无会话和空会话均使用欢迎式居中 Composer；
- 有消息后进入正式对话布局（消息列表 + 底部 Composer）；
- 右侧分析面板在 `hasSession && hasMessages` 时显示，包含结构化结论和上下文选择两个 Tab；
- 所有数据通过 `BrainstormAssistantApi` 接口（22 个方法）获取，当前注入 `MockBrainstormAssistantApi`；
- 使用 React + TanStack Query + Ant Design + Zod + CSS Modules。

### 1.2 后端已验收能力

Phase 10B1-B 提供 brainstorm 核心能力（session、message、turn、conclusion、revision、context selection）。Phase 10B1-C 提供 User Story 相关能力：

- Generation Readiness（ready / partial / insufficient）；
- 显式生成（用户主动触发）；
- Generation Batch；
- UserStory（draft / confirmed / discarded）；
- 完全不可变的 UserStoryVersion；
- `adopted_version_id` 是当前采用版本唯一事实源；
- `is_adopted` 是派生字段，无 `is_candidate`、`version_status`、`superseded`；
- initial generation、regenerate all、regenerate selected、manual create/edit、AI refinement、split、merge；
- version history、field diff、explicit adopt、confirm、discard；
- 18 个后端端点。

Phase 10B1-D（导出）正在后端独立实施，本轮前端设计不依赖其完成。

### 1.3 设计目标

1. 在 Chat-first 主流程中自然接入 User Story 能力；
2. 用户主动决定何时生成，readiness 状态清晰但不打断对话；
3. Story 列表、详情、版本和操作有足够空间；
4. 不将全部复杂操作塞入右侧 420px 窄栏；
5. adopted version 与 confirmed status 语义分离；
6. MVP 范围，不提前加入导出或 WorkOrder。

---

## 2. 当前前端架构

### 2.1 File Map（已实现）

```
apps/web-react/src/features/ai-assistant/
├── schemas.ts              — Zod schemas + inferred View Model types
├── labels.ts               — 中文标签映射
├── api/
│   ├── interface.ts        — BrainstormAssistantApi（22 methods）
│   ├── errors.ts           — AssistantApiError + semantic error codes
│   ├── mock-fixtures.ts    — 确定性 mock 预置数据（10 scenarios）
│   └── mock.ts             — MockBrainstormAssistantApi + factory
├── context.tsx             — BrainstormApiProvider + useBrainstormApi
├── hooks.ts                — TanStack Query hooks（query + mutation）
├── pages/
│   ├── AssistantPage.tsx   — 三态 Chat-first 页面
│   └── AssistantPage.module.css
└── components/
    ├── SessionSidebar.tsx / .module.css
    ├── ConversationPanel.tsx / .module.css
    ├── MessageBubble.tsx / .module.css
    ├── MessageComposer.tsx
    ├── AssistantStatusBanner.tsx / .module.css
    ├── StructuredConclusionPanel.tsx / .module.css
    ├── ConclusionItemCard.tsx / .module.css
    ├── RevisionHistoryDrawer.tsx
    ├── ContextSelectionPanel.tsx / .module.css
```

### 2.2 页面布局

```
┌──────────────────────────────────────────────────┐
│ 全局导航 (240px) │ AI Assistant 主区域             │
│                   │ ┌ Mock API banner ──────────┐ │
│                   │ │ Header (会话按钮 + 标题)    │ │
│                   │ ├────────────────────────────┤ │
│                   │ │                            │ │
│                   │ │  Chat / Welcome            │ │  ← 分析面板
│                   │ │                            │ │    (420px,
│                   │ │                            │ │     条件显示)
│                   │ └────────────────────────────┘ │
│                   │                                 │
└──────────────────────────────────────────────────┘
```

- 会话列表：Ant Design Drawer（310px，左侧滑出）
- 主区域：flex row（conversation column + analysis column）
- 分析面板：420px，`hasSession && hasMessages` 时显示
- 页面三态：无会话（欢迎）→ 空会话（欢迎）→ 有消息（对话 + 分析）

### 2.3 关键模式

- **Provider 注入:** `BrainstormApiProvider` 在 `AppProviders` 中包裹 `ProjectProvider`
- **API 接口:** `useBrainstormApi()` 返回 `BrainstormAssistantApi`，组件不直接访问 Mock
- **数据获取:** TanStack Query hooks（`useSessions`、`useMessages`、`useConclusions` 等）
- **Mock:** `createMockBrainstormAssistantApi(scenario?)` 返回独立实例，固定 UUID/时间戳
- **状态管理:** React `useState` + TanStack Query cache，无 Redux/Zustand
- **UI:** Ant Design 5（Drawer、Tabs、Modal、Collapse、Tag 等）+ CSS Modules

---

## 3. 后端已验收契约摘要

### 3.1 User Story 相关端点（18 个）

| # | 端点 | 用途 |
|---|------|------|
| 1 | `GET /sessions/{id}/readiness` | 获取生成准备度 |
| 2 | `POST /sessions/{id}/generate-stories` | 生成 User Stories |
| 3 | `GET /sessions/{id}/generation-batches` | 列出生成批次 |
| 4 | `GET /sessions/{id}/stories` | 列出 Stories |
| 5 | `GET /stories/{id}` | 获取 Story 详情 |
| 6 | `GET /stories/{id}/versions` | 列出 Story 版本 |
| 7 | `GET /stories/{id}/versions/{vid}` | 获取特定版本 |
| 8 | `GET /stories/{id}/versions/compare` | 比较两个版本 |
| 9 | `PATCH /stories/{id}/adopt` | 采用特定版本 |
| 10 | `POST /stories/{id}/confirm` | 确认 Story |
| 11 | `POST /stories/{id}/discard` | 废弃 Story |
| 12 | `PUT /stories/{id}` | 手动编辑（创建新版本） |
| 13 | `POST /sessions/{id}/regenerate-all` | 重新生成全部 |
| 14 | `POST /sessions/{id}/regenerate-selected` | 重新生成选中 |
| 15 | `POST /stories/{id}/refine` | AI 精炼 |
| 16 | `POST /stories/split` | 拆分 Story |
| 17 | `POST /stories/merge` | 合并 Stories |
| 18 | `POST /sessions/{id}/stories` | 手动创建 Story |

### 3.2 关键数据模型

- **GenerationReadiness:** session_id, status (ready/partial/insufficient), confirmed_count, ai_suggested_count, clarification_count, blocking_reasons[]
- **GenerationBatch:** id, session_id, status (pending/running/completed/failed), story_count, created_at
- **UserStory:** id, session_id, story_number, title, status (draft/confirmed/discarded), adopted_version_id, contains_assumptions, created_at, updated_at
- **UserStoryVersion:** id, story_id, version_number, title, user_role, goal, business_value, description, acceptance_criteria[], business_rules[], assumptions[], dependencies[], risks[], priority, change_source, change_reason, source_batch_id, is_adopted, created_at
- **UserStoryFieldDiff:** field_name, left_value, right_value, change_type (added/removed/changed), left_is_adopted, right_is_adopted

### 3.3 关键约束

- UserStoryVersion 完全不可变
- `adopted_version_id` 是唯一事实源
- `is_adopted` 是派生字段
- 不存在 `is_candidate`、`version_status`、`superseded`
- 新版本不自动 adopt
- confirm 前必须已有 adopted version
- adopted 与 confirmed 是不同概念

---

## 4. 三种布局方案比较

### 方案 A：右侧分析面板新增 User Stories Tab

**结构:**
```
┌──────────┬──────────────────────┬──────────────────┐
│ 全局导航  │ Chat                 │ Tabs:            │
│          │                      │  结构化结论       │
│          │                      │  上下文选择       │
│          │                      │  User Stories ←  │
│          │                      │                  │
└──────────┴──────────────────────┴──────────────────┘
```

| 优点 | 风险 |
|------|------|
| 对现有页面改动最小 | 右侧面板仅 420px，Story 列表、详情、版本操作严重拥挤 |
| Chat 始终可见 | 多条 Story 的管理体验受限 |
| 容易渐进实现 | version diff 在窄栏中不可用 |
| | 需要大量嵌套 Drawer 或 Modal 补偿空间不足 |

**结论:** 420px 不足以容纳 Story list（需 ~320px）+ detail（需 ~500px）+ version diff。会迫使大量内容进入 Drawer/Modal，降低连贯性。

### 方案 B：AI Assistant 内部双工作模式 ✅ 推荐

**结构:**
```
┌──────────┬─────────────────────────────────────────┐
│ 全局导航  │ [对话模式] [User Stories]  ← Segmented   │
│          ├─────────────────────────────────────────┤
│          │                                         │
│          │  对话模式：Chat + 分析面板(结论/上下文)    │
│          │                                         │
│          │  ── 切换到 User Stories 模式 ──          │
│          │                                         │
│          │  Story 列表(左) │ Story 详情(右)          │
│          │  版本历史       │ 内容/版本/来源 Tabs     │
│          │                 │ 操作区                 │
│          │                                         │
└──────────┴─────────────────────────────────────────┘
```

| 优点 | 风险 |
|------|------|
| Story 管理有完整宽度（~900px+） | 页面状态和模式切换略多 |
| 不需要新建一级导航菜单 | 需要明确返回对话的交互 |
| 保留同一 Session 上下文 | Header 需要表达当前模式 |
| 后续导出和 WorkOrder 可接入同一模式 | |
| 不迫使右侧窄栏承担复杂工作 | |

**模式切换:** 使用 Ant Design `Segmented` 控件，位于 AI Assistant Header 区域。两个选项：「对话」「User Stories」。切换时分析面板跟随对话模式显示/隐藏。

**对话模式下:**
- 保持现有 Chat-first 布局不变
- 右侧分析面板（结构化结论 + 上下文）条件显示
- 在结构化结论区域底部显示 readiness 状态和"生成 User Stories"入口

**User Stories 模式下:**
- 隐藏 Chat 和分析面板
- 使用 AI Assistant 主内容区全宽
- 左侧 Story 列表（320-380px）+ 右侧 Story 详情（剩余宽度）
- 顶部显示返回对话按钮、模式标题和 readiness/batch 状态

### 方案 C：独立 User Story 路由

**结构:**
```
/ai-assistant/sessions/{session_id}/stories
```

| 优点 | 风险 |
|------|------|
| 最大空间 | 容易割裂 brainstorm 对话上下文 |
| URL 可直接访问 | 增加路由设计、参数传递和返回状态恢复 |
| Story 管理边界清晰 | 第一批复杂度较高 |
| | 全局导航需新增或调整菜单项 |

**结论:** 第一批 MVP 中，路由方案引入的上下文管理和状态恢复开销超出收益。不推荐。

### 4.1 推荐结论

**推荐方案 B：AI Assistant 内部双工作模式。**

理由：
- Chat-first 与 Story 管理职责分离，各自获得充足空间；
- Story 列表（~350px）+ 详情（~550px）的左右分栏在 ~900px 主区域中自然适配；
- 不新增一级菜单，不影响全局导航；
- 后续 Phase 10B1-D 导出和后续 WorkOrder 可接入同一模式切换架构；
- 当前 MVP 仍可控制在一个 `AssistantPage` 内，不需要新路由或新页面组件。

---

## 5. 页面信息架构

### 5.1 模式切换

在 AI Assistant Header 右侧增加 Ant Design `Segmented` 控件：

```
[☰ 会话]  AI 需求助手                     [对话 | User Stories]
          通过对话梳理需求并形成结构化结论
```

- `Segmented` 包含两个选项：`对话` 和 `User Stories`
- 当前模式用 React state 管理（`assistantMode: 'chat' | 'stories'`）
- 切换模式不改变 active session
- 无 active session 时 User Stories 模式不可用（disabled + tooltip）

### 5.2 对话模式（现有布局不变）

保持 Chat-first 三态模型：
- 状态 A（无会话）→ 欢迎页
- 状态 B（空会话）→ 空会话欢迎
- 状态 C（有消息）→ Chat + 分析面板（结构化结论 + 上下文）

在分析面板的结构化结论区域底部增加：
- Readiness status indicator
- "生成 User Stories" 按钮（ready 或 partial 时可用）

### 5.3 User Stories 模式

```
┌────────────────────────────────────────────────────┐
│ ← 返回对话    User Stories    会话标题    [batch 状态] │
├──────────────┬─────────────────────────────────────┤
│ Story 列表    │ Story 详情                          │
│ (340px)      │                                    │
│              │ [内容] [版本] [来源]                  │
│ #1 用户登录   │                                    │
│ #2 权限管理   │ 标题：用户登录                        │
│ #3 数据导出   │ 状态：draft  │ 采用版本：v3           │
│              │                                    │
│ ─ 搜索/过滤  │ 用户角色：...                        │
│  (第一批可选) │ 目标：...                           │
│              │ 描述：...                           │
│              │ 验收标准：...                        │
│              │ 业务规则：...                        │
│              │                                    │
│              │ [操作区]                             │
│              │ [编辑并创建新版本] [采用此版本]         │
│              │ [确认 Story] [废弃 Story]             │
└──────────────┴─────────────────────────────────────┘
```

**顶部操作栏:**
- 返回对话按钮（`ArrowLeftOutlined` + "返回对话"）
- "User Stories" 标题
- 当前 session 标题
- Generation batch 状态 tag（如有活跃 batch）
- 重新生成入口预留（第一批 disabled，Batch 2 启用）

**左侧 Story 列表 (340px):**
- Story 列表项：story_number、title、status tag（draft/confirmed/discarded）、采用版本号、assumptions 标记
- 选中项高亮（白色卡片 + 左侧紫色强调线，复用 SessionSidebar 卡片样式）
- 空状态：无 Story 时显示引导文案
- 第一批不做搜索/筛选（后续按需添加）

**右侧 Story 详情（剩余宽度）:**
- Tabs：内容 / 版本 / 来源
- **内容 Tab:** 标题、状态、采用版本、用户角色、目标、业务价值、描述、验收标准、业务规则、假设、依赖、风险、优先级、操作按钮
- **版本 Tab:** 版本历史时间线、版本对比入口、显式采用操作
- **来源 Tab:** 字段名、来源类型、标签、locator、AI inference 标记、unavailable 标记

---

## 6. Generation Readiness

### 6.1 显示位置

**主要位置:** 对话模式下，右侧分析面板的结构化结论区域底部（仅在 `hasSession && hasMessages` 时）。

**辅助位置:** User Stories 模式空状态（无 Story 时显示 readiness 摘要和生成入口）。

两处共享同一 readiness 数据源（`useQuery` 缓存），不重复请求。

### 6.2 三种状态

#### ready

显示：
- ✅ "分析充分，可以生成 User Stories"
- 摘要：已确认 X 条结论，AI 建议 Y 条
- "生成 User Stories" 按钮（primary）

按钮点击后：
1. 调用 `generateStories(sessionId)` mutation
2. 进入 pending 状态
3. 生成成功后自动创建 GenerationBatch，refetch Story 列表
4. 如果当前在对话模式，自动切换到 User Stories 模式

#### partial

显示：
- ⚠️ "部分内容待确认"
- 摘要：已确认 X 条，AI 建议 Y 条（未确认），待澄清 Z 条
- "生成 User Stories" 按钮（非 primary，使用 warning 样式）

按钮点击后：
1. 打开确认 Modal
2. Modal 内容：列出未确认类别和数量，提示风险
3. 用户必须勾选确认："我了解这些未确认内容将作为假设带入 User Stories"
4. 确认后调用 `generateStories(sessionId, { acknowledge_partial: true })`
5. 成功后自动切换到 User Stories 模式

#### insufficient

显示：
- 🚫 "信息不足，无法生成 User Stories"
- blocking reasons 列表（从 readiness 数据获取）
- "返回对话继续补充" 操作按钮
- 生成按钮 disabled + 区域内原因说明（非 Tooltip）

不创建空 GenerationBatch。

### 6.3 User Stories 模式空状态

当 readiness 为 ready 或 partial 且 Story 列表为空时：

- 居中显示 readiness 摘要
- 直接提供生成按钮
- ready: 直接生成
- partial: 打开确认 Modal 后生成
- insufficient: 显示原因 + "返回对话"

### 6.4 Generation 生命周期

```
idle → pending → completed / failed
                  ↓
              Story 列表刷新
              (自动切换至 User Stories 模式)
```

- **pending:** 按钮 loading，"正在生成..."
- **failed:** 错误信息 + "重试"按钮
- **completed:** Story 列表出现
- **active run conflict:** 已有进行中的生成 → 错误提示

---

## 7. Story Workspace

### 7.1 Story 列表

**列表项结构:**
```
┌──────────────────────────────┐
│ #1 用户登录                   │
│ draft  ·  采用版本 v3  ·  ⚠  │  ← assumptions 标记
│ 2026-07-31 10:00              │
└──────────────────────────────┘
```

- 选中项：白色卡片背景 + 左侧 3px 紫色强调线 + 微弱阴影
- 排序：按 story_number 升序
- 空状态：引导文案 + readiness 摘要 + 生成按钮
- loading：Skeleton 占位
- error：ErrorState + retry

### 7.2 Story 详情

**内容 Tab 字段:**
1. 标题（h3）
2. 状态 Tag（draft/confirmed/discarded）
3. 采用版本号 + 版本总数
4. 用户角色
5. 目标
6. 业务价值
7. 描述
8. 验收标准（列表，每项一行）
9. 业务规则（列表，每项一行）
10. 假设（列表，每项一行，⚠ 标记）
11. 依赖（列表）
12. 风险（列表）
13. 优先级
14. 来源链接

**操作按钮组:**
- `[编辑并创建新版本]`: 打开 edit Drawer
- `[采用此版本]`: 仅在查看非 adopted 版本时可见，调用 adopt
- `[确认 Story]`: 需要已有 adopted version，confirm 后 story status → confirmed
- `[废弃 Story]`: 二次确认，discard 后 story status → discarded，只读

**约束:**
- 废弃后 Story 只读
- 确认前必须有 adopted version
- 操作使用 `expected_row_version` 做乐观并发控制
- conflict 显示区域内 banner

### 7.3 Story 列表和详情的空/loading/error 状态

| 状态 | 列表 | 详情 |
|------|------|------|
| loading | Skeleton 行 | Spin |
| empty | 引导文案 + readiness + 生成按钮 | "请从左侧选择一个 Story" |
| error | ErrorState + retry | ErrorState |
| discarded | 灰色样式 | 只读 + discarded 标签 |

---

## 8. Story / Version / Lifecycle 语义

### 8.1 核心规则

1. **UserStoryVersion 完全不可变**——创建后内容永不变
2. **`adopted_version_id` 是唯一事实源**——表示当前采用版本
3. **`is_adopted` 是派生字段**——由 adopted_version_id 计算
4. **不存在 `is_candidate`**——不将未采用版本称为"候选版本"
5. **不存在 `version_status` 或 `superseded`**
6. **新版本不自动 adopt**——manual edit 后需用户显式采用
7. **confirm 前必须已有 adopted version**
8. **用户可以重新采用历史版本**——adopted_version_id 可回退
9. **adopted 与 confirmed 是不同概念**——adopted 表示"当前采用哪个版本"，confirmed 表示 Story 状态

### 8.2 版本历史

版本历史显示在 Story 详情的「版本」Tab 中，使用 Ant Design `Timeline`。

每项显示：
- Version number（v1, v2, v3...）
- change_source（AI 生成 / 用户编辑 / AI refinement / 拆分 / 合并）
- 创建时间
- is_adopted 标记（当前采用版本高亮）
- source batch（如有）
- 操作按钮：
  - 「查看内容」— 更新详情面板显示该版本内容
  - 「与当前采用版本比较」— 打开 diff view（非 adopted 版本时可用）
  - 「采用此版本」— 显式 adopt（非 adopted 版本时可用）

### 8.3 Adopt

- 显式操作，调用 `adoptStoryVersion(storyId, versionId, expectedRowVersion)`
- 成功：刷新 Story（adopted_version_id 更新）和版本列表
- conflict：显示 banner "数据已被其他操作修改，已刷新"
- 不自动 confirm

### 8.4 Confirm / Discard

**Confirm:**
- 前置条件：Story 已有 adopted version
- 点击确认 → 二次确认 Modal → `confirmStory(storyId, expectedRowVersion)`
- 成功：Story status → confirmed

**Discard:**
- 二次确认 Modal："废弃后 Story 变为只读，确定？"
- 调用 `discardStory(storyId, expectedRowVersion)`
- 成功：Story status → discarded，详情区显示只读标记
- 第一批不实现 restore

---

## 9. Manual Edit

### 9.1 交互

1. 点击「编辑并创建新版本」→ 打开 Drawer（宽度 ~640px）
2. 表单预填当前 adopted version 内容
3. 明确提示："保存后会创建新版本（v{next}），不会覆盖当前版本"
4. 使用 React Hook Form + Zod 校验
5. 字段：
   - 标题（Input）
   - 用户角色（Input）
   - 目标（Input）
   - 业务价值（Input.TextArea）
   - 描述（Input.TextArea）
   - 验收标准（可增加/删除的文本列表，每项一个 Input）
   - 业务规则（可增加/删除的文本列表）
   - 假设（可增加/删除的文本列表）
   - 依赖（可增加/删除的文本列表）
   - 风险（可增加/删除的文本列表）
   - 优先级（Select）
   - "保存后立即采用此版本" 复选框（默认不勾选）
6. 提交流程：
   - `expected_row_version` 从当前 Story 获取
   - 调用 `editStory(storyId, formData, expectedRowVersion)`
   - 如果勾选"保存后立即采用"，再调用 `adoptStoryVersion`
   - 成功：关闭 Drawer，刷新 Story 和版本列表
   - 失败（conflict）：保留表单数据，显示 conflict banner
   - 失败（其他）：保留表单数据，显示错误信息
7. 关闭 Drawer 前如内容有变化，提示确认

### 9.2 限制

- 不实现富文本编辑器
- 不实现 Markdown 编辑器
- 列表字段使用简单 Input + 增加/删除按钮

---

## 10. Field Diff

### 10.1 展示

- 入口：版本历史中选择「与当前采用版本比较」
- 展示位置：Drawer（宽度 ~700px）或详情区域内切换视图
- 使用 Ant Design `Descriptions` 或自定义对比布局

### 10.2 结构

```
┌──────────────────────────────────────────┐
│ v2 (当前采用)  ← →  v4                     │
├──────────────────────────────────────────┤
│ 字段          │ v2        │ v4        │ 变化 │
│ 标题          │ 用户登录   │ 用户认证   │ 修改 │
│ 验收标准       │ - 手机号   │ - 手机号   │      │
│               │ - 邮箱     │ - 邮箱     │      │
│               │           │ - OAuth   │ +新增│
│ 业务规则       │ ...       │ (空)      │ -删除│
└──────────────────────────────────────────┘
```

- **added（绿色标记）:** 左侧无，右侧有
- **removed（红色标记）:** 左侧有，右侧无
- **changed（蓝色标记）:** 两侧不同
- left_is_adopted / right_is_adopted 在每项上方标注
- 数组字段以条目列表展示，逐项比较

### 10.3 限制

- 不做逐字 diff
- 当前 adopted version 自身不显示比较按钮
- 不做第三方 diff 库

---

## 11. Source References

### 11.1 Story 来源

Story 详情「来源」Tab 显示当前查看版本的来源追溯。

每条来源：
- field_name：字段名称
- source_type：user_message / project_document / requirement_version / ai_inference
- display_label：可读标签
- locator：文档引用位置
- is_inference：AI 推断标识
- available：来源是否可用

### 11.2 展示规则

- AI inference 明确标注"AI 推断"（紫色 tag）
- unavailable 标注"来源当前不可用"（灰色 + 删除线）
- 不显示内部存储路径
- 不显示完整项目文档
- 不创建文档预览
- 不实现 RAG
- 不自动重新获取来源

---

## 12. Frontend API Boundary

### 12.1 设计决策

**创建独立 `UserStoryAssistantApi` 接口。**

理由：
1. BrainstormAssistantApi 已有 22 个方法，不应继续膨胀；
2. Story domain 有独立的边界：readiness、generation、version、adopt、confirm；
3. 可以独立实现 Mock 和未来 Http adapter；
4. 页面通过独立 Provider/hook 使用；
5. 不修改既有 22 方法契约。

### 12.2 第一批方法（12 个）

| # | Method | Consumer | 说明 |
|---|--------|----------|------|
| 1 | `getGenerationReadiness(sessionId)` | ReadinessPanel, StoriesEmptyState | 获取生成准备度 |
| 2 | `generateStories(sessionId, params?)` | ReadinessPanel, StoriesEmptyState | 生成 User Stories |
| 3 | `listGenerationBatches(sessionId)` | StoriesHeader | 列出生成批次 |
| 4 | `listStories(sessionId)` | StoryList | 列出 Stories |
| 5 | `getStory(storyId)` | StoryDetail | 获取 Story 详情 |
| 6 | `listStoryVersions(storyId)` | VersionTab | 列出 Story 版本 |
| 7 | `getStoryVersion(storyId, versionId)` | VersionDetail, DiffView | 获取特定版本 |
| 8 | `compareStoryVersions(storyId, leftVid, rightVid)` | DiffView | 比较两个版本 |
| 9 | `adoptStoryVersion(storyId, versionId, expectedRowVersion)` | VersionTab, DetailActions | 采用特定版本 |
| 10 | `confirmStory(storyId, expectedRowVersion)` | DetailActions | 确认 Story |
| 11 | `discardStory(storyId, expectedRowVersion)` | DetailActions | 废弃 Story |
| 12 | `editStory(storyId, data, expectedRowVersion)` | EditDrawer | 手动编辑（创建新版本） |

**不在第一批的方法（Batch 2）:** regenerateAll, regenerateSelected, refine, split, merge, manualCreate。

每个方法都有明确的 UI 消费者，无空方法。

### 12.3 Provider

```typescript
// context.tsx (独立于 BrainstormApiProvider)
const StoryApiContext = createContext<UserStoryAssistantApi | null>(null);

export function StoryApiProvider({ children }: { children: ReactNode }) {
  const api = useRef<UserStoryAssistantApi>(
    createMockUserStoryAssistantApi('empty'),
  ).current;
  return <StoryApiContext.Provider value={api}>{children}</StoryApiContext.Provider>;
}

export function useStoryApi(): UserStoryAssistantApi {
  const ctx = useContext(StoryApiContext);
  if (!ctx) throw new Error('useStoryApi must be used within StoryApiProvider');
  return ctx;
}
```

Mock factory 和 scenario 类型独立导出，页面组件不直接访问。

### 12.4 Query Key 设计

```typescript
const readinessKey = (sessionId: string) => ['storyReadiness', sessionId] as const;
const batchesKey = (sessionId: string) => ['storyBatches', sessionId] as const;
const storiesKey = (sessionId: string) => ['stories', sessionId] as const;
const storyKey = (storyId: string) => ['story', storyId] as const;
const versionsKey = (storyId: string) => ['storyVersions', storyId] as const;
const versionKey = (storyId: string, versionId: string) => ['storyVersion', storyId, versionId] as const;
```

### 12.5 Mock

- 固定 UUID，固定时间戳
- 确定性场景：`'empty' | 'ready' | 'partial' | 'insufficient' | 'with-stories' | 'multi-version' | 'conflict'`
- 独立实例，`createMockUserStoryAssistantApi(scenario?)`
- 固定延迟 150ms
- 不引入 MSW，不新增依赖

### 12.6 Http Adapter

- 设计 DTO mapper 边界（`StoryDto → UserStoryDetailView` 等）
- 本轮不实现
- 不创建 not-implemented 占位文件
- 后续 Phase 10B1 Story Batch 完成 Mock 验证后再实现

---

## 13. View Models

### 13.1 第一批 View Model 定义

```typescript
// ── Generation Readiness ──
const readinessStatusSchema = z.enum(['ready', 'partial', 'insufficient']);
const generationReadinessViewSchema = z.object({
  sessionId: z.string().uuid(),
  status: readinessStatusSchema,
  confirmedCount: z.number().int(),
  aiSuggestedCount: z.number().int(),
  clarificationCount: z.number().int(),
  blockingReasons: z.array(z.string()),
});
type GenerationReadinessView = z.infer<typeof generationReadinessViewSchema>;

// ── Generation Batch ──
const batchStatusSchema = z.enum(['pending', 'running', 'completed', 'failed']);
const generationBatchViewSchema = z.object({
  id: z.string().uuid(),
  sessionId: z.string().uuid(),
  status: batchStatusSchema,
  storyCount: z.number().int(),
  createdAt: z.string(),
});
type GenerationBatchView = z.infer<typeof generationBatchViewSchema>;

// ── Story Summary ──
const storyStatusSchema = z.enum(['draft', 'confirmed', 'discarded']);
const userStorySummaryViewSchema = z.object({
  id: z.string().uuid(),
  sessionId: z.string().uuid(),
  storyNumber: z.number().int(),
  title: z.string(),
  status: storyStatusSchema,
  adoptedVersionNumber: z.number().int().nullable(),
  containsAssumptions: z.boolean(),
  createdAt: z.string(),
  updatedAt: z.string(),
});
type UserStorySummaryView = z.infer<typeof userStorySummaryViewSchema>;

// ── Story Detail ──
const userStoryDetailViewSchema = userStorySummaryViewSchema.extend({
  adoptedVersionId: z.string().uuid().nullable(),
  rowVersion: z.number().int(),
});
type UserStoryDetailView = z.infer<typeof userStoryDetailViewSchema>;

// ── Story Version ──
const changeSourceSchema = z.enum([
  'ai_generated', 'user_edit', 'ai_refinement', 'split', 'merge',
]);
const userStoryVersionViewSchema = z.object({
  id: z.string().uuid(),
  storyId: z.string().uuid(),
  versionNumber: z.number().int(),
  title: z.string(),
  userRole: z.string().nullable(),
  goal: z.string().nullable(),
  businessValue: z.string().nullable(),
  description: z.string().nullable(),
  acceptanceCriteria: z.array(z.string()),
  businessRules: z.array(z.string()),
  assumptions: z.array(z.string()),
  dependencies: z.array(z.string()),
  risks: z.array(z.string()),
  priority: z.string().nullable(),
  changeSource: changeSourceSchema,
  changeReason: z.string().nullable(),
  sourceBatchId: z.string().uuid().nullable(),
  isAdopted: z.boolean(),
  createdAt: z.string(),
});
type UserStoryVersionView = z.infer<typeof userStoryVersionViewSchema>;

// ── Field Diff ──
const changeTypeSchema = z.enum(['added', 'removed', 'changed']);
const userStoryFieldDiffViewSchema = z.object({
  fieldName: z.string(),
  leftValue: z.string().nullable(),
  rightValue: z.string().nullable(),
  changeType: changeTypeSchema,
  leftIsAdopted: z.boolean(),
  rightIsAdopted: z.boolean(),
});
type UserStoryFieldDiffView = z.infer<typeof userStoryFieldDiffViewSchema>;

// ── Source Reference ──
const userStorySourceRefViewSchema = z.object({
  fieldName: z.string(),
  sourceType: z.enum(['user_message', 'project_document', 'requirement_version', 'ai_inference']),
  displayLabel: z.string(),
  locator: z.string().nullable(),
  isInference: z.boolean(),
  available: z.boolean(),
});
type UserStorySourceRefView = z.infer<typeof userStorySourceRefViewSchema>;

// ── Operation Error ──
const storyErrorCodeSchema = z.enum([
  'SESSION_NOT_FOUND',
  'SESSION_NOT_READY',
  'SESSION_INSUFFICIENT',
  'GENERATION_ALREADY_ACTIVE',
  'STORY_NOT_FOUND',
  'STORY_DISCARDED',
  'STORY_ROW_VERSION_CONFLICT',
  'VERSION_NOT_FOUND',
  'VERSION_WRONG_STORY',
  'ALREADY_ADOPTED',
  'ADOPTED_VERSION_REQUIRED',
  'PROJECT_ACCESS_DENIED',
  'TEMPORARY_SESSION',
]);
type StoryErrorCode = z.infer<typeof storyErrorCodeSchema>;
```

**明确不含:** `is_candidate`、`version_status`、`superseded`、WorkOrder fields、export fields、Sprint fields。

---

## 14. State / Query Strategy

### 14.1 Query Hooks

| Hook | Query Key | Enabled | StaleTime |
|------|-----------|---------|-----------|
| `useReadiness(sessionId)` | `['storyReadiness', sessionId]` | `!!sessionId` | 15s |
| `useGenerationBatches(sessionId)` | `['storyBatches', sessionId]` | `!!sessionId` | 15s |
| `useStories(sessionId)` | `['stories', sessionId]` | `!!sessionId` | 15s |
| `useStory(storyId)` | `['story', storyId]` | `!!storyId` | 30s |
| `useStoryVersions(storyId)` | `['storyVersions', storyId]` | `!!storyId` | 15s |
| `useStoryVersion(storyId, versionId)` | `['storyVersion', storyId, versionId]` | `!!storyId && !!versionId` | 30s |

### 14.2 Mutation Hooks

| Hook | Mutation | On Success |
|------|----------|------------|
| `useGenerateStories()` | `generateStories(sessionId, params?)` | invalidate stories, batches, readiness |
| `useAdoptStoryVersion()` | `adoptStoryVersion(storyId, versionId, expectedRowVersion)` | invalidate story, versions |
| `useConfirmStory()` | `confirmStory(storyId, expectedRowVersion)` | invalidate story, stories |
| `useDiscardStory()` | `discardStory(storyId, expectedRowVersion)` | invalidate story, stories |
| `useEditStory()` | `editStory(storyId, data, expectedRowVersion)` | invalidate story, versions |

### 14.3 策略

- 第一批不做 optimistic update
- Mutation 成功后 invalidate 相关 query，触发重新获取
- Conflict 时显示区域内 banner，不静默覆盖
- Loading 状态使用 Ant Design `Spin` / `Skeleton`

---

## 15. Error Handling

### 15.1 错误码映射

| Error Code | 中文提示 | 处理 |
|------------|---------|------|
| `SESSION_NOT_FOUND` | 会话不存在 | 页面级 error |
| `SESSION_NOT_READY` | 会话尚未准备好生成 | 显示 readiness |
| `SESSION_INSUFFICIENT` | 信息不足 | 显示 blocking reasons |
| `GENERATION_ALREADY_ACTIVE` | 已有正在进行的生成任务 | 提示等待 |
| `STORY_NOT_FOUND` | Story 不存在 | 详情区 error |
| `STORY_DISCARDED` | Story 已废弃，只读 | 禁用操作 |
| `STORY_ROW_VERSION_CONFLICT` | 数据已被修改，已刷新 | 区域内 banner |
| `VERSION_NOT_FOUND` | 版本不存在 | 版本列表 error |
| `VERSION_WRONG_STORY` | 版本不属于此 Story | 操作拒绝 |
| `ALREADY_ADOPTED` | 已是当前采用版本 | 禁用按钮 |
| `ADOPTED_VERSION_REQUIRED` | 请先采用一个版本 | 禁用 confirm |
| `PROJECT_ACCESS_DENIED` | 无权访问 | 页面级 error |
| `TEMPORARY_SESSION` | 临时会话不支持 | 禁用操作 + tooltip |

### 15.2 显示策略

- 页面级错误：`Result` 组件
- 区域内错误：`AssistantStatusBanner`（复用现有组件）
- 操作级错误：对应操作按钮附近显示
- 不只用 toast

### 15.3 Mutation 错误恢复

- `editStory` 失败：保留表单数据，不关闭 Drawer
- `generateStories` 失败：显示错误 + 重试按钮
- `adoptStoryVersion` / `confirmStory` / `discardStory`：显示 banner

---

## 16. Accessibility

| 元素 | 要求 |
|------|------|
| 模式切换 Segmented | `aria-label="工作模式"` |
| Story 列表项 | `role="option"`, `aria-selected` |
| 当前选中 Story | `aria-current="true"` 或等价语义 |
| Edit Drawer | 焦点管理，关闭后返回触发按钮 |
| Confirm/Discard | 二次确认 Modal |
| Readiness 状态 | 文本 + 颜色，不只靠颜色 |
| Assumptions 标记 | 可被屏幕阅读器读取的文本标签 |
| Loading | `aria-live="polite"` |
| Adopted/Confirmed 状态 | 文字标签，不只用颜色 |
| Disabled 按钮 | `aria-disabled` + tooltip 说明原因 |
| 版本比较 | 可读的对比结构 |

---

## 17. Responsive Behavior

- **>= 1200px:** 对话模式下保持现有三栏（Chat + 分析面板），User Stories 模式下左右分栏
- **900–1200px:** Story 列表缩窄至 280px，详情区自适应
- **< 900px:** Story 列表全宽，选择 Story 后详情以 Drawer 展示
- 不做移动端专项开发

---

## 18. Batch 1 / Batch 2 Scope

### 18.1 Frontend Story Batch 1（本轮设计覆盖）

| 能力 | 状态 |
|------|------|
| Generation Readiness (ready/partial/insufficient) | ✅ |
| 显式生成 User Stories | ✅ |
| Generation pending/failed/retry | ✅ |
| Generation Batch 摘要 | ✅ |
| Story 列表 | ✅ |
| Story 详情 | ✅ |
| adopted version 展示 | ✅ |
| version history | ✅ |
| version field diff | ✅ |
| explicit adopt | ✅ |
| confirm Story | ✅ |
| discard Story | ✅ |
| manual edit | ✅ |
| 来源追溯 | ✅ |
| Mock-first adapter | ✅ |
| 错误和状态处理 | ✅ |
| 可访问性 | ✅ |
| AI refinement | ❌ Batch 2 |
| regenerate all | ❌ Batch 2 |
| regenerate selected | ❌ Batch 2 |
| split | ❌ Batch 2 |
| merge | ❌ Batch 2 |
| manual create | ❌ Batch 2 |
| 导出 | ❌ Phase 10B1-D |
| WorkOrder | ❌ 后续 Phase |

### 18.2 Frontend Story Batch 2（后续）

包含：AI refinement、regenerate all、regenerate selected、split、merge、manual create、多 Story 选择、更完整的来源追溯。

设计上预留扩展点：模式切换架构支持新增操作入口，API 接口可扩展方法，UI 组件已按列表/详情/版本分层。

---

## 19. Test Boundary

### 19.1 第一批测试范围

| # | 测试内容 | 类型 |
|---|---------|------|
| 1 | 模式切换（对话 ↔ User Stories） | 组件 |
| 2 | readiness ready 显示生成按钮 | 组件 |
| 3 | readiness partial 显示确认 Modal | 组件 |
| 4 | readiness insufficient 显示阻断信息 | 组件 |
| 5 | generate pending → success | 集成 |
| 6 | generate failure + retry | 集成 |
| 7 | Story 列表渲染 | 组件 |
| 8 | Story 详情渲染 | 组件 |
| 9 | adopted version 标识 | 组件 |
| 10 | version history 渲染 | 组件 |
| 11 | version diff 渲染 | 组件 |
| 12 | adopt version | 集成 |
| 13 | adopt conflict | 集成 |
| 14 | confirm Story | 集成 |
| 15 | discard Story | 集成 |
| 16 | manual edit 创建新版本 | 集成 |
| 17 | manual edit conflict 保留表单 | 集成 |
| 18 | project isolation 错误 | 组件 |
| 19 | temporary session 限制 | 组件 |
| 20 | accessibility names | 组件 |

### 19.2 测试文件

建议 2–3 个测试文件：

- `aiAssistantStories.test.tsx` — 模式切换、readiness、生成、Story CRUD
- `aiAssistantStoryVersions.test.tsx` — 版本历史、diff、adopt、edit
- 如果需要，合并为 2 个

### 19.3 不测

- 每个字段单独测试
- 每个错误码单独测试
- 大量 snapshot
- Playwright / E2E
- 后端 pytest
- 真实模型

---

## 20. Actual File Map（预计新增）

```
apps/web-react/src/features/ai-assistant/
├── api/
│   ├── story-interface.ts              — UserStoryAssistantApi 接口
│   ├── story-mock-fixtures.ts          — Mock 预置数据
│   ├── story-mock.ts                   — MockUserStoryAssistantApi + factory
│   └── story-errors.ts                 — StoryApiError + error codes
├── story-schemas.ts                    — Story View Model Zod schemas
├── story-labels.ts                     — Story 中文标签
├── story-context.tsx                   — StoryApiProvider + useStoryApi
├── story-hooks.ts                      — Story TanStack Query hooks
├── pages/
│   └── AssistantPage.tsx               — [修改] 添加模式切换
└── components/
    ├── ReadinessPanel.tsx              — readiness 状态 + 生成入口
    ├── ReadinessPanel.module.css
    ├── GenerationConfirmModal.tsx      — partial acknowledgment Modal
    ├── StoryWorkspace.tsx              — User Stories 模式主容器
    ├── StoryWorkspace.module.css
    ├── StoryListPanel.tsx              — Story 列表（左栏）
    ├── StoryListPanel.module.css
    ├── StoryDetailPanel.tsx            — Story 详情（右栏）
    ├── StoryDetailPanel.module.css
    ├── StoryVersionTimeline.tsx        — 版本历史时间线
    ├── StoryVersionDiff.tsx            — 版本对比
    ├── StoryEditDrawer.tsx             — 编辑 Drawer
    ├── StorySourceRefs.tsx             — 来源追溯
    └── StoryStatusBanner.tsx           — 错误/状态横幅（复用 AssistantStatusBanner）

apps/web-react/src/test/
└── aiAssistantStories.test.tsx         — Story 相关测试
```

---

## 21. Implementation Plan Handoff

建议后续实施拆为两个计划。

### Plan 1: Phase 10B1 Frontend Story Batch 1 Foundation（5 Tasks）

1. **Task 1:** View Model、Story API interface、Mock adapter、Provider、hooks
2. **Task 2:** AssistantPage 模式切换、ReadinessPanel、GenerationConfirmModal、GenerationBatch 摘要
3. **Task 3:** StoryWorkspace、StoryListPanel、StoryDetailPanel（内容 Tab）、StorySourceRefs
4. **Task 4:** StoryVersionTimeline、StoryVersionDiff、adopt、confirm、discard、lifecycle
5. **Task 5:** StoryEditDrawer、状态完善、accessibility、全量测试、质量门

### Plan 2: Phase 10B1 Frontend Story Batch 2 Advanced Operations

以后再规划：AI refinement、regenerate、split、merge、manual create。

---

## 22. Out of Scope

- Phase 10B1-D 导出（Markdown/TXT/XLSX）
- WorkOrder 创建和分组
- 多 Story 批量操作
- drag-and-drop 排序
- Story Points、Sprint、Assignee
- 实时协作
- 移动端专项
- 富文本编辑器
- 真实 HTTP adapter
- 后端修改

---

## 23. Self-Review Checklist

- [x] 不破坏 Chat-first
- [x] 用户必须显式生成 Story
- [x] readiness 三态完整
- [x] partial acknowledgment 明确
- [x] insufficient 硬阻断
- [x] UserStoryVersion 不可变
- [x] adopted_version_id 单一事实源
- [x] 无 is_candidate
- [x] adopted 与 confirmed 分离
- [x] 可以重新采用历史版本
- [x] manual edit 创建新版本
- [x] 新版本不自动 adopt
- [x] Story 工作区空间足够
- [x] 不把全部能力塞入右侧窄栏
- [x] 第一批不包含 refinement/regenerate/split/merge
- [x] 不包含导出
- [x] 不包含 WorkOrder
- [x] 不修改 BrainstormAssistantApi 22 方法
- [x] 独立 UserStoryAssistantApi 方法都有消费者（12 个）
- [x] View Model 与 DTO 解耦
- [x] Mock deterministic
- [x] 不创建 Http 占位
- [x] 不新增依赖
- [x] 不修改现有代码
- [x] 不修改后端
- [x] 无 TBD/TODO/占位符
- [x] 设计可拆成两个实施计划
