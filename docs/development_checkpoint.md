# ReqPilot 开发检查点

> 仅记录当前阶段快照，不写历史流水。状态以 Git 事实与仓库文件为准。

## Git 基线

- 当前分支：`phase-10a-requirement-work-order`。
- 当前 HEAD：`594e4a4`（Phase 10A-2 后端已封板）。
- Phase 10A-1 基线：`2a8572a`。
- Phase 10A-2 commits：
  - `5953297` feat: connect work orders to AI review execution
  - `f6233ae` feat: add editable AI review results and submit to human review
  - `89eec34` feat: add Phase 10A-2 core chain integration tests
  - `c704225` fix: align fake AI results with work order input
  - `594e4a4` chore: keep Streamlit work order UI usable
- 未配置 remote，未执行 push。

## Phase 9.5 状态

Phase 9.5：Local UAT & Product Adjustment，**已封板**。

### 自动核验结果

| 核验项 | 结果 |
| --- | --- |
| Git branch | phase-9-5-local-uat ✅ |
| Git HEAD | 021d621 ✅ |
| Workspace | clean ✅ |
| Remote | 无 ✅ |
| Alembic current | 0006 (head) ✅ |
| Alembic heads | 0006 ✅ |
| PostgreSQL | healthy ✅ |
| Qdrant | running ✅ |
| FastAPI | :8000 正常响应 ✅ |
| Streamlit | :8501 正常响应 ✅ |
| Worker | 启动失败（ZAI_API_KEY 为空）⚠️ |
| Evaluation baseline | total_cases=22, real_model_used=false ✅ |

### 真实模型调用状态

- `ZAI_API_KEY` 未配置（.env 文件不存在）。
- 所有真实模型调用（embedding-3、rerank-pro、GLM-5.2）不可用。
- Worker 因 ModelGateway 构造验证 API key 非空而无法启动（预期行为）。
- Document 摄入、Retrieval 检索、ReviewRun 执行均 Blocked。

### 新增文件

- `docs/local_uat_plan.md`：人工 UAT 测试清单（9 场景，含问题分类规则）。
- `docs/local_uat_findings.md`：UAT 初始发现记录（6 项问题，0 Blocker，1 Major，2 Minor，3 已知限制）。

### 修改文件

- `ROADMAP.md`：新增 Phase 9.5 和 Phase 10 规划。
- `docs/development_checkpoint.md`：更新至 Phase 9.5。

### 不变量

- 不新增 migration（Alembic current: 0006，heads: 0006）。
- 不修改 Domain Entity、Graph topology、ModelGateway Protocol。
- 不修改 Review Workflow 语义。
- 不调用真实模型。
- 不新增 Python 依赖。
- 不修改 `uv.lock`、`pyproject.toml`。
- 不修改测试文件。
- 不修改生产代码。

### Phase 10 状态

- Phase 10：需求工作单与 AI 需求助手，**实施中**。
- Phase 10A-1（工作单基础）：已完成，基线 `2a8572a`。
- Phase 10A-2（核心完整流程）：**后端已完成，正式前端待 React 集成**，基线 `594e4a4`。
  - 迁移 0009：新增 `work_order_id` 列（review_runs）+ `work_order_document_versions` 链接表。
  - WorkOrderAIService：文档准备保存、AI 评审创建（fake 结果基于输入生成）、结果编辑、ReviewRun 选择、提交人工审核。
  - Fake worker：通过 durable queue claim 机制异步执行，生成 3 类候选（核心需求/验收标准/待澄清项），Evidence 来源真实标识。
  - API：7 个端点（PATCH 保存、POST 启动 AI、GET 列表/详情、PATCH 编辑结果、POST 选择有效 Run、POST 提交人工审核）。
  - 集成测试：20 tests passed（fake 执行，不调用真实模型）。
  - 全链路可走通：创建工作单 → 保存文档准备 → 关联 DocumentVersion → ReviewRun + WorkflowExecution → durable queue → fake worker → Requirement/RequirementVersion/Evidence → 编辑 AI 结果 → 选择有效 ReviewRun → 提交人工审核。
  - Streamlit 工作单 UI 即日起冻结，仅修复页面无法启动/无法调用 API/无法触发核心流程/展示数据与 API 不一致四类阻塞性问题。
- Phase 10 设计规格：`docs/product/ReqPilot_Phase10_Requirement_Work_Order_AI_Assistant_Design_v1.md`。
- Phase 10 拆分为 10A（需求工作单与流程编排）、10B（AI 需求助手基础版）、10C（AI 建议安全应用）。
- Phase 10A 进一步拆分为 5 个开发批次：10A-1（工作单基础）→ 10A-2（核心完整流程）→ 10A-3（审核与需求登记）→ 10A-4（生命周期与整合）→ 10A-5（集中封板）。
- Phase 10A 后端测试策略：每批只运行直接相关测试，禁止每批全量 pytest；禁止真实模型调用，统一使用 stub/fake。
- Phase 10A-3 后端实施计划：`docs/development/phase_10a_3_backend_plan.md`。
- Phase 11（原 Phase 10）：GitHub Publication & Release，重编号为 Phase 11，仍仅规划。

### 人工测试待办

1. 按照 `docs/local_uat_plan.md` 逐场景执行人工 UAT。
2. 如需验证 AI 评审流程，在 `.env` 中配置有效 `ZAI_API_KEY` 后重启 Worker。
3. 将测试结果填入 UAT 测试清单和发现记录。

## Phase 9 完成状态（历史）

Phase 9：Release Preparation，已完成（自动化部分）。产品截图等待人工补充。

### Phase 9 交付清单

| 交付项 | 路径 | 状态 |
| --- | --- | --- |
| 中文 GitHub README | `README.md` | 已完成 |
| 仓库元数据建议 | `docs/github_repository_metadata.md` | 已完成 |
| MIT License | `LICENSE` | 已完成 |
| Security Policy | `SECURITY.md` | 已完成 |
| Contributing Guide | `CONTRIBUTING.md` | 已完成 |
| GitHub Actions CI | `.github/workflows/ci.yml` | 已完成 |
| Release Checklist | `docs/release_checklist.md` | 已完成 |
| 产品截图 | `docs/screenshots/` | 人工待办 |

## 上一阶段（Phase 8）摘要

- Phase 8 final chain：`7d783b3` → `542897d`。
- Requirement Registry 和 Evaluation Dashboard 页面激活。
- non-real_model 全量回归：2275 passed，4 skipped，3 deselected，0 failed，0 errors。

## Migration 状态

- alembic heads：0006
- alembic current（开发库）：0006
- versions 目录：0001～0006，无多余 revision

## 当前测试基线

- Phase 8 最终回归：2275 passed，4 skipped，3 deselected，0 failed，0 errors，2 warnings。
- External real_model tests：默认跳过。

## 下一步

- Phase 10A-2 后端已封板，正式前端待 React 集成。
- Phase 10A-3 后端实施计划已完成：`docs/development/phase_10a_3_backend_plan.md`。
- 进入 Phase 10A-3 后端开发：人工审核任务 + 需求登记。
