# ReqPilot Phase 10B1 Frontend Foundation 设计规格

## 1. 文档目的与状态

本文档定义 Phase 10B1 Frontend Foundation 的完整前端设计，是 Phase 10B1-F 的前置子阶段。

文档性质：正式设计规格。本轮只创建设计文档，不编写 React 代码、不修改后端、不修改 API、不创建 Migration、不安装或升级依赖、不修改 lockfile。

### 1.1 基线与并行规则

| 项目 | 值 |
|------|-----|
| 主仓库 | `D:/开发/reqpilot` |
| 前端 worktree | `D:/开发/reqpilot-phase10b1-frontend` |
| 前端 branch | `phase-10b1-frontend-foundation` |
| 创建基线 | `9f8917c` |
| 后端 worktree | `D:/开发/reqpilot-phase10b1` |
| 后端 branch | `phase-10b1-ai-requirement-assistant` |

并行隔离规则：

- 前端 branch 从 `9f8917c` 创建，不等待后端 10B1-B 完成；
- 前端不修改后端文件，后端不修改 React 文件；
- 前端只使用 mock adapter，后续通过 API adapter 接入后端稳定契约；
- 两个 Session 不操作同一目录；
- 不直接 merge 当前后端开发中间 commit；
- 整合前先确定共同基线，冲突由后续集成 Session 处理；
- 本轮不执行 merge、rebase、cherry-pick 或 push。

---

## 2. Frontend Foundation 定位

### 2.1 目标

在后端 10B1-B～E 仍在开发期间，先完成 AI 需求助手的：

- 页面骨架、导航入口、布局；
- 全部 UI 状态（loading / empty / error / pending / success / conflict）；
- mock 交互（会话管理、对话、结构化结论、上下文选择）；
- TypeScript domain view model；
- API adapter 边界（MockBrainstormAssistantApi → 后续 HttpBrainstormAssistantApi）；
- 后续模块插槽（User Story / 导出 / WorkOrder，仅占位）。

### 2.2 与正式 10B1-F 的关系

Frontend Foundation 不是完整的 10B1-F。正式 10B1-F 仍负责：

- 接入稳定后端 API；
- streaming（SSE）；
- User Story 完整功能；
- 中文导出（Markdown / TXT / XLSX）；
- WorkOrder 创建与快照；
- 联合 UAT；
- 最终封板。

---

## 3. 方案比较与推荐

### 3.1 方案 A：等待后端全部完成后再开发前端

优点：

- API 稳定，无需 mock adapter 维护。

缺点：

- 页面出现晚，无法并行；
- 联调风险集中到最后阶段；
- 布局和交互验证延迟，后端验收时无前端对照。

### 3.2 方案 B：Mock-first + API Adapter 并行开发（推荐）

优点：

- 当前即可开发页面骨架和完整交互演示；
- 与后端完全隔离，不依赖未稳定 API；
- 后续只替换 adapter 实现，页面组件不整体重写；
- 能提前验证双栏布局、状态流转和交互细节；
- 降低最终联调压力。

缺点：

- 需要维护 View Model 和 adapter 接口；
- 后端契约变化时需调整 mapping 层。

### 3.3 方案 C：根据后端计划直接猜测 API 并开发真实 client

优点：

- 初期看似开发速度快。

缺点：

- 容易绑定未稳定 API，前端类型可能复制后端内部结构；
- 返工和冲突风险高；
- 后端 API 调整时前端大面积重写。

### 3.4 推荐

**方案 B：Mock-first + API Adapter**。

理由：与后端 10B1-B 并行开发、隔离风险、后续 adapter 替换成本可控、提前发现交互问题。

---

## 4. 实际 React 架构基线

以下基于实际仓库 `apps/web-react/` 的完整源码审计。

### 4.1 目录结构

```
apps/web-react/
├── src/
│   ├── api/
│   │   └── client.ts                    # 统一 fetch 封装（ApiError / ConnectionError）
│   ├── app/
│   │   ├── App.tsx                      # 根组件
│   │   ├── providers.tsx                # QueryClient + Antd + Router + ProjectProvider
│   │   └── router.tsx                   # 路由注册（含 /ai-assistant → MigrationPlaceholder）
│   ├── components/
│   │   ├── EmptyState.tsx               # 空状态组件
│   │   ├── ErrorState.tsx               # 错误状态组件
│   │   ├── LoadingState.tsx             # 加载状态组件
│   │   ├── PageHeader.tsx               # 页面标题栏
│   │   └── StatusTag.tsx                # 状态标签
│   ├── features/
│   │   ├── projects/                    # 项目 feature
│   │   │   ├── api.ts                   # API 调用（fetch → Zod parse）
│   │   │   ├── context.tsx              # ProjectProvider + useProjectContext
│   │   │   ├── hooks.ts                 # TanStack Query hooks
│   │   │   ├── schemas.ts              # Zod schema + 类型导出
│   │   │   ├── pages/
│   │   │   │   └── ProjectCenterPage.tsx
│   │   │   └── components/
│   │   │       ├── CreateProjectDialog.tsx
│   │   │       ├── EditProjectDialog.tsx
│   │   │       └── ProjectCard.tsx
│   │   ├── documents/                   # 文档 feature
│   │   ├── requirements/                # 需求 feature
│   │   ├── reviews/                     # 评审 feature
│   │   ├── evaluation/                  # 评估 feature
│   │   └── work-orders/                 # 工作单 feature（含 lifecycle-*）
│   ├── layouts/
│   │   ├── AppShell.tsx                 # 固定 sidebar + 顶部栏 + Outlet
│   │   ├── ProjectContextBar.tsx        # 顶部项目上下文栏
│   │   └── SidebarNavigation.tsx        # 左侧导航菜单
│   ├── lib/
│   │   ├── formatErrors.ts             # 表单校验错误格式化
│   │   ├── labels.ts                    # 集中中英文标签映射
│   │   └── statusStyles.ts             # 状态颜色样式映射
│   ├── pages/
│   │   └── MigrationPlaceholder.tsx     # 迁移占位页面
│   ├── styles/
│   │   ├── globals.css                  # 全局样式
│   │   ├── theme.ts                     # Ant Design ThemeConfig
│   │   └── tokens.css                   # CSS 自定义属性（设计 Token）
│   ├── test/
│   │   ├── setup.ts                     # @testing-library/jest-dom
│   │   ├── testUtils.tsx                # createTestWrapper（MemoryRouter + QueryClient）
│   │   └── *.test.tsx                   # 按 feature 的测试文件
│   └── main.tsx
├── index.html
├── package.json
├── pnpm-lock.yaml
├── tsconfig.json                        # strict: true
├── tsconfig.node.json
├── vite.config.ts                       # proxy /api → localhost:8002
├── vitest.config.ts                     # jsdom + globals
└── eslint.config.js                     # typescript-eslint + react-hooks
```

### 4.2 技术栈

| 层 | 技术 |
|----|------|
| UI 库 | Ant Design 5.22+ (`antd`) |
| 图标 | `@ant-design/icons` 5.6+ |
| 路由 | React Router DOM 6.28+ |
| 服务端状态 | TanStack Query 5.62+ |
| 表单 | React Hook Form 7.54+ + Zod 3.24+ resolver |
| Schema 校验 | Zod 3.24+ |
| HTTP | 原生 fetch（`src/api/client.ts`） |
| CSS | CSS Modules + CSS Custom Properties |
| 构建 | Vite 6.0+ |
| 测试 | Vitest 2.1+ + React Testing Library 16.1+ |
| 类型 | TypeScript 5.6 strict |
| Lint | ESLint 9.16+ |
| 包管理 | pnpm |

### 4.3 关键模式

**Feature 组织结构**：每个 feature 目录包含 `api.ts`（API 调用 + Zod parse）、`hooks.ts`（TanStack Query hooks）、`schemas.ts`（Zod schema + `z.infer` 类型导出）、`pages/`（页面组件）、`components/`（子组件）。

**API 调用模式**：
```
apiClient.get<unknown[]>(path) → raw.map(item => schema.parse(item))
apiClient.post<unknown>(path, body) → schema.parse(raw)
```
API client 返回 `unknown`，feature 层用 Zod parse 校验并返回类型安全数据。

**Query key 模式**：使用 `as const` 数组，内联定义在 hooks 文件顶部：
```typescript
const workOrdersKey = (projectId: string) => ['workOrders', projectId] as const;
```

**Mutation 模式**：`useMutation` + `queryClient.invalidateQueries` / `setQueryData`。

**Project context**：React Context + localStorage 持久化选中项目 ID。

**布局模式**：`AppShell` 使用 Ant Design `Layout`（fixed Sider + Header + scrollable Content），通过 `<Outlet />` 渲染子路由。

**导航模式**：`SidebarNavigation` 使用 Ant Design `Menu`，以 `location.pathname` 作为 `selectedKeys`，`navigate(key)` 切换页面。

**状态组件**：`LoadingState`、`EmptyState`、`ErrorState` 为共享组件，各页面按需使用。

**标签映射**：`lib/labels.ts` 集中管理后端枚举 → 中文映射，`lib/statusStyles.ts` 管理状态 → 颜色/标签映射。

**测试模式**：`createTestWrapper` 提供 MemoryRouter + QueryClient + ProjectProvider 三件套，测试文件按 feature 命名。

### 4.4 当前 AI 需求助手路由状态

路由已注册 `path="/ai-assistant"`，当前渲染 `MigrationPlaceholder`（显示"该功能正在从 Streamlit 迁移至 React"）。

菜单项已在「工作台」分组中注册「AI 需求助手」（key: `/ai-assistant`，icon: `RobotOutlined`）。

---

## 5. 页面入口设计

### 5.1 两个入口

**入口一**：工作台 → AI 需求助手
- 菜单项已存在：`SidebarNavigation.tsx:23`
- 路由已注册：`router.tsx:28`（当前指向 MigrationPlaceholder）
- 替换为 `AssistantPage`

**入口二**：项目页面 → 用 AI 分析需求
- 项目中心页面内增加入口按钮
- 点击后携带 `project_id` 导航到 AI 需求助手

### 5.2 URL 设计

| 模式 | URL | project_id 传递 |
|------|-----|-----------------|
| 临时模式 | `/ai-assistant` | 无 |
| 项目模式 | `/ai-assistant?project_id=<uuid>` | query param |

两种模式进入同一个 `AssistantPage` 组件。页面根据 `project_id` query param 的有无决定初始化模式。

### 5.3 returnTo 行为

- 从项目页面入口进入时，URL 携带 `?project_id=xxx&returnTo=/projects`；
- 页面顶部"返回"按钮使用 `returnTo` 回退；
- 无 `returnTo` 时默认返回 `/projects`。

### 5.4 项目切换约束

- 顶部 `ProjectContextBar` 的"切换项目"操作不改变已绑定的 AI 助手会话；
- 已绑定项目会话的 `project_id` 不可变；
- 用户在 AI 助手页面内通过顶部切换项目时，提示"当前会话已绑定项目「X」，切换项目将创建新会话"，用户确认后导航到新项目会话或临时会话。

---

## 6. 页面整体布局

### 6.1 布局结构

AI 需求助手页面使用独立双栏布局，在 AppShell 的 `<Outlet />` 区域内：

```
AI 需求助手页面
├─ 会话侧栏（SessionSidebar）
│   ├─ 模式标识（临时/项目名）
│   ├─ 新建临时会话按钮
│   ├─ 搜索框
│   └─ 会话列表（SessionList）
├─ 页面主体
│   ├─ 页面顶部栏（AssistantHeader）
│   │   ├─ 会话标题
│   │   ├─ 模式标签
│   │   ├─ 归档状态
│   │   └─ 操作按钮（重命名、归档/恢复、删除）
│   ├─ 左侧对话工作区（ConversationPanel）
│   │   ├─ 消息列表（MessageList）
│   │   └─ 消息输入框（MessageComposer）
│   └─ 右侧分析工作区
│       ├─ Tab：结构化结论（StructuredConclusionPanel）[默认]
│       ├─ Tab：上下文选择（ContextSelectionPanel）
│       ├─ Tab：User Stories [占位，默认隐藏]
│       └─ 底部操作栏
│           ├─ 导出 [占位，disabled]
│           └─ 创建 WorkOrder [占位，disabled]
```

### 6.2 宽屏 / 窄屏自适应

- 宽屏（>= 1200px）：左侧会话侧栏 280px + 对话区 flex: 1 + 右侧分析区 420px；
- 中等宽度（900～1200px）：右侧分析区缩窄至 360px；
- 较窄窗口（< 900px）：右侧分析区折叠为底部 Drawer，通过浮动按钮唤出；
- 不要求移动端专项设计。

### 6.3 布局约束

- 不改变 AppShell 的全局 sidebar + header 布局；
- 会话侧栏在 AssistantPage 内部，与全局侧栏独立；
- 右侧分析区与左侧对话区独立滚动。

---

## 7. 会话侧栏（SessionSidebar）

### 7.1 当前可实现交互

| 交互 | mock 行为 |
|------|----------|
| 会话列表 | 从 MockBrainstormAssistantApi 获取 |
| 排序 | 按最近更新时间降序 |
| 临时/项目模式标识 | 临时会话显示「临时探索」tag，项目会话显示项目名称 |
| active / archived 分组 | active 会话在上方，archived 在折叠分组中 |
| 标题搜索 | 前端过滤 |
| 新建临时会话 | 调用 mock adapter，创建后加入列表并选中 |
| 选择会话 | 更新当前 session state，加载消息和结论 |
| 修改标题 | inline 编辑或 dialog，调用 mock adapter |
| 归档 | 二次确认后调用 mock adapter |
| 恢复 | 从 archived 分组恢复到 active |
| 删除确认 | 弹出确认框，确认后调用 mock adapter |
| 空状态 | `EmptyState` 组件（"暂无会话，点击上方按钮创建"） |
| 加载中 | `LoadingState` 组件 |
| 错误 | `ErrorState` 组件 + 重试按钮 |

### 7.2 不实现

- 文件夹、标签、多选、批量操作；
- 分享、多人协作。

---

## 8. 对话工作区（ConversationPanel）

### 8.1 消息类型

| 消息类型 | 展示形式 | 来源 |
|---------|---------|------|
| 用户消息 | 右侧气泡，显示文本内容 | UserMessageView |
| AI 消息 | 左侧气泡，显示 Markdown 文本 | AssistantMessageView |
| 系统提示 | 居中浅色文字（如"会话已归档"） | 组件内部状态 |

### 8.2 当前可实现 UI 状态

| 状态 | 实现方式 |
|------|---------|
| 空会话欢迎 | 居中展示欢迎文案 + 建议输入 |
| 用户消息展示 | 气泡组件 |
| AI 消息展示 | 气泡组件 + 基础 Markdown 渲染 |
| 输入框 | Ant Design `Input.TextArea` |
| 发送按钮 | 有内容时启用，无内容时 disabled |
| 停止生成按钮 | 仅在 processing 时显示，点击调用 `cancelRun()` |
| 处理中 | AI 气泡显示 typing 动画，输入框 disabled |
| 重试 | 失败消息旁显示"重试"按钮 |
| 消息失败 | 气泡标红 + 错误摘要 |
| 结构化整理失败提示 | 消息下方 banner："本轮结论整理失败"，含"重新整理"按钮 |
| 本轮临时上下文提示 | 消息顶部小字标注"本轮临时追加：X；排除：Y" |

### 8.3 输入框规则

- Enter 发送，Shift+Enter 换行；
- 空内容时发送按钮 disabled；
- 处理中时输入框 disabled；
- 归档会话时输入框 disabled 并提示"会话已归档，只读"。

### 8.4 不实现

- 真实模型调用、真实 streaming、SSE、WebSocket；
- Markdown 高级渲染（代码高亮、Mermaid 图表）；
- 附件上传、语音输入；
- 自动滚动复杂优化（使用基础 `scrollIntoView`）。

---

## 9. 结构化结论面板（StructuredConclusionPanel）

### 9.1 分类维度

对应 Phase 10B1 设计中的 15 个 ConclusionCategory：

| 维度 | 中文标签 | ConclusionCategory |
|------|---------|-------------------|
| 用户角色 | 用户角色 | user_role |
| 用户目标 | 用户目标 | user_goal |
| 业务价值 | 业务价值 | business_value |
| 使用场景 | 使用场景 | scenario |
| 范围内 | 范围内 | in_scope |
| 范围外 | 范围外 | out_of_scope |
| 业务规则 | 业务规则 | business_rule |
| 异常路径 | 异常路径 | exception_path |
| 约束 | 约束 | constraint |
| 依赖 | 依赖 | dependency |
| 风险 | 风险 | risk |
| 假设 | 假设 | assumption |
| 待澄清问题 | 待澄清问题 | clarification_question |
| 讨论结论 | 讨论结论 | discussion_conclusion |
| 生成准备度 | User Story 生成准备度 | story_readiness |

### 9.2 条目状态

| 状态 | 中文标签 | ConclusionItemStatus |
|------|---------|---------------------|
| 已确认 | 已确认 | confirmed |
| AI 建议 | AI 建议 | ai_suggested |
| 待澄清 | 待澄清 | needs_clarification |

### 9.3 交互外壳

| 交互 | UI 行为 | mock 实现 |
|------|--------|----------|
| 展开/收起分类 | 点击分类标题折叠/展开该分类下的条目 | 纯前端 state |
| 确认 | ai_suggested → confirmed，发送 confirmConclusion() | mock adapter 更新状态 |
| 编辑 | 弹出编辑 Drawer/Modal，修改文本内容 | mock adapter 保存 |
| 废弃 | 弹出确认框，确认后条目标记为 discarded | mock adapter 标记 |
| 查看来源 | 弹出 SourceReferenceList Drawer | mock 返回来源列表 |
| 查看修订历史 | 弹出 RevisionHistoryDrawer | mock 返回修订列表 |
| 采用 AI 建议 | 对 confirmed 条目的 AI 修改提案，点击采用 | mock adapter adoptRevision() |
| 拒绝 AI 建议 | 对 confirmed 条目的 AI 修改提案，点击拒绝 | mock adapter rejectRevision() |
| 解决待澄清项 | 用户填写回复，状态变为 confirmed 或保留 | mock adapter resolveClarification() |
| optimistic conflict | 版本冲突时显示 banner："数据已被其他操作修改，已刷新" | mock 模拟冲突场景 |

### 9.4 结论保护规则

- `confirmed` 状态条目：AI 不能静默覆盖；
- AI 提议修改 confirmed 条目时：创建 Revision（`ai_suggested`），用户选择 adopt 或 reject；
- `needs_clarification` 条目：不能作为确定事实参与后续操作。

### 9.5 组件拆分

按职责拆分为：

- `StructuredConclusionPanel`：面板容器 + 分类分组逻辑；
- `ConclusionCategorySection`：单个分类的折叠区；
- `ConclusionItemCard`：单条结论卡片（标题、内容、状态标签、操作按钮）；
- `SourceReferenceList`：来源引用列表（Drawer 内展示）；
- `RevisionHistoryDrawer`：修订历史侧边抽屉。

---

## 10. 上下文选择面板（ContextSelectionPanel）

### 10.1 当前 UI 支持

| 区域 | 内容 |
|------|------|
| 项目基础信息 | 项目名称、描述（只读展示） |
| 已选文档 | 列表展示：文档名称 + 版本号，支持移除 |
| 已选 RequirementVersion | 列表展示：Requirement 标题 + 版本号，支持移除 |
| 添加文档 | 搜索/选择项目文档和版本，调用 addContextSelection() |
| 添加 Requirement | 选择正式 Requirement 版本，调用 addContextSelection() |
| 默认上下文 | 标注"默认上下文"，与临时上下文区分 |
| 本轮临时追加 | 标注"仅本轮"，有效期一个 turn |
| 本轮临时排除 | 标注"本轮排除"，该文档在本轮不送模型 |
| 临时 Session 禁止 | 显示提示"临时会话不支持选择项目资料" |
| 来源当前不可用 | 文档/版本被删除后显示"来源当前不可用" |

### 10.2 不实现

- 全项目自动扫描、RAG 搜索、Qdrant 检索；
- 文档内容全文预览；
- 历史影响分析。

---

## 11. 状态反馈矩阵

### 11.1 全局状态

| 状态 | 展示方式 | 位置 |
|------|---------|------|
| initial loading | `LoadingState` fullPage | 页面主体 |
| skeleton | Ant Design `Skeleton` | 各面板 |
| generic server error | `ErrorState` + 重试 | 页面主体 |

### 11.2 会话侧栏状态

| 状态 | 展示方式 |
|------|---------|
| 列表加载中 | `Spin` |
| 列表为空 | `EmptyState`（"暂无会话"） |
| 列表加载失败 | `ErrorState` + 重试 |
| 删除确认 | Ant Design `Modal.confirm` |

### 11.3 对话区状态

| 状态 | 展示方式 |
|------|---------|
| 空会话 | 欢迎文案 + 建议输入 |
| 消息加载中 | `Skeleton` 占位 |
| 消息加载失败 | `ErrorState` + 重试 |
| AI 处理中 | typing 动画 + "正在思考…" |
| AI 结构化整理中 | "正在整理结论…" banner |
| structured update failed | banner "本轮结论整理失败" + "重新整理" 按钮 |
| retrying | 按钮显示 loading spinner |
| 消息被取消 | "已取消生成" 标注 |
| 归档会话 | 顶部 banner "此会话已归档，只读" |
| 项目访问被拒 | `Result` status="403" |

### 11.4 结论面板状态

| 状态 | 展示方式 |
|------|---------|
| 无结论 | `EmptyState`（"AI 尚未生成结构化结论"） |
| 部分分类为空 | 该分类折叠区显示"暂无内容" |
| stale conflict | banner "数据已刷新"，不丢用户编辑 |
| optimistic conflict | banner + 回滚提示 |

### 11.5 上下文面板状态

| 状态 | 展示方式 |
|------|---------|
| 临时会话 | 提示 + 禁用添加按钮 |
| 来源不可用 | Tag "来源当前不可用" + tooltip |

---

## 12. TypeScript Domain View Model

### 12.1 View Model 定义

以下 view model 是前端稳定类型，不等同于后端 ORM 或数据库结构。所有类型在 `src/features/ai-assistant/schemas.ts` 中定义。

```typescript
// ── Session ──

export const assistantSessionViewSchema = z.object({
  id: z.string().uuid(),
  title: z.string(),
  mode: z.enum(['temporary', 'project']),
  projectId: z.string().uuid().nullable(),
  projectName: z.string().nullable(),
  status: z.enum(['active', 'archived']),
  messageCount: z.number().int(),
  createdAt: z.string(),
  updatedAt: z.string(),
});
export type AssistantSessionView = z.infer<typeof assistantSessionViewSchema>;

// ── Message ──

export const assistantMessageViewSchema = z.object({
  id: z.string().uuid(),
  sessionId: z.string().uuid(),
  role: z.enum(['user', 'assistant', 'system']),
  content: z.string(),
  status: z.enum(['complete', 'partial', 'failed', 'cancelled']),
  structuredExtractionStatus: z.enum([
    'not_applicable', 'processing', 'succeeded', 'failed',
  ]).nullable(),
  turnContextNote: z.string().nullable(),
  createdAt: z.string(),
});
export type AssistantMessageView = z.infer<typeof assistantMessageViewSchema>;

// ── Conclusion ──

const conclusionCategorySchema = z.enum([
  'user_role', 'user_goal', 'business_value', 'scenario',
  'in_scope', 'out_of_scope', 'business_rule', 'exception_path',
  'constraint', 'dependency', 'risk', 'assumption',
  'clarification_question', 'discussion_conclusion', 'story_readiness',
]);

const conclusionItemStatusSchema = z.enum([
  'confirmed', 'ai_suggested', 'needs_clarification',
]);

export const conclusionItemViewSchema = z.object({
  id: z.string().uuid(),
  sessionId: z.string().uuid(),
  category: conclusionCategorySchema,
  content: z.string(),
  status: conclusionItemStatusSchema,
  rowVersion: z.number().int(),
  proposedChange: z.object({
    id: z.string().uuid(),
    proposedContent: z.string(),
    proposedStatus: conclusionItemStatusSchema,
    reason: z.string().nullable(),
  }).nullable(),
  sourceRefs: z.array(z.object({
    type: z.enum(['user_message', 'project_document', 'requirement_version', 'ai_inference']),
    reference: z.string(),
    label: z.string(),
    available: z.boolean(),
  })),
  createdAt: z.string(),
  updatedAt: z.string(),
});
export type ConclusionItemView = z.infer<typeof conclusionItemViewSchema>;

// ── Conclusion Revision ──

export const conclusionRevisionViewSchema = z.object({
  id: z.string().uuid(),
  conclusionItemId: z.string().uuid(),
  previousContent: z.string(),
  previousStatus: conclusionItemStatusSchema,
  newContent: z.string(),
  newStatus: conclusionItemStatusSchema,
  source: z.enum(['ai_delta', 'user_edit', 'user_confirm', 'ai_proposal']),
  createdAt: z.string(),
});
export type ConclusionRevisionView = z.infer<typeof conclusionRevisionViewSchema>;

// ── Context Selection ──

export const contextSelectionViewSchema = z.object({
  id: z.string().uuid(),
  sessionId: z.string().uuid(),
  contextType: z.enum(['document_version', 'requirement_version']),
  resourceId: z.string(),
  resourceLabel: z.string(),
  isDefault: z.boolean(),
  isTempAdded: z.boolean(),
  isTempExcluded: z.boolean(),
  available: z.boolean(),
});
export type ContextSelectionView = z.infer<typeof contextSelectionViewSchema>;

// ── Turn ──

export const brainstormTurnViewSchema = z.object({
  id: z.string().uuid(),
  sessionId: z.string().uuid(),
  userMessage: assistantMessageViewSchema,
  assistantMessage: assistantMessageViewSchema.nullable(),
  conclusionDeltaIds: z.array(z.string().uuid()),
  status: z.enum(['pending', 'running', 'completed', 'failed', 'cancelled']),
  createdAt: z.string(),
});
export type BrainstormTurnView = z.infer<typeof brainstormTurnViewSchema>;

// ── Skill Run ──

export const skillRunViewSchema = z.object({
  id: z.string().uuid(),
  turnId: z.string().uuid(),
  skillName: z.string(),
  skillVersion: z.string(),
  status: z.enum(['running', 'completed', 'failed']),
  structuredOutputValid: z.boolean().nullable(),
  createdAt: z.string(),
});
export type SkillRunView = z.infer<typeof skillRunViewSchema>;

// ── API Conflict ──

export const apiConflictViewSchema = z.object({
  code: z.string(),
  message: z.string(),
  currentRowVersion: z.number().int().nullable(),
});
export type ApiConflictView = z.infer<typeof apiConflictViewSchema>;
```

### 12.2 View Model 与后端 DTO 边界

- View Model 在前端 `schemas.ts` 中独立定义；
- 后续 HttpBrainstormAssistantApi 中增加 DTO → View Model adapter 层；
- 页面组件只依赖 View Model，不导入后端 DTO 类型；
- View Model 字段名使用 camelCase（前端惯例），后端 snake_case 映射在 adapter 层处理。

---

## 13. BrainstormAssistantApi 接口

### 13.1 接口定义

接口定义在 `src/features/ai-assistant/api/interface.ts`：

```typescript
import type {
  AssistantSessionView,
  AssistantMessageView,
  ConclusionItemView,
  ConclusionRevisionView,
  ContextSelectionView,
  BrainstormTurnView,
  ApiConflictView,
} from '../schemas';

export interface BrainstormAssistantApi {
  // ── Sessions ──
  listSessions(params: { projectId?: string; search?: string }): Promise<AssistantSessionView[]>;
  createTemporarySession(): Promise<AssistantSessionView>;
  getSession(sessionId: string): Promise<AssistantSessionView>;
  renameSession(sessionId: string, title: string): Promise<AssistantSessionView>;
  archiveSession(sessionId: string): Promise<AssistantSessionView>;
  restoreSession(sessionId: string): Promise<AssistantSessionView>;
  deleteSession(sessionId: string): Promise<void>;

  // ── Messages ──
  listMessages(sessionId: string): Promise<AssistantMessageView[]>;
  sendTurn(sessionId: string, content: string, contextOverrides?: {
    tempAddIds?: string[];
    tempExcludeIds?: string[];
  }): Promise<BrainstormTurnView>;
  cancelRun(sessionId: string, turnId: string): Promise<void>;
  retryStructuredExtraction(sessionId: string, turnId: string): Promise<BrainstormTurnView>;

  // ── Conclusions ──
  listConclusions(sessionId: string): Promise<ConclusionItemView[]>;
  confirmConclusion(sessionId: string, itemId: string, expectedRowVersion: number): Promise<ConclusionItemView>;
  editConclusion(sessionId: string, itemId: string, content: string, expectedRowVersion: number): Promise<ConclusionItemView>;
  discardConclusion(sessionId: string, itemId: string, expectedRowVersion: number): Promise<void>;
  listRevisions(sessionId: string, itemId: string): Promise<ConclusionRevisionView[]>;
  adoptRevision(sessionId: string, itemId: string, revisionId: string, expectedRowVersion: number): Promise<ConclusionItemView>;
  rejectRevision(sessionId: string, itemId: string, revisionId: string): Promise<void>;
  resolveClarification(sessionId: string, itemId: string, resolution: string, expectedRowVersion: number): Promise<ConclusionItemView>;

  // ── Context ──
  listContextSelections(sessionId: string): Promise<ContextSelectionView[]>;
  addContextSelection(sessionId: string, params: {
    contextType: 'document_version' | 'requirement_version';
    resourceId: string;
  }): Promise<ContextSelectionView>;
  removeContextSelection(sessionId: string, selectionId: string): Promise<void>;
}
```

### 13.2 MockBrainstormAssistantApi

`MockBrainstormAssistantApi` 实现在 `src/features/ai-assistant/api/mock.ts`。

关键约束：

- 所有数据存储在内存 Map 中，确定性 mock；
- 不依赖当前时间（使用固定时间戳）；
- 不使用随机数（使用固定 UUID 和序号）；
- 模拟延迟 200～500ms（使用固定延迟 300ms）；
- 支持模拟关键错误（conflict、not found、access denied 等）；
- mock data 不散落在组件中，统一在 mock adapter 中管理。

### 13.3 HttpBrainstormAssistantApi（占位）

`HttpBrainstormAssistantApi` 在 `src/features/ai-assistant/api/http.ts` 中占位定义，返回 `Promise.reject(new Error('Not implemented'))`。

Frontend Foundation 阶段不实现真实 HTTP 调用。后续 10B1-B 联调时：

1. 根据后端 OpenAPI 建立 DTO schema；
2. 实现 DTO → View Model adapter 函数；
3. HttpBrainstormAssistantApi 调用 `apiClient` + DTO schema parse + adapter 转换；
4. 替换注入的 adapter 实现，页面组件不整体重写。

### 13.4 API Adapter 注入

使用 React Context 注入 adapter：

```typescript
// src/features/ai-assistant/context.tsx
const BrainstormApiContext = createContext<BrainstormAssistantApi>(new MockBrainstormAssistantApi());

export function BrainstormApiProvider({ children }: { children: ReactNode }) {
  // 后续切换为 HttpBrainstormAssistantApi
  const api = useRef<BrainstormAssistantApi>(new MockBrainstormAssistantApi()).current;
  return (
    <BrainstormApiContext.Provider value={api}>
      {children}
    </BrainstormApiContext.Provider>
  );
}

export function useBrainstormApi(): BrainstormAssistantApi {
  return useContext(BrainstormApiContext);
}
```

页面组件不直接实例化 adapter，组件中不直接调用 `fetch`。

---

## 14. Mock 数据与交互场景

### 14.1 覆盖场景

Mock adapter 至少覆盖以下 15 个演示场景：

| # | 场景 | 实现 |
|---|------|------|
| 1 | 临时空会话 | 创建后无消息、无结论 |
| 2 | 项目会话 | `mode: 'project'`，含项目名 |
| 3 | 多轮用户与 AI 消息 | 3 轮对话，每轮包含 user + assistant 消息 |
| 4 | AI 建议结论 | 多条 `ai_suggested` 状态结论 |
| 5 | 已确认结论 | 多条 `confirmed` 状态结论 |
| 6 | 待澄清项 | 多条 `needs_clarification` 状态结论 |
| 7 | AI 修改提案 | confirmed 条目含有 `proposedChange` |
| 8 | 来源引用 | 结论含 `sourceRefs`（含 available 和 unavailable） |
| 9 | 来源不可用 | 部分 `sourceRefs` 的 `available: false` |
| 10 | structured update failed | `assistantMessage.structuredExtractionStatus: 'failed'` |
| 11 | retry succeeded | retryStructuredExtraction() 后状态变为 succeeded |
| 12 | archived session | `status: 'archived'` |
| 13 | optimistic conflict | confirmConclusion() 返回 conflict error |
| 14 | project access denied | getSession() 对无权限项目抛出错误 |
| 15 | loading / empty / error | 初始加载态、空列表、加载失败 |

### 14.2 Mock 约束

- 不使用 `Math.random()`、`Date.now()`；
- 使用固定 UUID（在 mock data 文件中硬编码）；
- 固定时间戳（如 `"2026-07-31T10:00:00Z"`）；
- 不模拟真实 Token streaming；
- 不引入 MSW 或复杂 mock server（仓库当前未使用 MSW）。

---

## 15. UI 组件边界

### 15.1 组件清单

所有组件在 `src/features/ai-assistant/` 下创建：

| 组件 | 路径 | 职责 |
|------|------|------|
| `AssistantPage` | `pages/AssistantPage.tsx` | 页面容器、layout 编排、session 初始化 |
| `SessionSidebar` | `components/SessionSidebar.tsx` | 会话侧栏容器 |
| `SessionList` | `components/SessionList.tsx` | 会话列表渲染 |
| `SessionListItem` | `components/SessionListItem.tsx` | 单个会话条目 |
| `AssistantHeader` | `components/AssistantHeader.tsx` | 页面顶部栏（标题、操作） |
| `ConversationPanel` | `components/ConversationPanel.tsx` | 对话区容器 |
| `MessageList` | `components/MessageList.tsx` | 消息列表 |
| `MessageBubble` | `components/MessageBubble.tsx` | 单条消息气泡 |
| `MessageComposer` | `components/MessageComposer.tsx` | 输入框 + 发送/停止按钮 |
| `StructuredConclusionPanel` | `components/StructuredConclusionPanel.tsx` | 结论面板容器 |
| `ConclusionCategorySection` | `components/ConclusionCategorySection.tsx` | 单个分类折叠区 |
| `ConclusionItemCard` | `components/ConclusionItemCard.tsx` | 单条结论卡片 |
| `SourceReferenceList` | `components/SourceReferenceList.tsx` | 来源引用列表 |
| `RevisionHistoryDrawer` | `components/RevisionHistoryDrawer.tsx` | 修订历史 Drawer |
| `ContextSelectionPanel` | `components/ContextSelectionPanel.tsx` | 上下文选择面板 |
| `AssistantStatusBanner` | `components/AssistantStatusBanner.tsx` | 状态横幅（归档、冲突、失败等） |

### 15.2 约束

- 每个组件只承担一个主要职责；
- 不建立第二套 Design System；
- 不引入第二个 UI library；
- 不引入 Redux、Zustand、XState 或其他新状态管理；
- 不创建通用聊天框架或通用 workflow designer；
- 不为 C～E 阶段预建大量空组件。

---

## 16. 状态管理

### 16.1 服务端状态（TanStack Query）

| query key | 数据 | 用途 |
|-----------|------|------|
| `['assistantSessions', filters]` | 会话列表 | SessionSidebar |
| `['assistantSession', sessionId]` | 单个会话 | AssistantHeader |
| `['assistantMessages', sessionId]` | 消息列表 | ConversationPanel |
| `['assistantConclusions', sessionId]` | 结论列表 | StructuredConclusionPanel |
| `['assistantRevisions', sessionId, itemId]` | 修订历史 | RevisionHistoryDrawer |
| `['assistantContextSelections', sessionId]` | 上下文选择 | ContextSelectionPanel |

Mutation 后精确 invalidation：

- renameSession → invalidate `['assistantSessions']` + setQueryData for `['assistantSession', id]`
- sendTurn → invalidate `['assistantMessages', sessionId]` + `['assistantConclusions', sessionId]`
- confirmConclusion → invalidate `['assistantConclusions', sessionId]`
- archiveSession → invalidate `['assistantSessions']` + `['assistantSession', id]`

Optimistic update 范围：

- 仅用于低风险操作（标题修改、消息发送 UI 反馈）；
- 结论操作（确认/编辑/采用）不执行 optimistic update，等待服务端确认；
- row version conflict 时回滚 UI 并显示 banner 提示。

### 16.2 页面 UI 状态（local state）

| 状态 | 存储方式 |
|------|---------|
| 当前选中 sessionId | `useState` / URL searchParams |
| 当前右侧 tab | `useState` |
| 编辑 Drawer 开关 | `useState` |
| 临时上下文（本轮追加/排除） | `useState`，sendTurn 时清空 |
| 输入草稿 | `useState`，切换 session 时清空 |
| 搜索关键词 | `useState` |

### 16.3 表单

- 使用 React Hook Form + Zod resolver；
- Zod schema 只校验前端必要输入（标题长度、内容非空等）；
- 不复制后端 Pydantic 逻辑。

---

## 17. User Story / 导出 / WorkOrder 插槽

### 17.1 设计策略

Frontend Foundation 为后续阶段预留扩展位置，当前默认隐藏。

### 17.2 具体实现

**右侧 Tab**：

- `conclusion`（结构化结论）：默认可见；
- `context`（上下文选择）：默认可见；
- `user-stories`（User Stories）：`visible: false`，不在 Tab 列表中渲染。

**底部操作栏**：

- "导出"按钮：`disabled`，tooltip "后续阶段开放"；
- "创建 WorkOrder"按钮：`disabled`，tooltip "后续阶段开放"。

### 17.3 约束

- 不创建 User Story mock 完整业务；
- 不创建 Story Version 页面；
- 不创建导出 mock 文件；
- 不创建 WorkOrder 分组流程；
- 不猜测后端 User Story / 导出 / WorkOrder 接口。

---

## 18. 导航和产品文案

### 18.1 菜单文案

```
工作台
├─ AI 需求助手
└─ 项目中心
```

### 18.2 页面正式名称

「AI 需求助手」（页面标题、浏览器 title）。

### 18.3 状态中文

| 状态 | 中文 |
|------|------|
| confirmed | 已确认 |
| ai_suggested | AI 建议 |
| needs_clarification | 待澄清 |
| 临时会话 | 临时探索 |
| 项目会话 | 项目会话 |
| archived | 已归档 |
| 处理中 | 正在思考… |
| 整理结论中 | 正在整理结论… |
| 结论整理失败 | 本轮结论整理失败 |
| 来源不可用 | 来源当前不可用 |

### 18.4 按钮文案

| 按钮 | 中文 |
|------|------|
| 新建临时会话 | 新建会话 |
| 发送 | 发送 |
| 停止生成 | 停止 |
| 重试 | 重试 |
| 重新整理 | 重新整理 |
| 确认 | 确认 |
| 编辑 | 编辑 |
| 废弃 | 废弃 |
| 采用建议 | 采用 |
| 拒绝建议 | 拒绝 |
| 归档 | 归档 |
| 恢复 | 恢复 |
| 删除 | 删除 |
| 用 AI 分析需求 | 用 AI 分析需求 |

---

## 19. 可访问性和交互约束

### 19.1 必须设计

- 表单 label 与输入框关联（`htmlFor` / `aria-labelledby`）；
- 按钮使用 Ant Design 原生 `aria-label` 或内容文本作为 accessible name；
- 键盘可操作（Tab 导航、Enter 激活、Escape 关闭 Drawer/Modal）；
- Drawer / Modal 关闭后 focus 返回触发元素；
- loading 状态标记 `aria-busy="true"`；
- 状态不仅用颜色表达：同时使用图标 + 文字标签；
- destructive action（删除、归档、废弃）使用二次确认（`Modal.confirm`）；
- archived session 只读：输入框 disabled + 顶部 banner 提示；
- disabled action 通过 tooltip 说明原因；
- 不做完整 WCAG 专项工程，只达到项目现有水平。

### 19.2 输入框规则

- Enter 发送，Shift+Enter 换行；
- 使用 `onKeyDown` 精确控制。

---

## 20. 错误与冲突映射

### 20.1 错误码

前端错误映射在 `src/features/ai-assistant/api/errors.ts`：

| 错误码 | 中文提示 | 用户操作 |
|--------|---------|---------|
| `SESSION_NOT_FOUND` | 会话不存在或已删除 | 返回列表 |
| `SESSION_ARCHIVED` | 会话已归档，只读 | 无（UI 已 disabled） |
| `SESSION_PROJECT_MISMATCH` | 会话不属于当前项目 | 切换到正确项目 |
| `TEMPORARY_SESSION_CONTEXT_FORBIDDEN` | 临时会话不支持选择项目资料 | 无（UI 已提示） |
| `CONTEXT_RESOURCE_NOT_FOUND` | 所选资料不存在 | 移除该选择 |
| `CONTEXT_RESOURCE_PROJECT_MISMATCH` | 所选资料不属于当前项目 | 移除该选择 |
| `CONTEXT_ALREADY_SELECTED` | 该资料已在上下文中 | 提示 |
| `BRAINSTORM_RUN_ALREADY_ACTIVE` | 已有正在进行的分析 | 等待或取消当前 |
| `STRUCTURED_OUTPUT_INVALID` | 结构化输出校验失败 | "重新整理"按钮 |
| `CONCLUSION_NOT_FOUND` | 结论条目不存在 | 刷新列表 |
| `CONCLUSION_ROW_VERSION_CONFLICT` | 数据已被其他操作修改，已刷新 | 查看最新数据 |
| `REVISION_ALREADY_RESOLVED` | 该修订建议已被处理 | 刷新列表 |
| `PROJECT_ACCESS_DENIED` | 无权访问该项目 | 返回项目中心 |

### 20.2 错误处理原则

- 映射后端语义错误，不解析 message 文本；
- 重要错误在对应工作区域内展示，不只依靠全局 message toast；
- Mock adapter 能模拟关键错误（conflict、not found、access denied）。

---

## 21. 测试边界

### 21.1 测试范围

Frontend Foundation 测试控制在核心交互：

- 路由和菜单入口（`/ai-assistant` 可访问）；
- 创建临时会话；
- 选择会话后消息和结论正确展示；
- 空状态（无会话、无结论）；
- 消息发送 mock（输入 → pending → completed）；
- pending / cancel 状态切换；
- structured failure 展示 + retry；
- 结论 confirm（状态从 ai_suggested 变为 confirmed）；
- 结论编辑保存；
- proposal adopt / reject；
- clarification resolution；
- 上下文选择添加/移除；
- 临时 session 禁止添加上下文（UI disabled + tooltip）；
- archived session 只读验证；
- optimistic conflict 提示展示；
- accessible names 验证（按钮有可读 label）；
- API adapter 不在组件中直接 fetch 验证。

### 21.2 不规划

- 每个 category 一套重复测试；
- 大量快照测试；
- 像素级视觉测试；
- Playwright / 浏览器 E2E；
- 真实后端联调测试；
- 真实 streaming 测试；
- User Story / 导出 / WorkOrder 测试；
- 每个 mock 场景独立测试文件。

### 21.3 质量门

Frontend Foundation 封板时运行一次：

1. `pnpm vitest run`
2. `pnpm typecheck`
3. `pnpm lint`
4. `pnpm build`
5. 路由 smoke（`/ai-assistant` 可渲染）
6. 不运行后端全量 pytest

---

## 22. 建议实施拆分

以下为建议，本轮不编写实施计划。不超过 5 个 Task：

### Task 1：API Interface、View Model、Mock Data 和 Adapter

- 创建 `src/features/ai-assistant/` 目录
- 编写 `schemas.ts`（全部 View Model Zod schema + 类型）
- 编写 `api/interface.ts`（BrainstormAssistantApi 接口）
- 编写 `api/errors.ts`（错误码映射）
- 编写 `api/mock.ts`（MockBrainstormAssistantApi + mock data）
- 编写 `api/http.ts`（HttpBrainstormAssistantApi 占位）
- 编写 `context.tsx`（BrainstormApiProvider + useBrainstormApi）
- 编写 `hooks.ts`（TanStack Query hooks）

### Task 2：路由、菜单、页面 Shell 和会话侧栏

- 修改 `router.tsx`：替换 `/ai-assistant` 的 MigrationPlaceholder 为 AssistantPage
- 创建 `AssistantPage.tsx`（页面容器 + 双栏布局）
- 创建 `SessionSidebar.tsx` + `SessionList.tsx` + `SessionListItem.tsx`
- 创建 `AssistantHeader.tsx`
- 项目中心页面添加「用 AI 分析需求」入口按钮

### Task 3：对话区与消息交互

- 创建 `ConversationPanel.tsx`
- 创建 `MessageList.tsx` + `MessageBubble.tsx`
- 创建 `MessageComposer.tsx`（输入框 + 发送/停止）
- 实现消息 mock 交互：发送、pending、完成、取消、失败、重试
- 实现 structured extraction 失败 + 重新整理

### Task 4：结构化结论、Revision 和上下文选择

- 创建 `StructuredConclusionPanel.tsx` + `ConclusionCategorySection.tsx` + `ConclusionItemCard.tsx`
- 创建 `SourceReferenceList.tsx`
- 创建 `RevisionHistoryDrawer.tsx`
- 创建 `ContextSelectionPanel.tsx`
- 实现结论 mock 交互：确认、编辑、废弃、adopt/reject、resolve
- 实现上下文选择 mock 交互：添加、移除、临时 session 限制

### Task 5：错误状态、可访问性、测试和质量门

- 创建 `AssistantStatusBanner.tsx`
- 全部状态反馈接入（loading / empty / error / conflict / archived / access denied）
- 可访问性加固（label、focus、keyboard）
- 编写测试文件
- 运行 Vitest + typecheck + lint + build + 路由 smoke

---

## 23. 并行开发与整合规则

### 23.1 隔离约束

| 约束 | 说明 |
|------|------|
| 前端 branch | `phase-10b1-frontend-foundation`，从 `9f8917c` 创建 |
| 后端 branch | `phase-10b1-ai-requirement-assistant`，在不同 worktree |
| 目录隔离 | 两个 worktree 不共享同一目录 |
| 文件隔离 | 前端不修改 `src/reqpilot/`、`apps/api/`、`alembic/` 下的任何文件 |
| API 隔离 | 前端只使用 MockBrainstormAssistantApi |
| 整合时机 | 后端 10B1-B 验收后，根据 OpenAPI 开发 Http adapter |
| 整合前 | 先确定共同基线 commit |
| 冲突 | 由后续集成 Session 处理 |
| 禁止 | 不在任一开发 Session 中直接合并另一分支 |

### 23.2 后续 Http Adapter 开发步骤

1. 后端 10B1-B 验收通过，生成 OpenAPI；
2. 在前端 worktree 中建立 DTO schema（`src/features/ai-assistant/api/dto/`）；
3. 实现 `dtoToView()` adapter 函数；
4. 实现 `HttpBrainstormAssistantApi`，调用 `apiClient` + DTO parse + adapter；
5. 在 `context.tsx` 中切换注入的 adapter；
6. 页面组件不做整体重写。

---

## 24. Non-goals

以下明确排除在 Frontend Foundation 之外：

- 真实后端接入；
- 真实模型调用；
- streaming / SSE / WebSocket；
- User Story 完整功能；
- Story Version 管理；
- 中文导出（Markdown / TXT / XLSX）；
- WorkOrder 分组和创建；
- WorkOrder snapshot；
- 全项目 RAG / 文档全文搜索；
- 影响分析；
- Change WorkOrder；
- 多人协作；
- 移动端专项适配；
- 新 UI library；
- 新状态管理 library（Redux / Zustand / XState）；
- React 架构重构；
- 修改后端文件；
- 修改 API；
- 创建 Migration；
- 安装或升级依赖；
- 修改 package.json / pnpm-lock.yaml / pyproject.toml / uv.lock。

---

## 25. 设计验收标准

| # | 标准 | 验证方式 |
|---|------|---------|
| 1 | 前端可在不依赖 10B1-B 后端的情况下启动 | `pnpm dev`，页面正常渲染 |
| 2 | 页面可通过 mock data 展示完整 10B1-B 交互 | 手动走通所有 mock 场景 |
| 3 | React 组件不直接 fetch | 代码审查确认只通过 adapter |
| 4 | mock data 不散落在组件中 | 代码审查确认数据在 `api/mock.ts` |
| 5 | API adapter 可替换 | 切换 context 中的 adapter 实现即可 |
| 6 | View Model 不等同于后端 ORM | schema 字段不与后端 DB 列一一对应 |
| 7 | 临时和项目模式可区分 | 临时会话显示"临时探索"tag |
| 8 | 顶部项目切换不静默改变 Session | 代码逻辑确认 |
| 9 | 会话侧栏展示生命周期 | active / archived 分组可见 |
| 10 | 对话区包含完整状态 | 发送、pending、完成、失败、取消均可演示 |
| 11 | 结构化结论状态清晰 | 三种状态 tag 可区分 |
| 12 | confirmed item 保护在 UI 中可表达 | AI 修改提案通过 proposal adopt/reject 处理 |
| 13 | proposal adopt / reject 可演示 | mock 场景 #7 可演示 |
| 14 | structured failure / retry 可演示 | mock 场景 #10、#11 可演示 |
| 15 | 默认上下文和单轮上下文可区分 | 默认标注 vs "仅本轮"标注 |
| 16 | 临时 Session 禁止项目上下文 | UI disabled + tooltip |
| 17 | 重要错误在区域内展示 | 非 toast，区域内 banner |
| 18 | archived session 只读 | 输入框 disabled + banner |
| 19 | 核心交互支持键盘 | Tab / Enter / Escape 可操作 |
| 20 | 不实现 User Story | Tab 默认隐藏 |
| 21 | 不实现导出 | 按钮 disabled + "后续阶段开放" tooltip |
| 22 | 不实现 WorkOrder 快照 | 按钮 disabled + "后续阶段开放" tooltip |
| 23 | 不修改后端 | git diff 确认 |
| 24 | 不新增依赖 | package.json diff 确认 |
| 25 | 不修改 lockfile | pnpm-lock.yaml diff 确认 |
| 26 | 不执行真实 API | 代码审查确认 |
| 27 | 不执行真实模型 | 代码审查确认 |
| 28 | 与后端 10B1-B 可以并行 | 通过 mock adapter 隔离 |
| 29 | 后续 Http adapter 不要求重写页面 | adapter 接口与页面解耦 |
| 30 | 当前范围适合不超过 5 个实施 Task | 建议 5 个 Task |

---

## 26. 自检清单

- [x] 无 TBD
- [x] 无 TODO
- [x] 无占位符
- [x] 无模糊语言
- [x] 方案 B 明确为推荐
- [x] 只设计 Frontend Foundation
- [x] 未提前实现完整 10B1-F
- [x] 未包含 User Story 完整功能
- [x] 未包含导出
- [x] 未包含 WorkOrder 快照
- [x] 未猜测后端 API URL
- [x] Mock 和 HTTP adapter 边界清楚
- [x] View Model 和后端 DTO 边界清楚
- [x] 所有文件路径来自实际仓库
- [x] 组件边界符合现有模式
- [x] 没有引入新依赖
- [x] 没有第二套 UI library
- [x] 没有新状态管理
- [x] 测试范围不过度
- [x] 与后端并行规则清楚
- [x] 设计验收标准可验证
- [x] 实施建议不超过 5 个 Task

---

## 附录 A：实际 React File Map（审计基线）

以下文件路径来自 `apps/web-react/` 实际仓库（commit `9f8917c`）：

```
apps/web-react/
├── .gitignore
├── .npmrc
├── eslint.config.js
├── index.html
├── package.json
├── pnpm-lock.yaml
├── tsconfig.json
├── tsconfig.node.json
├── vite.config.ts
├── vitest.config.ts
├── public/
│   └── favicon.svg
└── src/
    ├── main.tsx
    ├── vite-env.d.ts
    ├── api/
    │   └── client.ts
    ├── app/
    │   ├── App.tsx
    │   ├── providers.tsx
    │   └── router.tsx
    ├── components/
    │   ├── EmptyState.tsx
    │   ├── ErrorState.tsx
    │   ├── LoadingState.tsx
    │   ├── PageHeader.tsx
    │   └── StatusTag.tsx
    ├── features/
    │   ├── documents/
    │   │   ├── api.ts
    │   │   ├── hooks.ts
    │   │   ├── schemas.ts
    │   │   ├── pages/
    │   │   │   └── DocumentManagerPage.tsx
    │   │   └── components/
    │   │       ├── CreateDocumentDialog.tsx
    │   │       ├── PasteVersionDialog.tsx
    │   │       ├── UploadVersionDialog.tsx
    │   │       └── VersionDrawer.tsx
    │   ├── evaluation/
    │   │   ├── api.ts
    │   │   ├── hooks.ts
    │   │   ├── schemas.ts
    │   │   └── pages/
    │   │       └── EvaluationDashboardPage.tsx
    │   ├── projects/
    │   │   ├── api.ts
    │   │   ├── context.tsx
    │   │   ├── hooks.ts
    │   │   ├── schemas.ts
    │   │   ├── pages/
    │   │   │   └── ProjectCenterPage.tsx
    │   │   └── components/
    │   │       ├── CreateProjectDialog.tsx
    │   │       ├── EditProjectDialog.tsx
    │   │       └── ProjectCard.tsx
    │   ├── requirements/
    │   │   ├── api.ts
    │   │   ├── hooks.ts
    │   │   ├── schemas.ts
    │   │   └── pages/
    │   │       ├── RequirementDetailPage.tsx
    │   │       └── RequirementRegistryPage.tsx
    │   ├── reviews/
    │   │   ├── api.ts
    │   │   ├── hooks.ts
    │   │   ├── schemas.ts
    │   │   └── pages/
    │   │       └── AIReviewPage.tsx
    │   └── work-orders/
    │       ├── api.ts
    │       ├── hooks.ts
    │       ├── lifecycle-api.ts
    │       ├── lifecycle-hooks.ts
    │       ├── lifecycle-schemas.ts
    │       ├── schemas.ts
    │       ├── write-context.ts
    │       ├── pages/
    │       │   ├── HumanReviewTaskPage.tsx
    │       │   ├── WorkOrderDetailPage.tsx
    │       │   └── WorkOrderListPage.tsx
    │       └── components/
    │           ├── CreateWorkOrderDialog.tsx
    │           └── ReviewDecisionCards.tsx
    ├── layouts/
    │   ├── AppShell.tsx
    │   ├── ProjectContextBar.tsx
    │   └── SidebarNavigation.tsx
    ├── lib/
    │   ├── formatErrors.ts
    │   ├── labels.ts
    │   └── statusStyles.ts
    ├── pages/
    │   └── MigrationPlaceholder.tsx
    ├── styles/
    │   ├── globals.css
    │   ├── theme.ts
    │   └── tokens.css
    └── test/
        ├── setup.ts
        ├── testUtils.tsx
        ├── concurrency.test.tsx
        ├── documents.test.tsx
        ├── evaluation.test.tsx
        ├── humanReview.test.tsx
        ├── lifecycle.test.tsx
        ├── migration.test.tsx
        ├── requirements.test.tsx
        ├── reviews.test.tsx
        ├── router.test.tsx
        ├── sidebar.test.tsx
        └── workOrders.test.tsx
```

## 附录 B：Phase 10B1 设计参考

本文档的前端设计参考以下上游设计文档（位于 `D:/开发/reqpilot-phase10b1/`）：

- `docs/superpowers/specs/2026-07-31-phase-10b1-ai-requirement-assistant-design.md`：Phase 10B1 完整产品与技术设计，定义会话模型、双区域交互、结构化结论、3 个 Skill、上下文选择、User Story 生成和 WorkOrder 创建。
- `docs/superpowers/plans/2026-07-31-phase-10b1b-brainstorm-conclusions-implementation-plan.md`：Phase 10B1-B 后端实施计划，定义 ConclusionCategory、ConclusionItemStatus、结构化结论实体、上下文选择实体和 API 端点。

Frontend Foundation 中的 View Model 和交互设计与上述文档对齐，但不直接绑定后端实现细节。
