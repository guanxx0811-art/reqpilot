# ReqPilot Phase 9.5 UAT 问题与需求台账

> 本文档是 Phase 9.5 问题和需求的唯一实时台账。
> `docs/local_uat_findings.md` 保留为 UAT 启动阶段的历史基线，后续状态、修复提交和验收结果只在本台账维护。

## 维护规则

1. 本文档是 Phase 9.5 问题和需求的唯一实时来源，不再在多个文档重复维护同一条记录。
2. Git 历史和实际测试输出优先于文字描述。
3. 每次 Claude Code 完成问题修复或需求实现后，必须：
   - 更新对应记录状态；
   - 填写根因或实现方案；
   - 填写实际修改范围；
   - 填写提交 hash；
   - 填写测试和质量门结果；
   - 更新汇总统计；
   - 更新变更日志；
   - 不得自行标记 Closed。
4. 用户提供新问题或需求时：
   - 先新增记录，分配下一个未使用的 UAT-F 编号；
   - 问题先完成复现和根因调查；
   - 需求先完成范围和验收标准确认；
   - 未批准前不得修改代码。
5. Claude Code 不得自行将记录标记为 Closed；需要浏览器验证的记录必须由用户确认后才能 Closed。
6. 没有提交或验证证据时，不得标记为 Fixed 或 Verified。

## 状态定义

| 状态 | 含义 | 谁可以设置 |
| --- | --- | --- |
| New | 已记录，尚未完成事实确认 | Claude Code |
| Confirmed | 问题已复现，或需求内容已澄清 | Claude Code |
| Approved | 用户已批准进入修改或实现 | 仅用户 |
| In Progress | Claude Code 正在处理 | Claude Code |
| Fixed | 代码或文档修改完成，质量门尚未全部完成 | Claude Code |
| Verified | 自动测试和质量门通过 | Claude Code |
| Closed | 用户已完成人工验收并确认关闭 | 仅用户 |
| Rejected | 经确认不处理 | 用户或 Claude Code（需说明理由） |
| Deferred | 明确延期，不属于当前 Phase 9.5 修复范围 | 用户或 Claude Code（需说明理由） |

## 汇总统计

| 统计项 | 数量 |
| --- | --- |
| 问题总数 | 4 |
| 需求总数 | 3 |
| Blocker | 1 |
| Major | 1 |
| Minor | 2 |
| High | 1 |
| Medium | 1 |
| Low | 0 |
| New | 1 |
| Confirmed | 2 |
| Approved | 0 |
| In Progress | 1 |
| Fixed | 0 |
| Verified | 2 |
| Closed | 0 |
| Rejected | 0 |
| Deferred | 1 |

## 问题与需求汇总表

| ID | 类型 | 标题 | 严重级别 / 优先级 | 状态 | 负责人 | 修复/实现提交 | 人工确认 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| UAT-F-001 | 问题 | Streamlit 页面 HTML title 显示 "Streamlit" 而非 "ReqPilot" | Minor | New | Claude Code | — | 待确认 |
| UAT-F-003 | 问题 | Retrieval search 无 API key 时返回 HTTP 500 + 纯文本 | Major | Confirmed | Claude Code | — | 待确认 |
| UAT-F-004 | 需求 | 缺少 GET /projects/{id}/review-runs 列表接口 | Medium | Deferred | — | — | 不适用 |
| UAT-F-006 | 问题 | Home.py 首页仍显示 "Phase 6" 过时文案 | Minor | Confirmed | Claude Code | — | 待确认 |
| UAT-F-007 | 问题 | 子页面 ModuleNotFoundError: No module named 'apps' | Blocker | Verified | Claude Code | `2dcae78` | 待确认 |
| UAT-F-008 | 需求 | Streamlit 左侧导航菜单中文化 | Medium | Verified | Claude Code | `e191dc9` `198b78b` `6ca0c43` | 待确认 |
| UAT-F-009 | 需求 | 基于 Untitled UI 重构 ReqPilot Web 产品界面 | High | In Progress | Claude Code | `9eeaa90` `163cccc`（Batch 2） | 待确认 |

## 详细记录

### UAT-F-001：Streamlit 页面 HTML title 显示 "Streamlit" 而非 "ReqPilot"

- 类型：问题
- 状态：New
- 发现日期：2026-07-29
- 发现方式：自动基线核验（curl 检查 HTML `<title>` 标签）
- 负责人：Claude Code
- 相关页面或接口：Streamlit 所有页面
- 关联提交：—
- 人工确认：待确认
- 严重级别：Minor
- 问题描述：浏览器标签页标题可能显示为 "Streamlit" 而非 "ReqPilot"。`Home.py` 中 `st.set_page_config(page_title="ReqPilot")` 已在 `main()` 的第一行调用，但需真实浏览器确认标题是否生效。
- 复现步骤：浏览器打开 http://localhost:8501，查看标签页标题。
- 预期结果：标签页标题显示 "ReqPilot"。
- 实际结果：尚未通过真实浏览器确认。curl 获取的原始 HTML 中 `<title>` 标签内容受 Streamlit 渲染机制影响，不能仅依据 curl 判断。
- 根因：尚未确认。可能原因：`st.set_page_config` 未在第一个 Streamlit 命令处调用，或 Streamlit 默认行为覆盖。
- 修复范围：尚未确定。
- 不修改范围：尚未确定。
- 修复方案：尚未确定。
- 自动验证：尚未执行。
- 人工验收标准：真实浏览器（Chrome/Edge）打开 http://localhost:8501，标签页标题显示 "ReqPilot"。

### UAT-F-003：Retrieval search 无 API key 时返回 HTTP 500 + 纯文本

- 类型：问题
- 状态：Confirmed
- 发现日期：2026-07-29
- 发现方式：自动基线核验（curl POST 请求）
- 负责人：Claude Code
- 相关页面或接口：`POST /projects/{id}/retrieval/search`
- 关联提交：—
- 人工确认：待确认
- 严重级别：Major
- 问题描述：在未配置 ZAI_API_KEY 时，调用 `POST /projects/{id}/retrieval/search` 返回 HTTP 500 和 `text/plain` 格式的 "Internal Server Error"，而非结构化 JSON 错误响应。
- 复现步骤：
  1. 确保 ZAI_API_KEY 为空或未配置。
  2. 使用 curl 或 API 客户端发送 `POST /projects/{valid-uuid}/retrieval/search`。
  3. 观察响应。
- 预期结果：返回 JSON 格式错误（如 `{"detail": "模型服务不可用，请检查 API Key 配置"}`），HTTP 状态码为 503 或 422。
- 实际结果：HTTP 500 + `text/plain`："Internal Server Error"。
- 根因：`ZhipuModelGateway.__init__` 构造时校验 api_key 非空，抛出 `ValueError`。该异常未被 FastAPI error handler 捕获，导致 Starlette/Uvicorn 返回默认 500 纯文本响应。
- 修复范围：尚未确定（待用户授权）。
- 不修改范围：尚未确定。
- 修复方案：在 API 依赖注入或 endpoint 层增加 try/except，将 `ValueError` 转换为安全的结构化 JSON 错误响应。不修改 ModelGateway 的 api_key 校验逻辑。
- 自动验证：尚未执行。
- 人工验收标准：无 API key 时，`POST /projects/{id}/retrieval/search` 返回 JSON 格式错误响应，HTTP 状态码非 500，不暴露 traceback 或内部路径。

### UAT-F-004：缺少 GET /projects/{id}/review-runs 列表接口

- 类型：需求
- 状态：Deferred
- 发现日期：2026-07-29
- 发现方式：自动基线核验
- 负责人：—
- 相关页面或接口：`GET /projects/{id}/review-runs`
- 关联提交：—
- 人工确认：不适用
- 优先级：Medium
- 需求背景：Phase 6 已知 API 缺口（ROADMAP 已记录）。当前 Streamlit AI 评审页面无法列出已有 ReviewRun，只能通过入队后记录 ID 查询单个状态。
- 用户目标：在 AI 评审页面查看当前项目的所有 ReviewRun 历史记录。
- 需求描述：新增 `GET /projects/{pid}/review-runs` 端点，返回该项目的 ReviewRun 列表，含分页和状态过滤。
- 实现范围：不属于 Phase 9.5 范围。Phase 6 已知 API 缺口列表包含此项，ROADMAP 已记录。
- 不包含范围：Phase 9.5 不实现。
- 实现方案：不适用（Deferred）。
- 验收标准：不适用（Deferred）。
- 自动验证：不适用。
- 人工验收标准：不适用。

### UAT-F-006：Home.py 首页仍显示 "Phase 6" 过时文案

- 类型：问题
- 状态：Confirmed
- 发现日期：2026-07-29
- 发现方式：自动基线核验（读取 `apps/web/Home.py` 源码）
- 负责人：Claude Code
- 相关页面或接口：Streamlit 首页（`apps/web/Home.py`）
- 关联提交：—
- 人工确认：待确认
- 严重级别：Minor
- 问题描述：`apps/web/Home.py` 第 53 行 `render_home()` 函数中硬编码 `**Phase 6**：Streamlit 产品界面`，当前实际阶段为 Phase 9.5。首页展示的阶段信息与项目实际进度不一致。
- 复现步骤：浏览器打开 http://localhost:8501，查看首页"当前阶段"区域。
- 预期结果：显示当前实际阶段（Phase 9.5）或动态读取阶段信息。
- 实际结果：显示 "Phase 6：Streamlit 产品界面"。
- 根因：`Home.py` 中 `render_home()` 的 st.markdown 内容为硬编码文案，未随 Phase 演进更新。
- 修复范围：尚未确定（待用户授权）。
- 不修改范围：尚未确定。
- 修复方案：将硬编码文案更新为当前阶段描述，或改为从配置/Roadmap 动态读取。
- 自动验证：尚未执行。
- 人工验收标准：浏览器打开首页，"当前阶段"区域显示与实际阶段一致的描述。

### UAT-F-007：子页面 ModuleNotFoundError: No module named 'apps'

- 类型：问题
- 状态：Verified
- 发现日期：2026-07-29
- 发现方式：人工 UAT（标准 `streamlit run` 启动后切换子页面）
- 负责人：Claude Code
- 相关页面或接口：所有 `apps/web/pages/` 子页面
- 关联提交：`2dcae78`
- 人工确认：待确认
- 严重级别：Blocker
- 问题描述：使用标准命令 `uv run streamlit run apps/web/Home.py` 启动后，切换到任意子页面时抛出 `ModuleNotFoundError: No module named 'apps'`。
- 复现步骤：
  1. `uv run streamlit run apps/web/Home.py`
  2. 浏览器切换到任意子页面（如 AI 需求评审）。
- 预期结果：各子页面正常加载。
- 实际结果：页面报 ModuleNotFoundError。
- 根因：`pyproject.toml` 中 `[tool.hatch.build.targets.wheel]` 仅配置 `packages = ["src/reqpilot"]`，`apps` 未注册为可安装 Python 包。Streamlit 多页加载不依赖 CWD 的 `sys.path`，需 `apps` 为正式安装包。
- 修复范围：`pyproject.toml` 中 `packages` 配置，增加 `"apps"`。
- 不修改范围：不修改任何页面导入逻辑、Streamlit 启动命令、PYTHONPATH。
- 修复方案：`packages = ["src/reqpilot", "apps"]`。
- 自动验证：
  - 标准启动命令 `uv run streamlit run apps/web/Home.py` 启动后，AppTest 无 ModuleNotFoundError。
  - Ruff Check 通过。
  - Ruff Format Check 通过。
  - 导航测试 3 passed。
- 人工验收标准：用户使用标准命令启动 Streamlit 后，浏览器逐页点击，七个页面均正常加载，无 ModuleNotFoundError 或 traceback。

### UAT-F-008：Streamlit 左侧导航菜单中文化

- 类型：需求
- 状态：Verified
- 发现日期：2026-07-29
- 发现方式：人工 UAT
- 负责人：Claude Code
- 相关页面或接口：Streamlit 全局导航（`apps/web/Home.py`）
- 关联提交：`e191dc9` `198b78b` `6ca0c43`
- 人工确认：待确认
- 优先级：Medium
- 需求背景：Streamlit 默认根据 `pages/` 目录下英文文件名自动生成导航菜单（如 "ai review"、"document manager"），与应用主体中文内容不一致。
- 用户目标：左侧导航菜单显示中文名称，与应用内容语言一致。
- 需求描述：使用 `st.navigation` + `st.Page` 显式配置七个中文菜单项，英文 Python 文件名保留不变。
- 实现范围：
  - `apps/web/Home.py`：使用 `st.navigation` + `st.Page` 显式配置七个中文菜单。
  - 页面路径使用 `Path(__file__).resolve().parent / "pages"` 构建绝对路径。
  - 英文 Python 文件名保留不变。
- 不包含范围：
  - 不修改 `apps/web/pages/` 下的任何页面文件内容。
  - 不修改页面文件名。
  - 不新增或删除页面。
- 实现方案：
  1. `e191dc9`：初始实现 `st.navigation` + `st.Page` 中文 title。
  2. `198b78b`：修正页面路径为 `Path(__file__).resolve().parent / "pages"` 绝对路径。
  3. `6ca0c43`：格式化导航测试代码。
- 验收标准：
  - 七个菜单显示中文名称：首页 / AI 需求评审 / 文档管理 / 评估看板 / 人工审核 / 项目工作区 / 需求登记表。
  - 无重复英文导航。
  - 无 Page not found、ModuleNotFoundError 或 traceback。
- 自动验证：
  - 导航测试 3 passed（`tests/unit/web/test_home_navigation.py`）。
  - Ruff Check 通过。
  - Ruff Format Check 通过。
- 人工验收标准：用户浏览器打开 Streamlit，确认七个中文菜单显示正确，逐页点击无报错。

### UAT-F-009：基于 Untitled UI 重构 ReqPilot Web 产品界面

- 类型：需求
- 状态：In Progress
- 发现日期：2026-07-29
- 发现方式：Phase 9.5 规划需求
- 负责人：Claude Code
- 相关页面或接口：所有 Streamlit 页面
- 关联提交：`9eeaa90` `163cccc`（Batch 2 完成）
- 人工确认：待确认
- 优先级：High
- 需求背景：ReqPilot 当前 Streamlit 原型界面需升级为可用于面试展示的现代 B/S SaaS 产品界面。以 Untitled UI 为参考，白色为主色，浅紫色为品牌辅助色。
- 用户目标：建立企业级 SaaS 信息架构和统一设计语言，替换原型界面。
- 需求描述：分 4 批次完成 UI 重构。Batch 2 覆盖：Project 数据契约、Migration 0007、批量 Overview 接口、项目卡片宫格、新建/编辑项目 dialog、首页双状态、浅紫品牌信息提示。
- 实现范围（Batch 2）：
  - Commit 1（`9eeaa90`）数据契约：
    - `alembic/versions/0007_add_project_goal_tags_extend_status.py`：新增 goal(TEXT NULL), tags(JSONB NOT NULL DEFAULT [])，扩展 status CHECK 为 planning/active/completed/archived
    - `src/reqpilot/domain/enums.py`：ProjectStatus 新增 PLANNING/COMPLETED，保留 ARCHIVED
    - `src/reqpilot/domain/projects/entity.py`：新增 goal, tags 字段 + update() 支持
    - `src/reqpilot/domain/projects/repository.py`：新增 ProjectOverview 协议类 + list_overviews()
    - `src/reqpilot/infrastructure/database/models/project.py`：ORM 新增 goal, tags Mapped 列，status CHECK 扩展
    - `src/reqpilot/infrastructure/database/repositories/project_repository.py`：update 支持 goal/tags；list_overviews() 批量聚合查询（correlated scalar subquery）
    - `src/reqpilot/application/services/project_service.py`：create/update 支持 goal/tags；新增 list_project_overviews()
    - `apps/api/schemas/project.py`：Create/Update/Read 新增 goal/tags；新增 ProjectOverviewRead
    - `apps/api/routers/projects.py`：新增 GET /projects/overview；create/update 支持 goal/tags
    - `apps/web/api_client.py`：新增 ProjectOverviewInfo DTO, list_project_overviews(), update_project(), get_project(), _patch()
  - Commit 2（`163cccc`）UI 重构：
    - `apps/web/Home.py`：双状态首页（未选择→引导+新建+最近项目；已选择→项目概览+四项指标+快捷操作）；删除 Phase 9.5/快速开始/功能模块/开发说明
    - `apps/web/pages/project_workspace.py`：卡片宫格（3列→2列→1列）、搜索+状态筛选（本地）、st.dialog 新建/编辑项目
    - `apps/web/theme.py`：STATUS_STYLE_MAP 新增 planning/archived
    - `apps/web/components/loading_states.py`：show_empty/show_no_selection 改用浅紫 render_inline_notice
- 不包含范围（Batch 2）：
  - 不实现最近活动（最近文档/Review Run/需求）
  - 不实现品牌区置顶（Streamlit st.navigation 限制）
  - 不实现删除/归档/搜索 API/分页
  - 不重构 Batch 3 业务页面
  - 不新增第三方依赖
  - 不调用真实模型
  - 不运行全量 pytest
- 实现方案：按 `docs/ReqPilot_UI_Batch2_Implementation_ClaudeCode_Prompt.md` 执行。
- 验收标准（Batch 2）：
  - Project goal/tags 字段全链路贯通
  - Status 四值（planning/active/completed/archived），archived 保持兼容
  - GET /projects/overview 批量聚合带四项统计
  - 项目中心卡片宫格，搜索和状态筛选本地完成
  - 新建/编辑项目 st.dialog
  - 首页双状态正常工作
  - 浅紫信息提示替换蓝色 st.info
  - 无 N+1 统计查询
- 自动验证：
  - Commit 1：119 passed（domain + service + schema + api + repository + migration_0007 + api_client）
  - Commit 2：64 passed, 4 skipped（navigation + workspace + api_client + components）
  - Ruff Check：通过
  - Ruff Format Check：通过
  - Mypy：通过
  - git diff --check：通过
- 浏览器复验：Streamlit 未启动（无真实浏览器工具），待用户截图确认：
  1. 首页未选择项目状态
  2. 新建项目 dialog
  3. 项目卡片宫格
  4. 搜索和状态筛选
  5. 进入项目
  6. 首页已选择项目概览
  7. 编辑项目 dialog
  8. 侧边栏和首页同步
  9. 四项统计真实显示
  10. 浅紫提示
  11. 无 traceback
  12. 原有七页导航仍可用
- Batch 2 已知待定：
  - 最近活动明确延期，不是缺陷
  - 品牌区置顶因 Streamlit 稳定性限制暂缓，不是阻塞
- 人工验收标准：用户浏览器截图确认视觉风格符合规范，Kimi 视觉审查通过。未经浏览器确认，不得标记 Closed。
- 实现范围（Batch 1）：
  - `apps/web/theme.py`：设计 Token + 全局 CSS
  - `apps/web/components.py`：page_header、card、badge、empty_state、inline_notice
  - `apps/web/layout.py`：页面初始化、sidebar 品牌头部、项目上下文
  - `apps/web/Home.py`：分组导航（工作台/需求流程/分析）、产品展示模式
  - 6 个页面最小适配：`st.header` → `render_page_header`
  - `tests/unit/web/test_home_navigation.py`：适配分组导航和项目中心重命名
  - `docs/ui_rebuild_spec.md`：冻结设计规范副本
- 不包含范围（Batch 1）：
  - 不修改数据库、项目字段、Alembic
  - 不重做业务页面主体内容
  - 不新增第三方 UI 依赖
  - 不迁移 React
  - 不调用真实模型
  - 不运行全量 pytest
- 实现方案：按 `docs/ReqPilot_UI_Batch1_ClaudeCode_Prompt.md` 执行。
- 验收标准（Batch 1）：
  - 白色 + 浅紫色全局主题生效
  - 分组导航（3 组 7 页）正确
  - 产品展示模式隐藏 Streamlit 品牌痕迹
  - 统一页头接入 7 个页面
  - 七个页面可打开、无 ModuleNotFoundError / Page not found / traceback
- 自动验证：
  - 导航测试 4 passed（`test_home_navigation.py`）。
  - 组件测试 19 passed（`test_components.py`）。
  - Ruff Check 通过。
  - Ruff Format Check 通过。
  - Streamlit 8502 端口启动 HTTP 200，7 页导入无报错。
  - 全局项目上下文覆盖全部 7 页（从 main() 底部 sidebar 渲染）。
  - 首页无重复项目上下文。
  - `docs/ui_rebuild_spec.md` 已改为完整自包含规范。
  - 动态 HTML（项目名称、状态）已增加 `html.escape`。
  - **浏览器发现阻塞**：侧边栏导航完全不可见。第一次尝试隐藏 `[data-testid="stToolbarActions"]` 替代 `stToolbar`（`935b2b5`），浏览器复验仍失败。
  - **最终方案**：放弃 CSS 控制 toolbar，改用 Streamlit 1.60.0 官方 locked sidebar + `st.navigation(position="sidebar", expanded=True)` + `.streamlit/config.toml` `toolbarMode="minimal"`（`2542994`）。
  - **浏览器复验**：固定侧边栏已成功（`2542994`），侧边栏、导航分组和页面入口可见。
  - **新问题**：浅色背景与 Streamlit 原生文字颜色不一致，导航文字和页面正文过浅难以阅读。根因：`config.toml` 缺少 `[theme]` 和 `[theme.sidebar]` 配置，Streamlit 使用默认浅色主题导致文字对比度不足。
  - **修复**：增加 `[theme]` 和 `[theme.sidebar]` 完整配置，`base="light"`、`textColor="#344054"`、`backgroundColor="#FAFAFC"` 等。
- 浏览器复验：待用户访问 http://localhost:8511 确认文字可读性。
- 人工验收标准：用户浏览器截图确认视觉风格符合规范，Kimi 视觉审查通过。未经浏览器确认，不得标记 Closed。

## 当前环境限制

以下项目为当前环境限制，非产品问题或需求，不计入问题与需求统计。

| ID | 限制描述 | 影响范围 | 解除条件 |
| --- | --- | --- | --- |
| ENV-001 | ZAI_API_KEY 未配置 | Worker 无法启动；embedding、rerank、AI Review、Human Review 完整模型链路不可用 | 在 `.env` 中配置有效 ZAI_API_KEY |
| ENV-002 | Worker 在 ZAI_API_KEY 为空时启动失败（UAT-F-002 原编号） | 所有 ReviewRun 执行路径 Blocked | 同 ENV-001 |
| ENV-003 | `.env` 文件不存在（UAT-F-005 原编号） | 全部使用默认值，模型相关功能不可用 | 执行 `cp .env.example .env` 并按需编辑 |

## 变更日志

| 日期 | 变更内容 | 关联提交 |
| --- | --- | --- |
| 2026-07-29 | 初始创建台账，从 `docs/local_uat_findings.md` 迁移 8 条记录 | —（本次提交） |
| 2026-07-29 | 固定侧边栏已成功；修复浅色主题文字颜色——增加 [theme] 和 [theme.sidebar] 完整配置 | —（本次提交） |
