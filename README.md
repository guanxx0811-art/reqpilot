# ReqPilot

基于证据、由人主导决策的 AI 需求分析与评审 Copilot。

## 当前状态

**Phase 10B 已完成，进入 RC 准备。Phase 10C 延期。产品截图等待人工补充。**

ReqPilot 是一个 AI Copilot，帮助产品经理和 BA 从分散的项目材料中提取候选需求、查找原文证据、识别重复/冲突/歧义，并协助形成澄清问题、决策记录和行动项。

关键原则：AI 负责整理、提取和分析；用户负责所有正式决策。

## 核心能力

- **文档管理**：上传并解析 PDF、DOCX、PPTX、XLSX 和文本文件。
- **Hybrid Retrieval**：Dense + Sparse/BM25 混合检索 + RRF 融合 + Rerank + Evidence Selector。
- **需求提取**：从多份材料中提取候选需求，每条关联原文 Evidence。
- **冲突与问题检测**：识别重复、版本变化、冲突、歧义和证据不足。
- **Human-in-the-loop**：高风险内容强制人工确认，不可绕过。
- **Requirement Registry**：正式需求登记表，含版本、状态、Evidence、Issue、Decision 和 ActionItem。
- **Evaluation Dashboard**：确定性 baseline 指标与面试 Demo 场景。
- **后台 Worker**：独立进程，支持 lease、heartbeat、stale takeover、checkpoint recovery 和重试。

## 系统架构

```text
┌──────────────────────────────────────────────┐
│                  Streamlit                   │
│ Project / Documents / Review / HITL / Eval  │
└──────────────────────┬───────────────────────┘
                       │ HTTP
┌──────────────────────▼───────────────────────┐
│                    FastAPI                   │
│ Routers / DTO / Dependency Injection        │
└──────────────────────┬───────────────────────┘
                       │
┌──────────────────────▼───────────────────────┐
│               Application Services           │
│ Project / Document / Review / Evaluation     │
└───────────────┬──────────────────┬───────────┘
                │                  │
┌───────────────▼────────────┐  ┌──▼────────────────────────┐
│          Domain            │  │        LangGraph          │
│ Entities / Policies        │  │ State / Nodes / Routing   │
│ Lifecycle / Risk Rules     │  │ Interrupt / Checkpoint    │
└───────────────┬────────────┘  └──┬──────────┬─────────────┘
                │                  │          │
┌───────────────▼──────────────────▼───┐  ┌───▼──────────────┐
│            Infrastructure            │  │  Model Gateway   │
│ PostgreSQL / Qdrant / Parsers        │  │    GLM-5.2       │
│ Storage / Observability              │  │ Embed / Rerank    │
└──────────────────────────────────────┘  └──────────────────┘
```

## 技术栈

- **Web**：Streamlit（apps/web）+ React（apps/web-react）
- **API**：FastAPI
- **AI 编排**：LangGraph + PostgresSaver（Checkpoint）
- **数据校验**：Pydantic
- **业务数据库**：PostgreSQL
- **向量数据库**：Qdrant
- **文件存储**：本地目录
- **依赖管理**：uv
- **数据库迁移**：Alembic
- **测试**：pytest
- **代码质量**：Ruff + mypy
- **本地部署**：Docker Compose

## 目录结构

```text
reqpilot/
├── apps/
│   ├── api/          # FastAPI 入口、路由、依赖注入
│   ├── web/          # Streamlit UI（页面与组件）
│   ├── web-react/    # React 前端（Vite + pnpm）
│   └── worker/       # 独立后台 Worker CLI
├── src/reqpilot/
│   ├── domain/       # 领域实体、枚举、业务规则
│   ├── application/  # 业务用例编排服务
│   ├── ai/
│   │   ├── graph/    # LangGraph State / Node / Routing / Checkpoint
│   │   ├── models/   # ModelGateway Protocol 与 Provider Adapter
│   │   └── retrieval/# 检索、融合、Rerank、Evidence Selector
│   └── infrastructure/
│       ├── database/ # PostgreSQL / ORM / Repository
│       ├── vector/   # Qdrant Adapter
│       └── parsers/  # PDF / DOCX / PPTX / XLSX / TXT 解析
├── tests/
│   ├── unit/
│   ├── integration/
│   └── static_typing/
├── evals/
│   └── phase7/       # Phase 7 Evaluation Dataset 与 CLI
├── alembic/          # 数据库 Migration
├── docs/             # 项目文档与决策记录
└── data/             # 本地上传文件与 Demo 数据
```

## 环境要求

- Python 3.12
- Docker 与 Docker Compose
- PostgreSQL 17（通过 Docker Compose 提供）
- Qdrant v1.18.3（通过 Docker Compose 提供）
- uv（Python 包管理器）
- Node.js 18+（React 前端，Vite 6 要求）
- pnpm（React 前端包管理器）

## 本地启动

### 1. 克隆与依赖

```bash
git clone <仓库地址>
cd reqpilot

# 复制并编辑环境变量
cp .env.example .env

# 安装依赖
uv sync --locked --default-index https://pypi.org/simple
```

### 2. 启动基础服务

```bash
docker compose up -d
docker compose ps   # 确认 postgres 和 qdrant 均为 healthy
```

### 3. 数据库迁移

```bash
uv run --locked --default-index https://pypi.org/simple alembic upgrade head
uv run --locked --default-index https://pypi.org/simple alembic current
# 预期输出：0020 (head)
```

### 4. 启动 API

```bash
uv run --locked --default-index https://pypi.org/simple python -m uvicorn apps.api.main:app --reload
```

API 文档：http://localhost:8000/docs

### 5. 启动 Web

```bash
uv run --locked --default-index https://pypi.org/simple streamlit run apps/web/Home.py
```

Web 界面：http://localhost:8501

### 6. 启动 React 前端

React 前端位于 `apps/web-react/`，使用 Vite + pnpm：

```bash
cd apps/web-react

# 安装依赖
pnpm install

# 启动开发服务器
pnpm dev

# 生产构建（含 TypeScript 类型检查）
pnpm build
```

### 7. 启动 Worker

```bash
uv run --locked --default-index https://pypi.org/simple python -m apps.worker.main
```

Worker 负责执行评审工作流、checkpoint 同步和恢复。

## Evaluation 使用方式

Phase 7 评估使用 `evals/phase7/` 目录下的 CLI：

```bash
# 校验 dataset
uv run --locked --default-index https://pypi.org/simple python -m evals.phase7.run_phase7_eval validate

# 确定性 baseline（不调用真实模型）
uv run --locked --default-index https://pypi.org/simple python -m evals.phase7.run_phase7_eval run-deterministic \
  --predictions evals/phase7/phase7_deterministic_predictions.jsonl \
  --output report.json

# 真实模型评估（需要 ZAI_API_KEY 和显式 opt-in）
uv run --locked --default-index https://pypi.org/simple python -m evals.phase7.run_phase7_eval run-real-model \
  --real-model --reasoning --output report.json

# Aggregate 报告
uv run --locked --default-index https://pypi.org/simple python -m evals.phase7.run_phase7_eval aggregate \
  --reports r1.json r2.json --output aggregate.json
```

## 测试和质量检查

```bash
# Ruff 检查
uv run --locked --default-index https://pypi.org/simple ruff check .

# Ruff 格式检查
uv run --locked --default-index https://pypi.org/simple ruff format --check .

# Mypy 类型检查
uv run --locked --default-index https://pypi.org/simple mypy src apps

# 非真实模型全量测试
uv run --locked --default-index https://pypi.org/simple python -m pytest \
  -m "not real_model" --basetemp .pytest_tmp/ci_regression -q --tb=short
```

React 前端质量检查（在 `apps/web-react/` 内）：

```bash
pnpm lint
pnpm typecheck
pnpm test
pnpm build
```

## 演示流程

当前面试 Demo 支持 5 个固定场景（详见 `evals/phase7/demo_scenarios.md`）：

1. **创建项目工作区**——新建项目、上传文档、查看解析和索引状态。
2. **发起 AI 需求评审**——选择文档、创建 ReviewRun、查看工作流状态。
3. **Human-in-the-loop**——查看候选需求和证据、提交人工决策（批准/拒绝）。
4. **需求登记表**——查看正式需求、版本历史、关联的 Evidence 和 Decision。
5. **评估看板**——查看 Phase 7 deterministic baseline 指标、配置和 per-case 结果。

## 已知限制

- **未调用真实模型**：所有测试和 baseline 均使用确定性 fake/mock，`real_model_used=false`。
- **Token usage 不可用**：当前 ModelGateway Protocol 不暴露 token usage metadata，token 字段为 `null`。
- **真实模型联调未执行**：`embedding-3`、`rerank-pro` 和 GLM-5.2 真实调用均未执行，相关测试标记为 `real_model` marker 默认跳过。
- **不能自动调用**：所有 `real_model` 测试需要 `REQPILOT_RUN_REAL_MODEL_TESTS=1` 环境变量显式开启。
- **孤儿源文件清理策略**：未实现。
- **Qdrant 清理失败重试机制**：未实现。
- **远程仓库未配置**：当前无 remote，无 push/deploy/CI 触发。
- **只支持本地部署**：无生产级多租户、Kubernetes、发布流水线。

## Security

安全报告请参见 [SECURITY.md](SECURITY.md)。禁止在公开 Issue 中提交 API Key 和密码。

## Contributing

贡献指南请参见 [CONTRIBUTING.md](CONTRIBUTING.md)。

## License

MIT License。详见 [LICENSE](LICENSE)。
