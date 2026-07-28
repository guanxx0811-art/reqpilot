# ReqPilot 本地 UAT 测试清单

> Phase 9.5：Local UAT & Product Adjustment
>
> 生成日期：2026-07-29
> Branch：phase-9-5-local-uat
> 基线 HEAD：021d621

## 概述

本文档是 ReqPilot 本地用户验收测试（UAT）的完整操作清单。目标是在正式 GitHub 发布前，完成本地真实用户路径验证。

**重要约束：**

- 当前环境未配置 ZAI_API_KEY，所有真实模型调用（embedding-3、rerank-pro、GLM-5.2）不可用。
- Worker 因缺少 API key 无法启动，ReviewRun 执行路径不可测试。
- 上传/粘贴文档的后台摄入需要 embedding，不可测试。
- 以上均为预期限制，非缺陷。

## 问题分类

### Blocker

- 核心用户流程无法继续
- 服务无法启动
- 数据错误或数据丢失
- 跨 Project 数据泄漏
- 权限或状态机错误
- 应用崩溃
- 真实操作与页面结果明显不一致

必须解决后才能通过 UAT。

### Major

- 核心功能可继续，但结果不正确
- 用户容易做出错误操作
- 重要状态或错误信息缺失
- 页面和 API 契约不一致

原则上必须解决。

### Minor

- 文案不清楚
- 布局或展示问题
- 非核心操作不顺
- 不影响数据和主流程

集中评估，不逐项立即修改。

### Enhancement

- 新功能、新筛选器、新报表、新自动化、新模型能力
- 当前需求之外的优化
- 只进入 Backlog，不在 Phase 9.5 自动实施

---

## UAT-01：环境与服务

### UAT-01-1：PostgreSQL 服务

| 项目 | 内容 |
| --- | --- |
| 前置条件 | Docker Desktop 已启动 |
| 操作步骤 | `docker compose ps` |
| 预期结果 | reqpilot-postgres 状态为 healthy |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | |

### UAT-01-2：Qdrant 服务

| 项目 | 内容 |
| --- | --- |
| 前置条件 | Docker Desktop 已启动 |
| 操作步骤 | `docker compose ps` |
| 预期结果 | reqpilot-qdrant 状态为 running |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | Qdrant v1.18.3 无内建 healthcheck，确认 running 即可 |

### UAT-01-3：Database Migration

| 项目 | 内容 |
| --- | --- |
| 前置条件 | PostgreSQL healthy |
| 操作步骤 | `uv run --locked --default-index https://pypi.org/simple alembic current` |
| 预期结果 | 输出 `0006 (head)` |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | |

### UAT-01-4：FastAPI 服务

| 项目 | 内容 |
| --- | --- |
| 前置条件 | 已执行启动命令 |
| 操作步骤 | `curl http://localhost:8000/health` |
| 预期结果 | `{"status":"ok"}` |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | |

### UAT-01-5：Streamlit 服务

| 项目 | 内容 |
| --- | --- |
| 前置条件 | FastAPI 已启动 |
| 操作步骤 | 浏览器打开 http://localhost:8501 |
| 预期结果 | 页面正常加载，显示 ReqPilot 标题和导航 |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | 注意检查浏览器 title 是否正确显示 |

### UAT-01-6：Worker 服务

| 项目 | 内容 |
| --- | --- |
| 前置条件 | .env 中 ZAI_API_KEY 已配置有效值 |
| 操作步骤 | `uv run --locked --default-index https://pypi.org/simple python -m apps.worker.main` |
| 预期结果 | Worker 启动，输出 "Worker xxx starting"，无立即退出 |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | ⚠️ 需要真实 ZAI_API_KEY。无 API key 时 Worker 无法启动（预期行为） |

---

## UAT-02：Project Workspace

### UAT-02-1：创建 Project

| 项目 | 内容 |
| --- | --- |
| 前置条件 | FastAPI 已启动，Streamlit 已启动 |
| 操作步骤 | 在 Streamlit 项目工作区页面，输入名称和描述，点击创建 |
| 预期结果 | 项目创建成功，显示成功提示，项目列表刷新 |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | 使用虚构名称，建议包含 "UAT" 标识 |

### UAT-02-2：Project 列表

| 项目 | 内容 |
| --- | --- |
| 前置条件 | 至少创建一个 Project |
| 操作步骤 | 查看项目工作区首页 |
| 预期结果 | 显示已有项目列表，含名称、状态、创建时间 |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | |

### UAT-02-3：选择 Project

| 项目 | 内容 |
| --- | --- |
| 前置条件 | 至少创建一个 Project |
| 操作步骤 | 在项目工作区选择一个 Project |
| 预期结果 | 侧边栏显示当前项目名称，下游页面可访问 |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | |

### UAT-02-4：切换 Project

| 项目 | 内容 |
| --- | --- |
| 前置条件 | 存在至少两个 Project |
| 操作步骤 | 从 Project A 切换到 Project B |
| 预期结果 | 下游状态清理（文档列表、需求列表等刷新为 Project B 数据） |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | |

### UAT-02-5：空状态与错误提示

| 项目 | 内容 |
| --- | --- |
| 前置条件 | 未选择 Project 或选择空 Project |
| 操作步骤 | 访问文档管理、需求登记表等页面 |
| 预期结果 | 显示清晰的空状态说明，而非报错 |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | |

---

## UAT-03：Document Manager

### UAT-03-1：创建 Document

| 项目 | 内容 |
| --- | --- |
| 前置条件 | 已选择 Project |
| 操作步骤 | 在文档管理页面创建 Document，输入标题 |
| 预期结果 | Document 创建成功，列表刷新 |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | |

### UAT-03-2：上传文件

| 项目 | 内容 |
| --- | --- |
| 前置条件 | 已选择 Project，已创建 Document |
| 操作步骤 | 上传一个 PDF/TXT 文件 |
| 预期结果 | Version 创建成功，显示解析状态 |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | ⚠️ 需要 ZAI_API_KEY 才能完成 embedding 索引。无 key 时解析状态会失败 |

### UAT-03-3：粘贴文本

| 项目 | 内容 |
| --- | --- |
| 前置条件 | 已选择 Project，已创建 Document |
| 操作步骤 | 粘贴一段虚构文本 |
| 预期结果 | Version 创建成功，显示解析状态 |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | ⚠️ 需要 ZAI_API_KEY 才能完成 embedding 索引 |

### UAT-03-4：Version 列表

| 项目 | 内容 |
| --- | --- |
| 前置条件 | Document 下存在 Version |
| 操作步骤 | 查看 Document 的版本列表 |
| 预期结果 | 显示版本号、来源类型、解析状态、创建时间 |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | |

### UAT-03-5：错误提示

| 项目 | 内容 |
| --- | --- |
| 前置条件 | 已选择 Project |
| 操作步骤 | 尝试创建空标题 Document、上传超限文件 |
| 预期结果 | 显示清晰的错误提示，不显示 traceback |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | |

---

## UAT-04：AI 需求评审

### UAT-04-1：Review Workflow 入队

| 项目 | 内容 |
| --- | --- |
| 前置条件 | 存在包含已索引 Document 的 Project，Worker 已启动 |
| 操作步骤 | 在 AI 评审页面选择数据源并发起评审 |
| 预期结果 | Workflow 入队成功，显示 execution ID 和状态 |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | ⚠️ 需要 ZAI_API_KEY（Review Run 创建需要 worker 处理）。无 key 时不可测试 |

### UAT-04-2：Workflow 状态查询

| 项目 | 内容 |
| --- | --- |
| 前置条件 | ReviewRun 已存在 |
| 操作步骤 | 刷新状态或轮询查询 |
| 预期结果 | 显示当前 Workflow 和 ReviewRun 状态 |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | ⚠️ 依赖 UAT-04-1 |

### UAT-04-3：Evidence 展示

| 项目 | 内容 |
| --- | --- |
| 前置条件 | ReviewRun 已执行，存在 Evidence |
| 操作步骤 | 查看评审结果中的 Evidence 卡片 |
| 预期结果 | 每条 Evidence 显示引用、文本片段、来源文档、页码 |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | ⚠️ 依赖 UAT-04-1 |

### UAT-04-4：Review 失败时的安全提示

| 项目 | 内容 |
| --- | --- |
| 前置条件 | ReviewRun 执行失败（如模型不可用） |
| 操作步骤 | 查看评审页面 |
| 预期结果 | 显示安全错误码，不暴露 API key、traceback、SQL |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | ⚠️ 依赖 UAT-04-1 |

---

## UAT-05：Human Review

### UAT-05-1：Awaiting Human 状态展示

| 项目 | 内容 |
| --- | --- |
| 前置条件 | ReviewRun 进入 AWAITING_REVIEW 状态 |
| 操作步骤 | 进入人工审核页面 |
| 预期结果 | 显示待审核的候选需求和决策控件 |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | ⚠️ 需要 ZAI_API_KEY（依赖完整 Review 流程） |

### UAT-05-2：Approve

| 项目 | 内容 |
| --- | --- |
| 前置条件 | ReviewRun 处于 AWAITING_REVIEW |
| 操作步骤 | 对候选需求点击 Approve |
| 预期结果 | 提交成功，状态更新，显示反馈 |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | ⚠️ 依赖 UAT-05-1 |

### UAT-05-3：Reject

| 项目 | 内容 |
| --- | --- |
| 前置条件 | ReviewRun 处于 AWAITING_REVIEW |
| 操作步骤 | 对候选需求点击 Reject，填写理由 |
| 预期结果 | 提交成功，状态更新 |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | ⚠️ 依赖 UAT-05-1 |

### UAT-05-4：重复提交保护

| 项目 | 内容 |
| --- | --- |
| 前置条件 | 已完成一次 decision 提交 |
| 操作步骤 | 使用相同 submission_id 再次提交 |
| 预期结果 | 返回幂等响应，不创建重复 decision |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | ⚠️ 依赖 UAT-05-1 |

---

## UAT-06：Requirement Registry

### UAT-06-1：空列表状态

| 项目 | 内容 |
| --- | --- |
| 前置条件 | 已选择无需求的 Project |
| 操作步骤 | 进入需求登记表页面 |
| 预期结果 | 显示空状态提示，不报错 |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | |

### UAT-06-2：非空列表

| 项目 | 内容 |
| --- | --- |
| 前置条件 | Project 中存在已确认的 Requirement |
| 操作步骤 | 进入需求登记表页面 |
| 预期结果 | 列表显示 requirement 概要信息 |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | ⚠️ 依赖完整 Review 流程 |

### UAT-06-3：类型和状态过滤

| 项目 | 内容 |
| --- | --- |
| 前置条件 | 存在多条不同类型/状态的 Requirement |
| 操作步骤 | 使用过滤控件切换类型和状态 |
| 预期结果 | 列表按条件过滤 |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | ⚠️ 依赖 UAT-06-2 |

### UAT-06-4：Requirement 详情

| 项目 | 内容 |
| --- | --- |
| 前置条件 | 存在 Requirement |
| 操作步骤 | 点击 Requirement 查看详情 |
| 预期结果 | 显示完整信息：Evidence、Issues、Decisions、ActionItems |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | ⚠️ 依赖 UAT-06-2 |

---

## UAT-07：Evaluation Dashboard

### UAT-07-1：Baseline 数据加载

| 项目 | 内容 |
| --- | --- |
| 前置条件 | FastAPI 已启动 |
| 操作步骤 | 进入评估看板页面 |
| 预期结果 | 显示 Phase 7 deterministic baseline 数据 |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | |

### UAT-07-2：指标展示

| 项目 | 内容 |
| --- | --- |
| 前置条件 | Baseline 已加载 |
| 操作步骤 | 查看六项指标 |
| 预期结果 | all_correct_rate、avg_citation_completeness、avg_field_completeness、category_match_rate、human_decision_match_rate、schema_valid_rate 均有值 |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | |

### UAT-07-3：real_model_used 标识

| 项目 | 内容 |
| --- | --- |
| 前置条件 | Baseline 已加载 |
| 操作步骤 | 查看页面上的模型使用状态 |
| 预期结果 | 明确显示 real_model_used=false，token_usage_available=false |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | |

### UAT-07-4：Per-case 结果

| 项目 | 内容 |
| --- | --- |
| 前置条件 | Baseline 已加载 |
| 操作步骤 | 查看 per-case 结果列表 |
| 预期结果 | 22 条 case 结果，每条含 case_id、metrics、prediction_source |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | |

### UAT-07-5：Baseline 不可用状态

| 项目 | 内容 |
| --- | --- |
| 前置条件 | Baseline JSON 文件不存在或格式错误 |
| 操作步骤 | 进入评估看板页面 |
| 预期结果 | 显示清晰的错误提示，不崩溃 |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | 可手动重命名 `evals/phase7/phase7_baseline_report.json` 模拟 |

---

## UAT-08：异常和恢复

### UAT-08-1：API 未启动

| 项目 | 内容 |
| --- | --- |
| 前置条件 | FastAPI 未启动 |
| 操作步骤 | 访问 Streamlit 页面并执行操作 |
| 预期结果 | 显示 "无法连接到 API 服务" 安全提示，不崩溃 |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | |

### UAT-08-2：非法或失效 ID

| 项目 | 内容 |
| --- | --- |
| 前置条件 | FastAPI 已启动 |
| 操作步骤 | 浏览器中访问不存在的 Project/Document URL |
| 预期结果 | 显示 "未找到" 提示 |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | |

### UAT-08-3：页面刷新

| 项目 | 内容 |
| --- | --- |
| 前置条件 | 已选择 Project，已进入子页面 |
| 操作步骤 | 刷新浏览器页面 |
| 预期结果 | session_state 保留当前 project_id，下游数据正确加载 |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | |

### UAT-08-4：重复点击

| 项目 | 内容 |
| --- | --- |
| 前置条件 | 在创建 Project/Document 表单中 |
| 操作步骤 | 快速连续点击两次提交按钮 |
| 预期结果 | 不创建重复记录，不报错或安全报错 |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | |

### UAT-08-5：安全错误信息

| 项目 | 内容 |
| --- | --- |
| 前置条件 | 触发各种错误场景 |
| 操作步骤 | 检查所有错误提示 |
| 预期结果 | 不显示 traceback、SQL 语句、secret、本地文件路径、API key |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | |

---

## UAT-09：基本用户体验

### UAT-09-1：页面标题和导航

| 项目 | 内容 |
| --- | --- |
| 前置条件 | Streamlit 已启动 |
| 操作步骤 | 浏览各个页面 |
| 预期结果 | 每个页面有明确的标题，导航清晰可用 |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | |

### UAT-09-2：中文文案

| 项目 | 内容 |
| --- | --- |
| 前置条件 | 已进入各页面 |
| 操作步骤 | 检查按钮、标签、提示文案 |
| 预期结果 | 使用中文，无翻译遗漏或中英混杂 |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | |

### UAT-09-3：空状态说明

| 项目 | 内容 |
| --- | --- |
| 前置条件 | 各页面的空数据状态 |
| 操作步骤 | 检查空状态下的文案 |
| 预期结果 | 有明确的操作引导，不只是空白 |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | |

### UAT-09-4：加载状态

| 项目 | 内容 |
| --- | --- |
| 前置条件 | 执行需要网络等待的操作 |
| 操作步骤 | 观察加载过程 |
| 预期结果 | 有 spinner 或加载提示，不会长时间无响应 |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | |

### UAT-09-5：反馈机制

| 项目 | 内容 |
| --- | --- |
| 前置条件 | 执行创建、修改等操作 |
| 操作步骤 | 观察操作完成后的反馈 |
| 预期结果 | 成功有确认提示，失败有错误说明 |
| 实际结果 | |
| Pass / Fail / Blocked | |
| 问题编号 | |
| 备注 | |

---

## 附录：需要真实模型的场景汇总

以下场景必须在 `.env` 中配置有效 `ZAI_API_KEY` 后才能验证：

| 场景 | 依赖模型 | 受阻步骤 |
| --- | --- | --- |
| Document 上传/粘贴完整流程 | embedding-3 | 后台摄入的 embedding 生成 |
| Retrieval 检索 | embedding-3 + rerank-pro | 检索请求的向量化和重排 |
| ReviewRun 执行 | GLM-5.2 | Worker 的 AI 提取和分析 |
| Human Review 流程 | GLM-5.2 | 依赖 ReviewRun 执行结果 |
| Requirement Registry 非空 | GLM-5.2 | 依赖 ReviewRun 产生需求 |
| Worker 启动 | GLM-5.2 | ModelGateway 构造验证 API key |
