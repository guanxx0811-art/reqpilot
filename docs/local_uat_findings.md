# ReqPilot 本地 UAT 初始发现

> ⚠️ **本文档为 Phase 9.5 启动阶段历史基线，不再作为实时状态台账维护。**
>
> 后续实时问题和需求请查看 **[docs/uat_issue_register.md](uat_issue_register.md)**。
> 本文档内容保留为原始记录，状态不再更新。

> Phase 9.5：Local UAT & Product Adjustment
>
> 核验日期：2026-07-29
> Branch：phase-9-5-local-uat
> HEAD：021d621（原始基线；实际 HEAD 已前进至 6ca0c43）
> 本地环境：Windows 11 Home China 10.0.26200，Python 3.12，Docker Desktop

## 核验基线

| 项目 | 状态 | 详情 |
| --- | --- | --- |
| Git branch | ✅ | phase-9-5-local-uat |
| Git HEAD | ✅ | 021d621 |
| Git parent | ✅ | b0ff264 |
| Git workspace | ✅ | clean |
| Git remote | ✅ | 无（预期） |
| Alembic current | ✅ | 0006 (head) |
| Alembic heads | ✅ | 0006 |

## Docker 服务状态

| 服务 | 容器名 | 状态 |
| --- | --- | --- |
| PostgreSQL 17 | reqpilot-postgres | Up (healthy) |
| Qdrant v1.18.3 | reqpilot-qdrant | Up (running) |

## Migration 状态

- Alembic current: 0006 (head) ✅
- Alembic heads: 0006 ✅
- Migration 与预期一致

## API 状态

| 端点 | 方法 | 状态 | 详情 |
| --- | --- | --- | --- |
| /health | GET | ✅ 200 | `{"status":"ok"}` |
| /docs | GET | ✅ 200 | OpenAPI 文档正常渲染 |
| /openapi.json | GET | ✅ 200 | OpenAPI 3.1.0，18 paths |
| /projects | GET | ✅ 200 | 空列表/有数据均正常 |
| /projects | POST | ✅ 201 | 创建成功 |
| /projects/{id} | GET | ✅ 200 | 返回正确数据 |
| /projects/{id}/documents | GET | ✅ 200 | 空列表/有数据均正常 |
| /projects/{id}/documents | POST | ✅ 201 | 创建成功 |
| /projects/{id}/requirements | GET | ✅ 200 | 空列表正常 |
| /evaluations/phase7/baseline | GET | ✅ 200 | 返回完整 baseline |
| /projects/{id}/retrieval/search | POST | ❌ 500 | API key 为空时抛异常，返回非 JSON |
| 非法 UUID | — | ✅ 422 | 标准 Pydantic 校验错误 |
| 不存在 Project | — | ✅ 404 | 中文消息："Project xxx 不存在" |

## Streamlit 状态

| 项目 | 状态 | 详情 |
| --- | --- | --- |
| 端口可访问 | ✅ | http://localhost:8501 返回 200 |
| HTML 内容 | ✅ | 正常渲染 |
| 页面 title | ⚠️ | 显示 "Streamlit" 而非 "ReqPilot" |

## Worker 状态

| 项目 | 状态 | 详情 |
| --- | --- | --- |
| 启动 | ❌ | `ValueError: api_key 不能为空白` |
| 根因 | — | `ZhipuModelGateway.__init__` 构造时校验 api_key 非空 |
| 影响 | — | Worker 无法启动，所有 Review 执行路径 Blocked |
| 分类 | — | 预期行为，非缺陷 |

## Evaluation Baseline 状态

| 指标 | 值 |
| --- | --- |
| total_cases | 22 ✅ |
| executed_cases | 22 ✅ |
| failed_cases | 0 ✅ |
| real_model_used | false ✅ |
| token_usage_available | false ✅ |
| recommendation | ready_for_demo ✅ |
| all_correct_rate | 0.909 |
| avg_citation_completeness | 0.955 |
| avg_field_completeness | 0.955 |
| category_match_rate | 0.955 |
| human_decision_match_rate | 1.0 |
| schema_valid_rate | 0.955 |
| configurations | 1 |
| per_case_results | 22 |
| errors | 0 |

## 已自动验证的非模型场景

以下场景已通过 API 调用自动验证：

1. ✅ FastAPI health endpoint 正常响应
2. ✅ OpenAPI 文档可访问
3. ✅ Project 创建和列表查询
4. ✅ Document 创建和列表查询
5. ✅ Requirement Registry 空状态
6. ✅ Evaluation Dashboard API 数据完整
7. ✅ 404 错误返回安全中文消息
8. ✅ 422 校验错误返回标准格式
9. ✅ Streamlit 端口可访问
10. ✅ Migration 状态正确

## 未验证场景（需要人工操作）

以下场景需要人工在 Streamlit UI 中验证：

1. UAT-02-3：选择 Project（UI 交互）
2. UAT-02-4：切换 Project（session_state 清理）
3. UAT-02-5：空状态 UI 展示
4. UAT-08-1：API 未启动时的错误提示
5. UAT-08-3：页面刷新后的状态保持
6. UAT-08-4：重复点击保护
7. UAT-09 全部：用户体验（标题、导航、文案、加载、反馈）

## 因真实模型限制而 Blocked 的场景

以下场景因 ZAI_API_KEY 为空而被阻塞：

1. 🔒 UAT-01-6：Worker 启动
2. 🔒 UAT-03-2：文件上传后台摄入
3. 🔒 UAT-03-3：粘贴文本后台摄入
4. 🔒 UAT-04 全部：AI 需求评审（ReviewRun 执行依赖 Worker）
5. 🔒 UAT-05 全部：Human Review（依赖 ReviewRun）
6. 🔒 UAT-06-2/3/4：Requirement Registry 非空状态
7. 🔒 Retrieval 检索

以上均需在 `.env` 中配置有效 `ZAI_API_KEY` 后重新验证。

## 本轮发现的全部问题

| ID | 场景 | 级别 | 问题 | 复现步骤 | 预期 | 实际 | 建议处理 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| UAT-F-001 | UAT-01-5 | Minor | Streamlit 页面 HTML title 为 "Streamlit" 而非 "ReqPilot" | 浏览器打开 http://localhost:8501 查看标签页标题 | 显示 "ReqPilot" | 显示 "Streamlit" | `st.set_page_config` 可能未在第一个 Streamlit 命令处调用，或 Streamlit 默认行为覆盖。建议检查 `run()` 中 set_page_config 位置 |
| UAT-F-002 | UAT-01-6 | 已知限制 | Worker 在 ZAI_API_KEY 为空时无法启动 | 无 .env 或 ZAI_API_KEY=空，运行 Worker | Worker 启动或给出明确引导 | 抛出 `ValueError: api_key 不能为空白` 并退出 | Worker 是已知的 ZAI_API_KEY 前提，README 已说明。可在错误消息中增加引导文案（如 "请配置 .env 中的 ZAI_API_KEY"），但非 UAT 阻塞 |
| UAT-F-003 | API | Major | Retrieval search 在 API key 为空时返回 500 + 纯文本 "Internal Server Error"，非 JSON | `POST /projects/{id}/retrieval/search` 且 ZAI_API_KEY 为空 | 返回 JSON 格式错误（如 `{"detail":"model_unavailable"}`） | HTTP 500 + text/plain "Internal Server Error" | 网关构造时 `ValueError` 未被 FastAPI error handler 捕获。建议在 API 依赖注入或 endpoint 层增加 try/except 转换为安全 JSON 错误 |
| UAT-F-004 | API | 已知限制 | `GET /projects/{id}/review-runs` 返回 404——该端点不存在 | 尝试列出 ReviewRuns | API 返回列表或明确说明端点不存在 | 404 Not Found | Phase 6 已知 API 缺口（ROADMAP 已记录），非新增问题 |
| UAT-F-005 | 环境 | 已知限制 | .env 文件不存在 | 项目目录下无 .env 文件 | 有 .env 文件（可从 .env.example 复制） | 无 .env，全部使用默认值 | README 已说明 `cp .env.example .env`，人工操作步骤 |
| UAT-F-006 | 文档 | Minor | Home.py 中 Phase 描述为 "Phase 6：Streamlit 产品界面"，但实际已到 Phase 9 | 查看 Streamlit 首页 "当前阶段" 区域 | 显示当前最新 Phase | 显示 "Phase 6" | Home.py 硬编码的文案未随 Phase 更新，建议改为动态或更新到当前阶段 |
| UAT-F-007 | UAT-01-5 | Blocker | 使用标准 `uv run streamlit run apps/web/Home.py` 启动后，所有 `apps/web/pages/` 页面报 `ModuleNotFoundError: No module named 'apps'` | 1. `uv run streamlit run apps/web/Home.py` 2. 浏览器切换到任意子页面 | 各页面正常加载 | 页面报 ModuleNotFoundError | **已修复（Resolved）**。根因：`pyproject.toml` 中 `[tool.hatch.build.targets.wheel]` 仅配置 `packages = ["src/reqpilot"]`，`apps` 未注册为可安装 Python 包。Streamlit 多页加载不依赖 CWD 的 `sys.path`，需 `apps` 为正式安装包。修复方式：`packages = ["src/reqpilot", "apps"]`。修复后七个页面导入正常，标准命令启动通过 |

## 问题汇总

| 级别 | 数量 | 列表 |
| --- | --- | --- |
| Blocker | 1 | UAT-F-007（**已修复**） |
| Major | 1 | UAT-F-003 |
| Minor | 2 | UAT-F-001, UAT-F-006 |
| UAT-F-008 | UAT-09-1 | Minor | Streamlit 全局导航使用英文文件名自动生成菜单（Home / ai review / document manager 等），与应用主体中文内容不一致 | 打开 Streamlit 页面，查看左侧导航菜单 | 菜单显示中文名称 | 菜单显示英文文件名转换的名称 | **已修复，待浏览器人工确认**。e191dc9 初始提交使用 `st.navigation` + `st.Page` 中文 title，但页面路径 `apps/web/pages/xxx.py` 相对入口文件 `apps/web/Home.py` 解析为错误的双层路径。本次修正使用 `Path(__file__).resolve().parent / "pages"` 构建绝对路径。六个源文件存在性已验证，AppTest 无异常，Streamlit 日志零错误。中文菜单：首页 / AI 需求评审 / 文档管理 / 评估看板 / 人工审核 / 项目工作区 / 需求登记表。浏览器菜单点击确认保留为人工 UAT 项 |

## 问题汇总

| 级别 | 数量 | 列表 |
| --- | --- | --- |
| Blocker | 1 | UAT-F-007（**已修复**） |
| Major | 1 | UAT-F-003 |
| Minor | 3 | UAT-F-001, UAT-F-006, UAT-F-008（**已修复**） |
| 已知限制 | 3 | UAT-F-002, UAT-F-004, UAT-F-005 |
| Enhancement | 0 | — |

## 未发现问题说明

本轮自动基线核验覆盖了 API 健康、Project/Document CRUD、Evaluation baseline、错误处理等基础路径。以上列出的问题为自动核验发现；**本轮自动基线核验未发现问题，不代表人工 UAT 已通过**。未被执行的人工 UI 测试场景可能存在额外问题。

## 下一步人工测试入口

1. 复制 `.env.example` 为 `.env`（如尚未创建）
2. 启动 FastAPI：`uv run --locked --default-index https://pypi.org/simple python -m uvicorn apps.api.main:app --reload`
3. 启动 Streamlit：`uv run --locked --default-index https://pypi.org/simple streamlit run apps/web/Home.py`
4. 按照 `docs/local_uat_plan.md` 逐场景验证
5. 将实际结果填入测试清单
6. 如需验证 AI 评审流程，配置有效 `ZAI_API_KEY` 后重新启动 Worker
