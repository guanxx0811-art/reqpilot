# 产品截图

> 当前环境无 Playwright、Chromium 或其他可用的浏览器自动化工具。以下为人工截图步骤。
> 
> 这是 Phase 9 唯一的非阻塞人工待办项。其余发布准备任务均已完成自动化。

## 前提条件

- 已启动 Docker Compose 基础服务（PostgreSQL + Qdrant）。
- 已运行 `alembic upgrade head`。
- 已启动 FastAPI：`uv run --locked --default-index https://pypi.org/simple python -m uvicorn apps.api.main:app --reload`
- 已启动 Streamlit：`uv run --locked --default-index https://pypi.org/simple streamlit run apps/web/Home.py`
- 已创建 Demo 项目并上传测试文档（参考 `evals/phase7/demo_scenarios.md`）。

## 截图清单

### 1. Project Workspace（项目工作区）

- **页面**：Streamlit 侧边栏 → "项目工作区"。
- **内容**：展示项目列表、项目详情和已关联的文档。
- **推荐尺寸**：1920×1080。
- **隐私检查**：不包含真实项目名称、客户信息或本机绝对路径。

### 2. Requirement Registry（需求登记表）

- **页面**：Streamlit 侧边栏 → "需求登记表"。
- **内容**：展示已提取的正式需求列表、需求类型、状态和 Evidence 数量。
- **前置条件**：至少完成一次 AI 评审（通过 Worker 执行），使需求数据可用。
- **推荐尺寸**：1920×1080。
- **隐私检查**：不包含真实需求内容和敏感业务数据。

### 3. Evaluation Dashboard（评估看板）

- **页面**：Streamlit 侧边栏 → "评估看板"。
- **内容**：展示 Phase 7 deterministic baseline 聚合指标、per-case 结果和配置。
- **推荐尺寸**：1920×1080。
- **隐私检查**：不包含真实 API Key 或个人数据。

## 保存位置

所有截图保存到 `docs/screenshots/`，使用 PNG 格式，命名采用：

- `01_project_workspace.png`
- `02_requirement_registry.png`
- `03_evaluation_dashboard.png`

## 截图完成后的操作

1. 确认三张截图均已保存且不含隐私信息。
2. 在 `docs/release_checklist.md` 中勾选「产品截图」一项。
3. 将截图纳入后续 commit。

## 如果无法启动应用

如果应用当前无法在本地启动（如缺少真实模型 API Key），可以使用 Streamlit 开发模式截图：

1. Streamlit 页面在无后端时仍可显示 UI 框架和导航。
2. 截图时应注明 `real_model_used=false` 且页面可能显示空数据状态。
3. 在 Release Checklist 中备注截图时的实际运行状态。
