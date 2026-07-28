# Contributing to ReqPilot

感谢你对 ReqPilot 的关注。以下是在本地开发和提交贡献的指南。

## 开发环境

### 前提条件

- Python 3.12
- Docker 与 Docker Compose
- uv（Python 包管理器）

### 环境配置

```bash
# 克隆仓库
git clone <仓库地址>
cd reqpilot

# 复制环境变量
cp .env.example .env

# 安装依赖
uv sync --locked --default-index https://pypi.org/simple

# 启动基础服务
docker compose up -d

# 数据库迁移
uv run --locked --default-index https://pypi.org/simple alembic upgrade head
```

## 分支命名

- 功能开发：`phase-N-<描述>`
- 修复：`fix/<描述>`
- 文档：`docs/<描述>`

当前默认分支为 `main`。

## 提交要求

- Commit 信息使用中文，前缀用 `init:`、`feat:`、`fix:`、`refactor:`、`docs:`、`chore:`。
- Commit 描述要具体，禁止「修复 bug」「优化代码」「调整」等泛化表述。
- 示例：「`fix: notifier 推送失败时返回非零退出码，避免 main 误判已推送`」。
- 不添加 `Co-Authored-By`。

### 禁止提交的内容

- API Key、密码、token 和真实凭据。
- `.env` 文件。
- 真实客户数据和内部信息。
- 构建产物、缓存文件和 IDE 本地配置。

## 代码质量

所有代码变更必须通过以下检查：

### Ruff Check

```bash
uv run --locked --default-index https://pypi.org/simple ruff check .
```

### Ruff Format Check

```bash
uv run --locked --default-index https://pypi.org/simple ruff format --check .
```

### Mypy

```bash
uv run --locked --default-index https://pypi.org/simple mypy src apps
```

## 测试

### 运行测试

```bash
# 非真实模型全量测试（默认运行）
uv run --locked --default-index https://pypi.org/simple python -m pytest -m "not real_model" -q

# 真实模型测试（需要 ZAI_API_KEY 和显式 opt-in）
REQPILOT_RUN_REAL_MODEL_TESTS=1 uv run --locked --default-index https://pypi.org/simple python -m pytest -m real_model -q
```

### 测试原则

- 默认测试不调用真实模型（`real_model` marker 默认跳过）。
- 新增功能必须有对应测试或明确验证步骤。
- 不要修改已有测试以掩盖失败。
- 不要无故新增 skip 或 xfail。

## Migration 规则

- 数据库迁移使用 Alembic。
- 迁移文件必须可 up/down。
- 迁移前检查：`uv run --locked --default-index https://pypi.org/simple alembic current`。
- 不要创建不必要的 migration。
- 不要绕过 Alembic 直接修改数据库 schema。

## PR 前检查

提交 PR 前请确认：

- [ ] Ruff Check 通过。
- [ ] Ruff Format Check 通过。
- [ ] Mypy 通过。
- [ ] non-real_model 全量测试通过（0 failed, 0 errors）。
- [ ] 没有引入新依赖（或已说明原因）。
- [ ] 没有创建不必要的新 migration。
- [ ] 没有提交 `.env`、secret 或临时文件。
- [ ] 没有修改与变更无关的文件。
- [ ] Commit 信息符合格式要求。
- [ ] 符合项目架构边界（见 `ARCHITECTURE.md`）。

## 默认测试原则

- 所有测试默认不调用真实模型。
- 模型相关测试使用 fake/mock/确定性 stub。
- 真实模型集成测试使用 `@pytest.mark.real_model` 标记，需要 `REQPILOT_RUN_REAL_MODEL_TESTS=1` 环境变量显式运行。
- 不因 CI 环境差异降低本地质量门标准。

## 架构约束

项目采用 Monorepo + 模块化单体架构：

- `apps/web` 只负责界面和 API 调用，不得直接调用模型、Qdrant 或数据库。
- `apps/api` 只负责 HTTP 接口、参数校验、错误转换和依赖注入，不承载核心业务逻辑。
- `domain` 不得导入 FastAPI、Streamlit、LangGraph、Qdrant 或模型供应商 SDK。
- `application` 负责编排业务用例，通过接口访问领域层和基础设施。
- PostgreSQL 是业务事实源，Qdrant 是可重建的检索索引。
- 所有 LLM 结构化输出必须通过 Pydantic 校验。

详见 `ARCHITECTURE.md` 和 `CLAUDE.md`。
