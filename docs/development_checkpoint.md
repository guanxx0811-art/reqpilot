# ReqPilot 开发检查点

> 仅记录当前阶段快照，不写历史流水。状态以 Git 事实与仓库文件为准。

## Git 基线

- 当前分支：`phase-2-ingestion-foundation`
- 当前 HEAD：`7eecb07`
- 工作区：clean
- 未配置 remote，未执行 push

## B1–B5 commit 与状态

4 个 commit 覆盖 5 个子任务（76d7a33 同时覆盖 B1 与 B2）：

| 子任务 | Commit | 主题 | 状态 |
| --- | --- | --- | --- |
| B1 | `76d7a33` | 文档摄入与解析基础（DocumentVersion 状态机、processing_token、Migration 0002、本地源文件与粘贴文本快照存储） | 已提交，定向测试通过 |
| B2 | `76d7a33` | 文档摄入与解析基础（PDF/DOCX/PPTX/XLSX/TXT 解析、ParsedDocument 与 Chunk 模型、Chunker） | 已提交，定向测试通过 |
| B3 | `387b437` | Embedding 与向量索引基础（Embedding Gateway、Qdrant Adapter、project_id 过滤、写入/删除/重建接口、PG Chunk 事实源） | 已提交，仅 fake/mock 测试 |
| B4 | `031492d` | 摄入编排与 Chunk 仓储（失败补偿、stale takeover、Chunk 仓储） | 已提交，定向测试通过 |
| B5 | `7eecb07` | 摄入 API 与后台任务（上传/粘贴文本/retry-index API、BackgroundTasks 独立依赖生命周期、文档软删除触发 Qdrant 清理、B1–B5 测试） | 已提交，定向测试通过 |

Commit 顺序（旧 → 新）：`76d7a33` → `387b437` → `031492d` → `7eecb07`。

## 当前阶段

- B5 完成，等待 B6。
- Phase 2 主线代码已落地，真实 Qdrant 联调与全量质量门尚未进行。

## 已验证能力

- DocumentVersion 状态机、`processing_token` 与 Migration 0002 schema（up/down/up）。
- 本地源文件存储与粘贴文本快照存储。
- PDF、DOCX、PPTX、XLSX、TXT 解析与 OOXML 安全限制。
- ParsedDocument 与 Chunk 模型、Chunker。
- Embedding Gateway 与 Qdrant Adapter 接口（fake/mock 覆盖）。
- `project_id` 强制过滤、索引写入/删除/重建接口。
- PostgreSQL 作为 Chunk 事实源。
- 摄入编排、失败补偿与 stale takeover。
- 上传、粘贴文本与 `retry-index` API。
- BackgroundTasks 独立依赖生命周期。
- 文档软删除触发 Qdrant 清理。
- B1–B5 定向单元测试与 PostgreSQL 集成测试。

## 尚未验证风险

- 真实 Qdrant Collection 集成未验证（当前仅 fake/mock）。
- 真实 Qdrant upsert/filter/delete/rebuild 行为未测试。
- 完整 Phase 2 E2E 未运行。
- 故障恢复与项目隔离未做最终验证。
- 全量质量门（ruff/mypy/pytest）未在本轮真实运行。
- 孤儿源文件清理策略未实现。
- Qdrant 清理失败重试机制未实现。

## B6 唯一目标

完成 Phase 2 收尾，使真实 Qdrant 联调与全量质量门通过：

1. 真实 Qdrant Collection 集成验证。
2. 真实 Qdrant upsert/filter/delete/rebuild 测试。
3. 完整 Phase 2 E2E。
4. 故障恢复与项目隔离最终验证。
5. 全量质量门真实运行并通过。
6. 孤儿源文件清理策略。
7. Qdrant 清理失败重试机制。

## 不可变架构约束

- `apps/web` 只负责界面与 API 调用，不直接调用模型、Qdrant 或数据库。
- `apps/api` 只负责 HTTP 接口、参数校验、错误转换与依赖注入，不承载核心业务逻辑。
- `domain` 不导入 FastAPI、Streamlit、LangGraph、Qdrant 或模型供应商 SDK。
- `application` 通过接口访问领域层与基础设施，承载编排。
- PostgreSQL 是业务事实源；Qdrant 是可重建的检索索引，不保存正式业务事实。
- 所有检索强制过滤 `project_id`。
- 删除或更新 Document 时必须同步维护 Qdrant 索引；更换 Embedding 模型时必须重建索引。
- 所有 LLM 结构化输出必须通过 Pydantic 校验。
- 模型调用必须通过 ModelGateway，模型 ID 从配置读取，不得硬编码。
- 高风险业务决策与外部写操作必须进入 Human-in-the-loop。
- 单一文本生成模型 `glm-5.2`，不引入第二生成模型作 Fallback。
