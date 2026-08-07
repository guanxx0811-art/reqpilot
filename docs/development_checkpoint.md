# ReqPilot 开发检查点

> 仅记录当前阶段快照，不写历史流水。状态以 Git 事实与仓库文件为准。

## Git 基线

- 当前分支：`phase-10b1-integration`。
- 当前 HEAD：`115ad72`（fix: exclude registered requirements from review candidates）。
- Phase 10B1 = ReqPilot MVP v1.0 baseline，已封板。
- 未配置 remote，未执行 push。

## Phase 10B1 封板状态

Phase 10B1：AI 需求助手与 User Story Draft，**已封板**。

### 核心闭环

```text
Project Knowledge
→ RAG / AI Assistant (brainstorm via DeepSeekModelGateway)
→ Structured Conclusions (15 维度，状态管理)
→ User Story (GenerationBatch + Version + Adopt)
→ Explicit Adopt (adopted_version_id)
→ WorkOrder Snapshot (不可变 story snapshot)
→ AI Review (WorkOrder 内部，deterministic fake)
→ Human Review (save + complete，submission_id 幂等)
→ Requirement Registry (登记结果)
→ Source Traceability (UserStorySourceRef → source_refs_snapshot)
```

### 最终质量门

| 项目 | 结果 | 说明 |
| --- | --- | --- |
| pytest（非 real_model） | 2903 passed, 4 failed | 4 个失败均为 pre-existing |
| Ruff Check | 4 errors（pre-existing） | E501 ×2, UP047 ×1, F401 ×1 |
| Ruff Format Check | 6 files would be reformatted（pre-existing） | — |
| Mypy | 57 errors / 13 files | 与 ea86a05 基线一致 |
| Alembic（head 0019） | ✅ | current = 0019 |
| 前端 Vitest | 301 passed, 1 failed | brainstormHttp.test.ts，pre-existing |
| 前端 TypeScript | 0 errors | ✅ |
| 前端 ESLint | 1 error（pre-existing） | chatStateChain.test.tsx |
| git diff --check | ✅ | 通过 |

### 真实模型路径

- AI Assistant（brainstorm / story generation / refinement）：**真实模型**，通过 `DeepSeekModelGateway` + `SkillExecutor`。
- WorkOrder AI Review：**deterministic fake**（`_generate_fake_requirements()`），Phase 10A 设计决策。

### 已知非阻塞问题

- Markdown 残留：AI 输出标题/正文含 `**bold**` / `- list` 等标记，内容展示质量问题。
- Mypy 57 errors：后端基线继承技术债。
- brainstormHttp.test.ts 1 fail：mock mode assertion 问题。
- 2 个 AppTest timeout：Streamlit 测试环境不稳定。

### 本轮修复（封板阶段）

- fix: 完成审核提交时跳过已保存决定的 save 调用，避免误导性「没有需要保存的决定」warning。

## 下一步

- Phase 10B1 已封板，形成 MVP v1.0 baseline。
- Phase 11：GitHub Publication & Release（产品截图、remote 配置、tag、release notes）。
- Phase 10B2 / 10C：后续 AI 助手能力扩展。
