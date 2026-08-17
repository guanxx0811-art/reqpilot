# ReqPilot

基于证据、由人主导决策的 AI 需求分析与评审 Copilot。

ReqPilot 帮助产品经理与 BA 从分散的项目材料中提取候选需求、定位原文证据、识别重复 / 冲突 / 歧义，并形成澄清问题、决策记录与行动项。核心原则：**AI 负责整理、提取与分析，人负责所有正式决策。**

## 核心能力

- **项目与文档管理** — 创建项目，上传并解析 PDF、DOCX、PPTX、XLSX 与文本文件，自动分块并建立检索索引。
- **混合检索** — Dense + Sparse/BM25 混合检索、RRF 融合、Rerank 重排与 Evidence 选择，所有检索强制按项目隔离。
- **需求工作单（WorkOrder）** — 覆盖「发起评审 → AI 分析 → 人工审核 → 需求登记」的完整生命周期。
- **AI 需求提取与评审** — 基于 LangGraph 编排，从多份材料提取候选需求，每条结论关联原文 Evidence。
- **问题检测** — 识别重复、版本变化、冲突、歧义与证据不足。
- **Human-in-the-loop** — 高风险内容强制人工确认，决策记录可审计、不可绕过。
- **需求登记表（Requirement Registry）** — 正式需求、版本、Evidence、Decision 与 ActionItem 的统一登记与追踪。
- **AI 助手与用户故事** — 结构化头脑风暴结论、用户故事生成 / 精炼 / 导出。
- **评估看板** — 提供确定性 baseline 指标与逐例结果，用于回归验证。
- **后台 Worker** — 独立进程，支持 lease、heartbeat、stale takeover、checkpoint 恢复与有限重试。

## 工作流

```text
创建项目 → 上传文档 → 解析与索引 → 发起工作单 → AI 评审（LangGraph）
        → 候选需求 + Evidence → 人工审核（HITL）→ 需求登记 → 评估
```

AI 在每个环节只产出候选结论与原文证据，不直接落定正式决策；确认、拒绝与归档等动作始终由人完成，高风险路径强制进入人工审核。

## 架构

```text
┌──────────────────────────────────────────────┐
│          React（主要 UI）/ Streamlit（遗留）    │
│   项目 / 工作单 / 评审 / 登记 / 评估 / AI 助手    │
└──────────────────────┬───────────────────────┘
                       │ HTTP
┌──────────────────────▼───────────────────────┐
│                    FastAPI                   │
│     Routers / DTO / 依赖注入 / 错误处理         │
└──────────────────────┬───────────────────────┘
                       │
┌──────────────────────▼───────────────────────┐
│             Application Services             │
│   工作单 / 评审 / 登记 / 评估 / 检索编排          │
└───────────────┬──────────────────┬───────────┘
                │                  │
┌───────────────▼────────────┐  ┌──▼────────────────────────┐
│          Domain            │  │        LangGraph          │
│   实体 / 生命周期 / 风险规则  │  │  State / Node / Routing   │
│                            │  │  Interrupt / Checkpoint   │
└───────────────┬────────────┘  └──┬────────────────────────┘
                │                  │
┌───────────────▼──────────────────▼────────────────────────┐
│                     Infrastructure                        │
│   PostgreSQL / Qdrant / 解析 / 分块 / 存储 / 检索            │
└───────────────┬──────────────────┬────────────────────────┘
                │                  │
        ┌───────▼────────┐  ┌──────▼─────────────┐
        │  Model Gateway │  │  Embedding / Rerank │
        │  智谱 GLM-5.2   │  │  embedding-3        │
        │  DeepSeek      │  │  rerank             │
        └────────────────┘  └────────────────────┘
```

## 技术栈

**后端**

- Python 3.12、FastAPI、SQLAlchemy 2.0、Alembic、Pydantic
- LangGraph + `langgraph-checkpoint-postgres`（持久化 Checkpoint）

**模型**

- 文本生成：智谱 GLM-5.2（默认）/ DeepSeek（可选，OpenAI-compatible API），经统一 Model Gateway 调用
- Embedding：`embedding-3`；Rerank：`rerank`
- 所有模型调用经 `ModelGateway`，结构化输出经 Pydantic 校验

**数据与检索**

- PostgreSQL（业务事实源）、Qdrant（可重建的检索索引）
- 本地文件存储

**前端**

- React 18 + TypeScript + Vite + Ant Design + TanStack React Query + react-hook-form + pnpm（主要产品 UI）
- Streamlit（遗留 / 内部工具）

**工程**

- uv（依赖管理）、pytest（测试）、Ruff + mypy（代码质量）、Docker Compose（本地基础设施）

## 快速开始

### 前置条件

- Python 3.12
- uv
- Docker 与 Docker Compose
- Node.js 18+ 与 pnpm（React 前端）

### 1. 安装后端依赖

```bash
git clone <仓库地址>
cd reqpilot

uv sync --locked --default-index https://pypi.org/simple
cp .env.example .env
```

### 2. 启动基础服务与迁移

```bash
docker compose up -d          # PostgreSQL + Qdrant

uv run --locked --default-index https://pypi.org/simple alembic upgrade head
```

### 3. 启动 API

```bash
uv run --locked --default-index https://pypi.org/simple python -m uvicorn apps.api.main:app --host 0.0.0.0 --port 8002
```

API 文档：http://localhost:8002/docs

### 4. 启动 React 前端（主要 UI）

```bash
cd apps/web-react
pnpm install
pnpm dev
```

访问 http://localhost:5180 （开发服务器已配置将 `/api` 代理到 `localhost:8002`）。

### 5. 启动 Worker（可选）

```bash
uv run --locked --default-index https://pypi.org/simple python -m apps.worker.main
```

Worker 负责执行评审工作流、checkpoint 同步与恢复。

### 6. Streamlit（遗留 UI，可选）

```bash
uv run --locked --default-index https://pypi.org/simple streamlit run apps/web/Home.py
```

访问 http://localhost:8501 （默认连接 http://localhost:8000 的 API）。

## 仓库结构

```text
reqpilot/
├── apps/
│   ├── api/             # FastAPI 入口、路由、DTO、依赖注入
│   ├── web/             # Streamlit UI（遗留前端）
│   ├── web-react/       # React 前端（主要产品 UI）
│   └── worker/          # 独立后台 Worker CLI
├── src/reqpilot/
│   ├── domain/          # 领域实体、枚举、业务规则
│   ├── application/     # 业务用例编排服务
│   ├── ai/
│   │   ├── graph/       # LangGraph State / Node / Routing / Checkpoint
│   │   └── skills/      # 结构化输出 Skill（基于 Pydantic）
│   ├── infrastructure/
│   │   ├── model/       # Model Gateway 与 Provider Adapter（智谱 / DeepSeek）
│   │   ├── retrieval/   # 混合检索、融合、Rerank、Evidence 选择
│   │   ├── embedding/   # Embedding 调用
│   │   ├── chunking/    # 文档分块
│   │   ├── parsing/     # PDF / DOCX / PPTX / XLSX / TXT 解析
│   │   ├── vector/      # Qdrant Adapter
│   │   ├── storage/     # 本地文件存储
│   │   └── database/    # PostgreSQL / ORM / Repository
│   └── evaluation/      # 评估与指标
├── tests/
│   ├── unit/
│   ├── integration/
│   └── static_typing/
├── alembic/             # 数据库迁移
├── evals/               # 评估数据集与 CLI
└── docs/                # 项目文档与决策记录
```

## 配置

配置通过环境变量或 `.env` 文件读取，参考 [.env.example](.env.example)。关键项：

- **模型网关**：`MODEL_GATEWAY_MODE=fake`（不调用真实模型，用于测试 / 演示）或 `real`（调用真实模型）。
- **模型供应商**：`MODEL_PROVIDER` 留空默认走智谱；设为 `deepseek` 切换 DeepSeek。真实调用需填写对应 API Key。
- **数据库与向量库**：`POSTGRES_*` 与 `QDRANT_URL` 指向本地 Docker Compose 提供的服务。

## 测试与质量

```bash
# 后端：Lint / 类型 / 测试
uv run --locked --default-index https://pypi.org/simple ruff check .
uv run --locked --default-index https://pypi.org/simple ruff format --check .
uv run --locked --default-index https://pypi.org/simple mypy src apps
uv run --locked --default-index https://pypi.org/simple python -m pytest \
  -m "not real_model" --basetemp .pytest_tmp/ci_regression -q --tb=short
```

真实模型相关测试默认跳过，需要显式设置 `REQPILOT_RUN_REAL_MODEL_TESTS=1` 才会运行。

```bash
# React 前端：Lint / 类型 / 测试 / 构建
cd apps/web-react
pnpm lint
pnpm typecheck
pnpm test
pnpm build
```

## 文档

- [PROJECT_BRIEF.md](PROJECT_BRIEF.md) — 项目定位与目标
- [ARCHITECTURE.md](ARCHITECTURE.md) — 架构设计
- [AI_WORKFLOW.md](AI_WORKFLOW.md) — AI 工作流设计
- [MODEL_STRATEGY.md](MODEL_STRATEGY.md) — 模型使用策略
- [ROADMAP.md](ROADMAP.md) — 当前进度与下一步

## 当前范围

ReqPilot 当前以可运行、可解释、可评估的本地部署为目标，不做生产级多租户：

- 单一文本生成模型 + 可配置供应商（无自动 Fallback、无 Multi-Agent）。
- 文档理解依赖解析器提取的文本与结构；扫描 PDF / 纯图片页面会标记 `needs_ocr`，缺少可靠文本时不形成正式需求结论。
- 外部工具默认只读，写操作需单独审批。

## Security

安全报告请参见 [SECURITY.md](SECURITY.md)。请勿在公开 Issue 中提交 API Key 与密码。

## Contributing

贡献指南请参见 [CONTRIBUTING.md](CONTRIBUTING.md)。

## License

[MIT License](LICENSE)
