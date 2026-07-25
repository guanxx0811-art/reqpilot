# 与 Claude Code 沟通的提示词

## 0. 开始前检查 GLM-5.2

在进入项目之前，由用户在 Claude Code 中执行：

```text
/model
/effort
```

确认：

- 实际模型为 `glm-5.2[1m]`。
- effort 为 `max`。
- 如果模型不是 GLM-5.2，先停止编码并修正 Claude Code 配置。
- 不允许在当前项目中自动降级到其他生成模型。

## 1. 第一次进入项目

```text
请先不要写代码。

项目路径是 D:/开发/reqpilot。

请按顺序阅读：
1. CLAUDE.md
2. PROJECT_BRIEF.md
3. REQUIREMENTS.md
4. ARCHITECTURE.md
5. PROJECT_STRUCTURE.md
6. AI_WORKFLOW.md
7. MODEL_STRATEGY.md
8. ROADMAP.md

先确认当前会话实际使用 `glm-5.2[1m]`；如果无法确认，停止并告诉我需要通过 `/model` 检查。

完成后请只输出：
- 你对产品定位的理解。
- MVP 的明确范围和不做事项。
- 核心架构边界。
- 当前 Roadmap 阶段。
- 你发现的文档冲突、缺失或不可执行内容。
- Phase 0 的建议实施计划和验证方式。

不要创建、修改或删除任何文件。
```

## 2. 执行 Phase 0

```text
执行 ROADMAP.md 的 Phase 0，项目路径为 D:/开发/reqpilot。

约束：
- 严格遵守 CLAUDE.md。
- 只建立 Phase 0 实际需要的最小骨架，不提前实现业务、RAG、模型或 LangGraph 节点。
- 使用 Python 3.12、uv、FastAPI、Streamlit、pytest、Ruff、mypy 和 Docker Compose。
- Docker Compose 只包含 PostgreSQL 和 Qdrant；API 和 Web 可以先本地启动。
- 不初始化 Git，不执行 git add、commit 或 push。
- 不修改全局环境和全局依赖。
- 不创建真实 .env，只创建 .env.example。
- 不写 GitHub 发布文档。
- 依赖版本选择当前兼容稳定版本，并说明依据。
- 编码全过程使用 GLM-5.2，不建议或切换其他生成模型。
- 需要新增依赖时先说明用途和替代方案。
- 只建立连接和健康检查，不创建业务数据库表。

先给出：
1. 将创建或修改的文件。
2. 关键技术选择。
3. 验证命令。
4. 风险。

然后按计划执行。

完成后必须：
- 运行 uv sync。
- 运行 Ruff。
- 运行 mypy。
- 运行 pytest。
- 检查 PostgreSQL 和 Qdrant 健康状态。
- 检查 FastAPI health endpoint。
- 检查 Streamlit 启动入口。
- 查看 git diff 和 git status；如果仓库尚未初始化，明确说明。
- 更新 ROADMAP.md，只标记真实实现并验证的事项。
- 汇报修改文件、真实命令结果、未完成项和剩余风险。
```

## 3. 实现单个功能

```text
请实现以下任务：

【任务】
<填写一个明确任务>

【允许修改】
<列出目录或文件>

【禁止修改】
- 与任务无关的模块。
- 产品范围和架构文档，除非任务本身要求。
- 数据库 schema，除非我已明确批准。
- CI/CD、部署、密钥和全局环境。
- Git 历史和远端。

【验收标准】
<填写可验证结果>

要求：
- 先检查现有实现和测试。
- 先给简短计划。
- 只做满足验收标准的最小实现。
- 新行为必须有测试。
- 不顺手重构或格式化无关代码。
- 完成后运行相关测试、Ruff 和 mypy。
- 查看 Diff，确认没有无关改动。
- 更新 ROADMAP.md，但仅在正式任务状态变化时。
- 汇报实际命令结果，不得用“应该通过”代替真实结果。
```

## 4. 修复 Bug

```text
请修复以下问题：

【现象】
<错误信息和复现步骤>

【期望】
<正确行为>

要求：
1. 先复现或建立失败测试。
2. 列出根因假设并说明验证方式。
3. 不要先修改代码碰运气。
4. 找到根因后做最小修复。
5. 增加回归测试。
6. 不绕过错误、不关闭校验、不吞异常。
7. 运行测试、Ruff 和 mypy。
8. 汇报根因、修改文件、验证结果和未覆盖风险。
```

## 5. 架构 Review

```text
请只做架构 Review，不修改文件。

Review 范围：
<填写目录或功能>

依据：
- ARCHITECTURE.md
- PROJECT_STRUCTURE.md
- AI_WORKFLOW.md
- MODEL_STRATEGY.md

重点检查：
- 依赖方向。
- UI 是否直接调用模型或数据库。
- Domain 是否依赖框架。
- 模型是否绕过 ModelGateway。
- 是否把确定性规则交给 LLM。
- 是否缺少 Schema 校验。
- 是否存在跨项目检索。
- HITL 是否可绕过。
- 节点是否职责过大。
- 测试和 Evaluation 是否充分。

按严重程度输出：
1. 必须修复。
2. 建议修复。
3. 可接受的权衡。

每项给出文件路径、原因和最小修改建议。
```

## 6. 完成核查

```text
请不要新增功能。

请核查当前改动：
- git diff。
- git status。
- 与改动匹配的 pytest。
- Ruff。
- mypy。
- 是否有敏感信息、真实密钥、本机账户路径或客户数据。
- ROADMAP.md 是否与真实状态一致。

只报告：
- 已通过的验证和实际结果。
- 失败的验证和错误摘要。
- 未执行的验证和原因。
- 无关改动。
- 是否达到完成定义。
```

## 7. 推荐节奏

每个阶段按以下顺序：

1. 上下文确认。
2. 计划。
3. 用户确认。
4. 实施。
5. 验证。
6. 完成审查。
7. 进入下一阶段。

不要使用“把整个 ReqPilot 全部实现出来”或“你自己看着办”。
