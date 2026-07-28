# Release Checklist

> Phase 9 发布准备检查清单。尚未执行的远程操作保持未勾选，不得伪造完成。

## 文档与治理

- [x] README.md——中文 GitHub README，内容与仓库实际一致。
- [x] LICENSE——标准 MIT License（Copyright 2026 ReqPilot contributors）。
- [x] SECURITY.md——安全策略，不含虚构联系方式。
- [x] CONTRIBUTING.md——贡献指南，命令真实可运行。

## 仓库元数据

- [ ] GitHub Description——已填写推荐 Description（需仓库创建后手工配置）。
- [ ] Topics——已填写推荐 Topics（需仓库创建后手工配置）。
- [ ] Website——当前无在线 Demo，建议留空（可选项，不视为阻塞）。
- [ ] Private Vulnerability Reporting——已在仓库 Security 标签页启用（需仓库创建后手工配置）。

## CI 与安全

- [x] GitHub Actions CI——`.github/workflows/ci.yml` 已创建，使用 locked dependencies，不调用真实模型。
- [x] Secret Scan——CI 中包含 Gitleaks secret scan job。
- [x] 本地 Secret Scan——`git grep` 敏感字段检查已执行，未发现真实凭据。

## 环境与配置

- [x] `.env.example`——存在且只含占位符，不含真实凭据。
- [x] Migration 状态——`alembic current` 与 `alembic heads` 一致（当前：0006）。

## 质量门

- [x] Ruff Check——通过（All checks passed）。
- [x] Ruff Format Check——通过（files already formatted）。
- [x] Mypy——通过（Success: no issues found）。
- [x] non-real_model 全量回归——2275 passed, 0 failed, 0 errors。
- [x] deterministic baseline——`real_model_used=false`。

## 已知限制确认

- [x] `real_model_used=false`——未调用真实模型，已在 README 中明确说明。
- [x] token usage unavailable——ModelGateway Protocol 不暴露 token usage，已在 README 中明确说明。
- [x] remote 为空——无远程仓库，无 push/deploy/CI 触发。

## 截图

- [ ] 产品截图——已按 `docs/screenshots/README.md` 中的人工步骤生成并保存到 `docs/screenshots/`（当前环境无截图工具，人工待办）。

## 发布

- [ ] Release Tag——创建 Git tag（需人工执行）。
- [ ] GitHub Release Notes——基于 Release Checklist 生成（需人工执行）。
