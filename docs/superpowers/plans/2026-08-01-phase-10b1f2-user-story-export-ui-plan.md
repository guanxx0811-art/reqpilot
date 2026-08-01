# Phase 10B1-F2 User Story 导出前端联调 — 实施计划

日期：2026-08-01

## 目标

在 User Stories 工作区增加导出功能，支持 Markdown/TXT/XLSX 三种格式，当前 Story 和全部已采用 Story 两种范围。

## 范围边界

- 入口：StoryWorkspace 组件 Header
- 不放在 Chat 页面
- 不新增一级菜单或独立路由
- 不做：多选、PDF/DOCX/CSV/ZIP、导出历史、WorkOrder、Batch 2、后端修改、新依赖

## 涉及模块

| 模块 | 变更类型 |
|------|----------|
| `features/ai-assistant/api/export-interface.ts` | 新建 |
| `features/ai-assistant/api/export-http.ts` | 新建 |
| `features/ai-assistant/api/export-mock.ts` | 新建 |
| `features/ai-assistant/components/ExportModal.tsx` | 新建 |
| `features/ai-assistant/components/ExportModal.module.css` | 新建 |
| `features/ai-assistant/components/StoryWorkspace.tsx` | 修改（添加 Header） |
| `features/ai-assistant/components/StoryWorkspace.module.css` | 修改（添加 Header 样式） |
| `test/exportApi.test.ts` | 新建 |

## Task 1：Export API 层

创建独立 `UserStoryExportApi` interface，不扩展 `UserStoryAssistantApi`。

文件：
- `export-interface.ts`：`ExportFormat`、`ExportScope`、`ExportStoriesRequest`、`ExportStoriesResult`、`UserStoryExportApi`
- `export-http.ts`：`HttpUserStoryExportApi`，使用直接 `fetch()` 处理 Blob 响应，解析 `Content-Disposition` 的 `filename*`，兼容中文文件名，错误时解析 JSON body
- `export-mock.ts`：`createMockUserStoryExportApi()`，确定性 Mock，无随机值

HTTP Adapter 要点：
- POST `/brainstorm/sessions/{session_id}/user-stories/export`
- Body: `{ format, scope, story_ids }`
- 读 MIME 类型
- 优先 `filename*`（RFC 5987），fallback `filename`
- 正确处理中文文件名
- 下载后 `revokeObjectURL`
- 解析 404/409/422/500 JSON 错误

Mock 要点：
- 确定性数据，无随机值
- 支持 markdown/txt/xlsx 三种格式
- 可控错误场景

## Task 2：导出按钮、Modal 和 Blob 下载

### StoryWorkspace 修改

在 StoryWorkspace 顶部增加 Header bar：
- 左侧：标题 "User Stories 工作区"
- 右侧：导出按钮（仅在有 stories 时显示）

### ExportModal 组件

Modal 字段：
- 导出范围：Radio（当前 Story / 全部已采用 Story）
- 文件格式：Radio（Markdown / TXT / XLSX）

默认值：
- 有可选 Story 时默认"当前 Story"，默认格式 XLSX

资格判断（当前 Story）：
- 必须存在 selectedStoryId
- Status 不能是 `discarded`
- 必须有 `adoptedVersionNumber`
- draft + adopted version 允许导出
- 不满足时禁用该选项并显示原因

导出中：
- 按钮 loading，禁止重复提交
- Modal 不关闭

成功：
- 触发文件下载
- 简短成功反馈
- 关闭 Modal

失败：
- Modal 内 inline error
- 保留用户选择
- 不仅使用 toast

## Task 3：测试和质量门

测试文件：`test/exportApi.test.ts`

覆盖：
- Mock / HTTP 模式选择
- Markdown、TXT、XLSX MIME
- filename* 中文文件名解析
- selected 请求传 story_ids
- all_adopted 请求不传 story_ids
- 无 adopted version 时当前 Story 禁用
- discarded Story 禁用
- draft + adopted 允许
- 422 未采用 Story 整体失败
- 下载成功后 Object URL 释放
- 重复提交被阻止

使用原生 fetch stub，不引入 MSW。

质量门：React Vitest 全量 + typecheck + lint + build + git diff --check

## 验证方式

1. `uv run pytest` 通过
2. `pnpm vitest run` 通过
3. `pnpm typecheck` 通过
4. `pnpm lint` 通过
5. `pnpm build` 通过
6. `git diff --check` 通过
7. 后端 8002 + 前端 5180 联调 smoke
