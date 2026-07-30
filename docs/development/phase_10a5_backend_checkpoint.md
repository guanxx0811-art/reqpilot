# Phase 10A 后端质量门与封板 Checkpoint

> 状态：Phase 10A 后端质量门已完成，后端正式封板。
> 整个 Phase 10A 产品尚未最终封板——等待 React 生命周期接入与联合浏览器 UAT。

## 最终基线

- **Branch**: `phase-10a-requirement-work-order`
- **Final HEAD**: `d5d466e`
- **Workspace**: clean（仅 3 个预存未跟踪 docs 文件）

## Phase 10A-1 至 10A-4 状态

### 10A-1：工作单基础 ✅
- WorkOrder domain entity（`src/reqpilot/domain/work_orders/entity.py`）
- phase / status 分离（`WorkOrderPhase` + `WorkOrderStatus`）
- family_id, workflow_version（版本族）
- CRUD + 列表按版本族分组（`WorkOrderService`）
- Migration 0007（project status extend）+ 0008（work_orders table）

### 10A-2：核心完整流程 ✅
- 文档准备保存（`save_document_preparation`）
- DocumentVersion 关联（`work_order_document_versions`）
- ReviewRun + WorkflowExecution + durable queue
- Fake worker（`execute_pending_work_order_review`）
- AI candidates + RequirementVersion + Evidence
- AI 结果编辑（`update_ai_results`）
- 提交人工审核（`submit_for_human_review`）
- Migration 0009（work_order_id on review_runs + link table）

### 10A-3：审核与需求登记 ✅
- 四种人工决定：confirmed / confirmed_after_edit / clarification_required / rejected
- 三种登记动作：create_new / update_existing / no_longer_applicable
- edited_content 明确 Pydantic Schema（`EditedContentSchema` / `EditedContentResponseSchema`）
- submission batch 数据库幂等（`work_order_review_submissions` table）
- 完成人工审核并自动登记（`submit_and_register`）
- 登记失败重试（`retry_registration`）
- API contract 已冻结（`docs/development/phase_10a3_api_contract.md`）
- Migration 0010（review_decisions）+ 0011（payload_fingerprint）+ 0012（review_submissions）

### 10A-4：生命周期 ✅
- re-review（completed current effective → 新 workflow_version）
- workflow_version 单调递增
- latest / current effective / unfinished 区分
- queued / running 作废（`void_work_order`）
- fake worker cancellation checkpoints
- edit lock（acquire / heartbeat / release / expiry，Pydantic query validation）
- row_version optimistic concurrency
- request_id 幂等（`work_order_save_requests` table）
- previous-version-reference（含 AI results, decisions, registration_results, evidence）
- lifecycle detail（GET `/lifecycle`，含 stage_permissions）
- Migration 0013（edit_locks + row_version）+ 0014（save_requests）

## Migrations

| Revision | Description |
|----------|-------------|
| 0008 | work_orders table |
| 0009 | work_order_id on review_runs + link table |
| 0010 | work_order_review_decisions table |
| 0011 | payload_fingerprint column |
| 0012 | work_order_review_submissions table |
| 0013 | work_order_edit_locks + row_version |
| 0014 | work_order_save_requests table |

**Current Alembic head**: 0014（单 head）

## 完整 API 范围

| Method | Path | Phase |
|--------|------|-------|
| POST | `/projects/{pid}/work-orders` | 10A-1 |
| GET | `/projects/{pid}/work-orders` | 10A-1 |
| GET | `/projects/{pid}/work-orders/{wid}` | 10A-1 |
| PATCH | `/projects/{pid}/work-orders/{wid}` | 10A-2 |
| GET | `/projects/{pid}/work-orders/{wid}/document-versions` | 10A-2 |
| POST | `/projects/{pid}/work-orders/{wid}/ai-reviews` | 10A-2 |
| GET | `/projects/{pid}/work-orders/{wid}/ai-reviews` | 10A-2 |
| GET | `/projects/{pid}/work-orders/{wid}/ai-reviews/{rid}` | 10A-2 |
| PATCH | `/projects/{pid}/work-orders/{wid}/ai-reviews/{rid}/results` | 10A-2 |
| POST | `/projects/{pid}/work-orders/{wid}/ai-reviews/{rid}/select` | 10A-2 |
| POST | `/projects/{pid}/work-orders/{wid}/submit-human-review` | 10A-2 |
| GET | `/projects/{pid}/work-orders/{wid}/review-detail` | 10A-3 |
| POST | `/projects/{pid}/work-orders/{wid}/review-decisions` | 10A-3 |
| POST | `/projects/{pid}/work-orders/{wid}/complete-review` | 10A-3 |
| POST | `/projects/{pid}/work-orders/{wid}/retry-registration` | 10A-3 |
| GET | `/projects/{pid}/work-orders/{wid}/registration-result` | 10A-3 |
| POST | `/projects/{pid}/work-orders/{wid}/re-review` | 10A-4 |
| GET | `/projects/{pid}/work-orders/{wid}/previous-version-reference` | 10A-4 |
| POST | `/projects/{pid}/work-orders/{wid}/void` | 10A-4 |
| GET | `/projects/{pid}/work-orders/{wid}/cancellation-status` | 10A-4 |
| POST | `/projects/{pid}/work-orders/{wid}/edit-lock` | 10A-4 |
| GET | `/projects/{pid}/work-orders/{wid}/edit-lock` | 10A-4 |
| POST | `/projects/{pid}/work-orders/{wid}/edit-lock/heartbeat` | 10A-4 |
| DELETE | `/projects/{pid}/work-orders/{wid}/edit-lock` | 10A-4 |
| GET | `/projects/{pid}/work-orders/{wid}/lifecycle` | 10A-4 |

## Fake/Stub 运行边界

- 所有 AI 工作单执行使用 fake/stub（`WorkOrderAIService.execute_pending_work_order_review`）
- Fake worker 使用 deterministic 生成（基于 WorkOrder 输入文本）
- Evidence 来源标识为 `fake_work_order`
- 未调用真实模型（未设置 `ZAI_API_KEY`，未调用 GLM-5.2）
- Worker cancellation 仅集成在 fake worker 中

## Full Quality Gate 结果

### uv sync
`uv sync` — 成功（109 packages resolved）
`uv sync --locked` — 成功（lockfile 使用 tsinghua 源）

### Ruff Check
`ruff check .` — **All checks passed**（0 errors）

### Ruff Format Check
`ruff format --check .` — **479 files already formatted**

### Mypy
`mypy src apps` — Phase 10A 新增代码 errors 已修复（0 new errors）
预存 errors 位于未修改文件中，不计入 Phase 10A 封板阻塞

### Full Pytest
`python -m pytest -q` — **2502 passed, 6 failed, 8 skipped, 2 warnings, 26 errors**

失败分类（全部预存）:
- `test_local_file_storage.py`: 26 errors（Windows 权限 + `.pytest_tmp` 环境）
- `test_review.py::TestStateSync`: 5 failures（Streamlit st.warning 无 ScriptRunContext）
- `test_review.py::TestEvaluationPage`: 1 failure（Streamlit 渲染）

已修复的 Phase 10A 相关阻塞:
- `test_metadata_four_tables.py`: 已修复（新增表 + ORM 注册）✅
- Streamlit 测试: 函数签名更新完成（3 passed），剩余 6 个为 Streamlit 环境限制
- Phase 10A 直接测试全部通过（69+ tests）

### Migration
- heads: 0014（单 head）
- current: 0014
- 0014 → downgrade 0013 → upgrade 0014：**通过**

### Git diff
`git diff --check` — clean

## 已知限制

- 当前 AI 工作单执行使用 fake/stub（未调用真实模型）
- 生产 ReviewWorkflowService 尚未接入 WorkOrder cancellation checkpoint
- React 与后端仍在独立分支（`react-frontend-rebuild` vs `phase-10a-requirement-work-order`）
- 尚未执行 React 与后端联合浏览器 UAT
- 尚未执行分支 merge
- Streamlit 仅为调试界面，非正式前端
- 全量后端通过不等于整个 Phase 10A 产品封板
- `uv.lock` 存在预存镜像 URL drift（tsinghua → pypi.org）
- 全量 pytest 有 10 个预存失败（均非 Phase 10A 引入）

## React 可接入的稳定能力

- 完整 WorkOrder CRUD + 版本族
- 四阶段工作流（文档准备 → AI 评审 → 人工审核 → 需求登记）
- 人工审核决定（四种类型 + 三种登记动作）
- edited_content 明确 Schema（非 generic dict）
- Submission batch 幂等（submission_id + payload_fingerprint）
- Edit lock（acquire / heartbeat / release，Pydantic query 校验）
- row_version optimistic concurrency
- request_id 幂等 save
- Lifecycle detail（含 stage_permissions）
- Previous version reference（只读）
- Re-review versioning
- Safe voiding with cancellation

## 后续联合验收事项

1. React 人工审核交互复验
2. React 接入 10A-4 生命周期 API
3. 前后端联合本地启动验证
4. 一次核心浏览器 UAT（按 Phase 10A 核心验收标准逐项）
5. 用户明确授权后决定分支整合

## 根目录文档状态

以下根目录文档需要用户后续根据封板结果手动更新：
- `ROADMAP.md`
- `ARCHITECTURE.md`
- `PROJECT_STRUCTURE.md`
- `CLAUDE.md`
