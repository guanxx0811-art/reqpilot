# ReqPilot 开发检查点

> 仅记录当前阶段快照，不写历史流水。状态以 Git 事实与仓库文件为准。

## Git 基线

- 当前分支：`phase-9-release-preparation`。
- Phase 8 final chain：`7d783b3` → `542897d`。
- 未配置 remote，未执行 push。

## Phase 9 完成状态

Phase 9：Release Preparation，已完成（自动化部分）。产品截图等待人工补充。

### 新增文件

- `README.md`：中文 GitHub README。
- `LICENSE`：MIT License（Copyright 2026 ReqPilot contributors）。
- `SECURITY.md`：安全策略。
- `CONTRIBUTING.md`：贡献指南。
- `.github/workflows/ci.yml`：GitHub Actions CI。
- `docs/github_repository_metadata.md`：仓库 Description 和 Topics 建议。
- `docs/release_checklist.md`：发布检查清单。
- `docs/screenshots/README.md`：人工截图步骤（当前环境无截图工具）。

### 修改文件

- `ROADMAP.md`：记录 Phase 9 完成状态。
- `docs/development_checkpoint.md`：更新至 Phase 9。

### 不变量

- 不新增 migration（Alembic current: 0006，heads: 0006）。
- 不修改 Domain Entity。
- 不修改 Graph topology。
- 不修改 ModelGateway Protocol。
- 不修改 Review Workflow 语义。
- 不调用真实模型。
- 不新增 Python 依赖。
- 不修改 `uv.lock`、`pyproject.toml`。
- 不修改测试文件。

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

### CI 状态

- `.github/workflows/ci.yml` 已创建。
- CI 使用 locked dependencies，不调用真实模型。
- CI 包含 Ruff Check、Format Check、Mypy、non-real_model 测试。
- 未在 CI 中实际运行（无 remote 触发）。

### Secret Scan 状态

- CI 中未独立添加 Gitleaks job（本机无 gitleaks，不安装）。
- `git grep` 最小敏感字段检查已执行（质量门阶段）。

### 截图状态

- 当前环境无 Playwright、Chromium 或其他浏览器自动化工具。
- 已创建 `docs/screenshots/README.md` 含人工截图步骤。
- 截图是 Phase 9 唯一的非阻塞人工待办项。

### 未调用真实模型

- `real_model_used=false`。
- 所有 `real_model` marker 测试默认跳过。

### Remote 状态

- Remote 仍为空，未配置远程仓库。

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

## 运行与恢复

### 启动依赖

```bash
cd D:\开发\reqpilot
docker compose up -d
docker compose ps          # postgres + qdrant 均为 healthy
```

### 启动 API

```bash
uv run --locked --default-index https://pypi.org/simple python -m uvicorn apps.api.main:app --reload
```

### 启动 Web

```bash
uv run --locked --default-index https://pypi.org/simple streamlit run apps/web/Home.py
```

### 启动 Worker

```bash
uv run --locked --default-index https://pypi.org/simple python -m apps.worker.main
```

### 正常停止

- Ctrl+C 或 SIGTERM → signal handler 调用 `worker.stop()`。
- `stop()` 设置 stop event，heartbeat thread join（timeout = heartbeat_interval + 5s），PostgresSaver 正常关闭。

### 资源释放

```bash
docker compose down
```

## 下一步

- Phase 9 自动化发布准备已完成，产品截图等待人工补充。
- Phase 10 未规划。
