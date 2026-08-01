# Phase 10B1-F4 User Story AI 优化实施计划

## 目标

在 `phase-10b1-frontend-foundation`（前端）和 `phase-10b1-ai-requirement-assistant`（后端）
两个 worktree 完成 User Story AI 优化前后端最小闭环。

## 前置验证

- 前端 worktree：`phase-10b1-frontend-foundation` @ `447f12d`，clean ✅
- 后端 worktree：`phase-10b1-ai-requirement-assistant` @ `eb68aa0`，clean ✅

## Task 1：后端 refinement 最小契约补充

**Worktree**：`D:/开发/reqpilot-phase10b1`（后端）

**修改文件**：

| 文件 | 修改 |
|------|------|
| [apps/api/schemas/brainstorm.py](D:/开发/reqpilot-phase10b1/apps/api/schemas/brainstorm.py) | `StoryRefineRequest` 增加 `base_version_id: UUID \| None = None` |
| [src/reqpilot/application/services/story_refinement_service.py](D:/开发/reqpilot-phase10b1/src/reqpilot/application/services/story_refinement_service.py) | `refine()` 增加 `base_version_id` 参数，校验并使用指定版本 |
| [apps/api/routers/user_stories.py](D:/开发/reqpilot-phase10b1/apps/api/routers/user_stories.py) | 传递 `base_version_id`，路由返回非空 `new_version`，使用 `output.change_summary` |

**关键规则**：

1. `base_version_id` 非空时：加载版本 → 校验存在且 `story_id` 匹配 → 否则 `StoryVersionNotFoundError` → 路由映射为 422
2. `base_version_id` 为空时：回退 `story.adopted_version_id`，保持向后兼容
3. 路由用 `result["new_version_id"]` 查询完整 `UserStoryVersion`，调用 `_version_to_read` 构造 `StoryVersionRead`
4. `change_summary` 从 `output.change_summary` 直接传播
5. 不覆盖旧版本、不自动 Adopt、不修改 Story status

**错误新增**：`StoryVersionNotFoundError` → 422（base version 不存在或不属于 Story）

**不修改**：split/merge、SkillRunService 接入、数据库迁移、F3-001

## Task 2：前端 UserStoryRefinementApi、Mock/HTTP Adapter

**Worktree**：`D:/开发/reqpilot-phase10b1-frontend`（前端）

**新增文件**：

| 文件 | 内容 |
|------|------|
| [api/refinement-interface.ts](D:/开发/reqpilot-phase10b1-frontend/apps/web-react/src/features/ai-assistant/api/refinement-interface.ts) | `UserStoryRefinementApi` 接口、`StoryRefineInput`、`StoryRefinementResultView` |
| [api/refinement-mock.ts](D:/开发/reqpilot-phase10b1-frontend/apps/web-react/src/features/ai-assistant/api/refinement-mock.ts) | 4 个确定性 scenario：success/discarded/validation-error/network-error |
| [api/refinement-http.ts](D:/开发/reqpilot-phase10b1-frontend/apps/web-react/src/features/ai-assistant/api/refinement-http.ts) | HTTP Adapter，映射 request/response，处理错误码 |
| [refinement-hooks.ts](D:/开发/reqpilot-phase10b1-frontend/apps/web-react/src/features/ai-assistant/refinement-hooks.ts) | `useRefineStory` mutation hook |
| [refinement-context.tsx](D:/开发/reqpilot-phase10b1-frontend/apps/web-react/src/features/ai-assistant/refinement-context.tsx) | `RefinementApiProvider`，Provider 嵌套在 `StoryApiProvider` 下 |

**修改文件**：

| 文件 | 修改 |
|------|------|
| [story-schemas.ts](D:/开发/reqpilot-phase10b1-frontend/apps/web-react/src/features/ai-assistant/story-schemas.ts) | `storyErrorCodeSchema` 新增 4 个错误码 |
| [story-errors.ts](D:/开发/reqpilot-phase10b1-frontend/apps/web-react/src/features/ai-assistant/api/story-errors.ts) | `ERROR_MESSAGES` 新增对应文案 |

**关键规则**：

- 不扩展 `BrainstormAssistantApi`、`UserStoryAssistantApi`、`UserStoryExportApi`、`WorkOrderGroupingApi`
- HTTP Adapter：`response.newVersion` 非空校验；映射 404/409/422/500/网络错误
- Mock Adapter：仅 4 个 scenario；success 返回明确的新版本
- Mock 与 `MockUserStoryAssistantApiImpl` 共享内存状态

## Task 3：AI 优化 Modal、版本流和 Diff 集成

**Worktree**：`D:/开发/reqpilot-phase10b1-frontend`（前端）

**新增文件**：

| 文件 | 内容 |
|------|------|
| [components/StoryRefineModal.tsx](D:/开发/reqpilot-phase10b1-frontend/apps/web-react/src/features/ai-assistant/components/StoryRefineModal.tsx) | AI 优化 Modal |

**修改文件**：

| 文件 | 修改 |
|------|------|
| [components/StoryDetailPanel.tsx](D:/开发/reqpilot-phase10b1-frontend/apps/web-react/src/features/ai-assistant/components/StoryDetailPanel.tsx) | 操作区增加「AI 优化」按钮；管理 Modal/Diff 状态 |

**资格判断**：

- Story 存在且非 discarded
- 当前 adopted version 存在
- draft 和 confirmed 均允许
- 禁用时显示原因

**Modal 行为**：

- 展示 Story 编号、标题、基础版本号
- 必填多行输入「优化要求」
- 提示"将创建新版本，不覆盖、不自动采用"
- 打开时锁定 storyId 和 baseVersionId
- 提交期间阻止切换 Story
- `user_instruction` trim 后不能为空
- submitting state + ref 阻止双击
- 网络失败后保留输入，手动重试（新 request_id）
- 不自动重试

**成功后**：

- 使用 `response.newVersion` 直接定位新版本
- 刷新版本列表（React Query invalidation）
- 自动选中 `response.newVersion.id`
- 复用 `StoryVersionDiff` 展示新旧差异
- 不自动 Adopt、不改变 Story status
- Modal 关闭 + 简短成功反馈

**失败后**：

- Modal 保持打开 + inline error
- 保留优化要求、不切换版本
- 不仅使用 toast

## Task 4：测试、质量门和 HTTP smoke

### 后端直接测试（仅相关文件）

- 显式 `base_version_id` 被使用
- base version 不属于 Story → 422
- base version 不存在 → 422
- `base_version_id` 为空回退 adopted version
- 成功创建不可变新版本
- 响应 `new_version` 非空
- `change_summary` 正确返回
- 不自动 Adopt
- Story status 不变

仅运行相关 pytest 文件，仅对修改文件运行 Ruff 和 mypy。

### 前端必要测试

- Mock / HTTP Adapter
- request 包含 `base_version_id`
- `new_version` 非空解析
- discarded / 无版本入口禁用
- 空指令阻断
- 双击阻断
- 提交期间阻止切换
- 成功选中新版本并展示 Diff
- 不自动 Adopt
- 失败保留输入
- 手动重试生成新 request_id
- 不自动重试

### 最终质量门（仅运行一次）

- 前端全量 Vitest
- TypeScript typecheck
- ESLint
- Vite build
- `git diff --check`
- 后端相关 pytest
- 后端修改文件 Ruff
- 后端修改文件 mypy

### HTTP smoke（使用真实后端+前端）

- Backend: `http://localhost:8002`
- Frontend: `http://127.0.0.1:5180`
- `VITE_API_MODE=http`
- 准备一条有至少两个版本的非 discarded Story
- 验证 10 项验收标准

## 提交控制

**前端**（预计 4 个 commit）：
1. `docs: plan Phase 10B1-F4 user story AI refinement`
2. `feat: add user story refinement frontend adapter`
3. `feat: add AI refinement workflow for user stories`
4. `test: verify user story refinement integration`

**后端**（预计 1 个 commit）：
1. `feat: support explicit base version in story refinement`

最多允许一个真实缺陷修复 commit。

**禁止**：git add .、修改依赖或 lockfile、数据库迁移、修改 F2/F3/Chat 布局、split/merge/regenerate/manual create、自动 Adopt、自动重试、merge/push/reset/rebase/amend
