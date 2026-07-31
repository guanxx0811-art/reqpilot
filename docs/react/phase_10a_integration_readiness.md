# Phase 10A Integration Readiness

**日期**：2026-07-31

## 当前基线

### 后端

| 项目 | 值 |
|------|-----|
| 目录 | D:/开发/reqpilot |
| Branch | phase-10a-requirement-work-order |
| Final HEAD | e611666 |
| Alembic | 0014 (head) |
| pytest | 2534 passed, 0 failed, 0 errors（历史基线） |

**新增 commits**：
1. `c3b83e8` — fix: edited_content_snapshot empty list serialization causes review-detail 500
2. `e611666` — feat: expose requirement version history and source work order traceability

### React

| 项目 | 值 |
|------|-----|
| 目录 | D:/开发/reqpilot-react |
| Branch | react-frontend-rebuild |
| Final HEAD | 5c58098 |
| Vitest | 71 passed (11 files) |
| TypeScript | noEmit 通过 |
| ESLint | 通过 |
| Vite build | 成功 |

**新增 commits**：
1. `5c58098` — feat: add requirement history and traceability page

## 新增能力

### 后端
- `GET /requirements/{id}/versions` — 版本历史列表（按 version_number 降序）
- `GET /requirements/{id}/versions/{version_number}` — 版本详情
- `RequirementDetailResponse` 增强：latest_version、total_versions、source_work_order、current_effective_version
- 来源 WorkOrder 追溯（RequirementVersion → ReviewRun → WorkOrder）
- 12 项直接测试通过

### React
- `RequirementDetailPage` — 完整需求详情页（`/requirements/:requirementId`）
- 当前状态摘要：Requirement ID、状态、当前有效版本、最新版本、版本总数
- 版本历史 Table：V1/V2/V3、latest/current effective Tag、来源工作单下钻
- 历史版本切换查看：点击版本号可查看历史版本内容
- 来源追溯 Section：来源工作单链接（下钻到 WorkOrder detail）
- 需求登记表 ID 改为可点击链接（导航到详情页）

## API Gaps

| Gap | 影响 | 优先级 |
|-----|------|--------|
| lifecycle endpoint 未注册 | 前端无法获取完整 lifecycle 状态 | 低（可用多个单独 API 替代） |
| edit-lock/heartbeat 等端点不在 OpenAPI 中 | 前端需要通过其他方式发现端点 | 低（端点本身可访问） |
| RequirementVersion 无 registry_action 字段 | 版本列表无法显示登记操作类型 | 低（数据结构已支持，待数据填充） |
| RequirementVersion 无 previous_version_id | 版本链不完整 | 低（可通过 version_number 推断） |

## 推荐整合顺序

1. 确认两个 worktree workspace 干净
2. 后端：在 `phase-10a-requirement-work-order` 分支上确认 `e611666` 为最新
3. React：在 `react-frontend-rebuild` 分支上确认 `5c58098` 为最新
4. 启动 PostgreSQL + Qdrant（已有 Docker Compose）
5. 启动 FastAPI：`uv run python -m uvicorn apps.api.main:app --host 0.0.0.0 --port 8002`
6. 启动 React：`cd apps/web-react && pnpm dev`
7. 浏览器打开 http://localhost:5173
8. 选择 "Phase 10A Joint UAT" 项目
9. 验证需求工作单流程、需求登记表、需求详情页

## 整合后唯一一次 Smoke 建议

- 打开需求登记表，确认只显示当前基线
- 点击 Requirement ID 进入详情页
- 确认 current effective 和 latest 版本显示
- 查看版本历史列表
- 点击来源工作单链接，确认跳转正确
- 返回工作单列表，确认 previous-version 链接正常
- 检查浏览器 Console 无阻塞错误

## 尚需人工页面检查

- RequirementDetailPage 浏览器渲染效果
- 版本历史 Table 的 latest/current effective Tag 视觉
- 历史版本切换后的"历史版本，只读"提示
- 来源工作单链接不可用时的降级显示
- 移动端响应式
- 暗色模式（如有）
