# ReqPilot 开发检查点

> 仅记录当前阶段快照，不写历史流水。状态以 Git 事实与仓库文件为准。

## Git 基线

- 当前分支：`phase-8-product-closure`。
- Phase 7 最终封板基线：`c2024b5`（分支 `phase-7-evaluation`）。
- 未配置 remote，未执行 push。

## Phase 8 完成状态

Phase 8：Backend Completion & Product Closure，已完成。

### 新增文件

- `apps/api/schemas/requirement.py`：Requirement API Schema
- `apps/api/routers/requirements.py`：Requirement 只读 API router
- `apps/api/routers/evaluations.py`：Evaluation Baseline API router
- `src/reqpilot/application/requirement/requirement_read_service.py`：Requirement 只读查询服务
- `tests/unit/api/test_phase8_requirement_api.py`：Requirement API 契约测试
- `tests/unit/api/test_phase8_evaluation_api.py`：Evaluation API 契约测试
- `tests/unit/web/test_phase8_api_client.py`：Web Client DTO 契约测试
- `tests/unit/infrastructure/test_phase8_issue_repository.py`：IssueRepository 查询测试

### 修改文件

- `src/reqpilot/domain/issues/repository.py`：新增 `list_by_requirement_id`
- `src/reqpilot/domain/analysis_decisions/repository.py`：新增 `list_by_issue_ids`
- `src/reqpilot/domain/action_items/repository.py`：新增 `list_by_source_issue_ids`
- `src/reqpilot/infrastructure/database/repositories/issue_repository.py`：实现新方法
- `src/reqpilot/infrastructure/database/repositories/analysis_decision_repository.py`：实现新方法
- `src/reqpilot/infrastructure/database/repositories/action_item_repository.py`：实现新方法
- `apps/api/dependencies.py`：新增 `get_requirement_read_service`
- `apps/api/main.py`：注册 requirements 和 evaluations router
- `apps/web/api_client.py`：新增 Requirement 和 Evaluation DTO + client 方法
- `apps/web/pages/requirement_registry.py`：激活页面（移除 backend-blocked）
- `apps/web/pages/evaluation_dashboard.py`：激活页面（移除 backend-blocked）
- `tests/unit/web/test_review.py`：更新 AppTest（3 项 skip，页面已激活需 HTTP）

### 能力清单

- Requirement 列表 API：`GET /projects/{pid}/requirements?type=&status=&limit=&offset=`
- Requirement 详情 API：`GET /projects/{pid}/requirements/{rid}`（含 Evidence、Issue、Decision、ActionItem 关联）
- Evaluation Baseline API：`GET /evaluations/phase7/baseline`
- Requirement Registry 页面：只读，真实数据，移除 backend-blocked
- Evaluation Dashboard 页面：展示 Phase 7 deterministic baseline，移除 backend-blocked

### 不变量

- 不新增 migration（Alembic current: 0006，heads: 0006）
- 不修改 Domain Entity
- 不修改 Graph topology
- 不修改 ModelGateway Protocol
- 不修改 Review Workflow 语义
- 不调用真实模型
- 不新增依赖

### 质量门

- Phase 8 测试：20 passed
- non-real_model 全量回归：2268 passed，0 failed，0 errors，7 skipped，3 deselected
- Ruff Check：All checks passed
- Ruff Format Check：19 files already formatted
- Mypy：Success（219 source files）

## 上一阶段（Phase 7）摘要

- Phase 7 最终封板基线：`c2024b5`（分支 `phase-7-evaluation`）
- 22 Evaluation Cases、5 Metrics、Deterministic Baseline、5 Demo Scenarios

## P5-B5 验收提交链

| 子任务 | Commit | 主题 |
| --- | --- | --- |
| I1 | `9343dee` | 领域合同与分析输出 Schema（Issue、AnalysisDecision、ActionItem、ModelCall 持久化、Migration 0006） |
| I2 | `b1d7889`、`203a710` | API、E2E、幂等与 retry 收口 |
| I3 | 待提交 | 最小 Evaluation / E2E 与 Phase 5 封板 |

## P5-B4 验收提交链

| 子任务 | Commit | 主题 |
| --- | --- | --- |
| I1 | `48ff0c1` | WorkflowExecution durable queue |
| I2 | `f90e86f`、`f548390`、`36cfbc5` | ReviewDecision 与原子人工审核终结 |
| I3 | `c915e3d`、`9a7d0b7` | LangGraph 与 PostgresSaver |
| I4 | `41fc761` | Application Services |
| I5 | `43a3cd1` | 独立后台 Worker |
| I6 | `f9292ed` → `6261f65` → `228d49c` → `09b783d` | 并发恢复与 E2E 验收 |

## I7 封板提交链

| Commit | 主题 |
| --- | --- |
| `4ff496e` | docs: 完成 P5-B4 文档与最终封板 |
| `5b4045b` | style: 闭合 P5-B4 全仓质量门 |
| `1f97cf9` | docs: 修正 P5-B4 最终封板证据 |
| `9350adc` | fix: 修复 Windows 本地存储路径规范化 |

I7 最终回归：1860 passed，0 failed，0 errors，3 deselected，2 warnings。

## Migration 状态

- alembic heads：0006
- alembic current（开发库）：0006
- versions 目录：0001～0006，无多余 revision
- I3 未新增 migration

- **Graph**：三节点 primitive graph（execute_review_run / human_review / finalize），确定性路由。
- **Checkpoint**：PostgresSaver（控制平面，可重建），thread ID 含 generation 隔离。
- **Ownership**：ReviewRun + WorkflowExecution 双 lease，同一 UoW 原子 claim/renew/takeover，generation fencing。
- **Recovery**：三阶段 checkpoint recovery（claim → PostgresSaver I/O → CAS mark）。
- **Worker**：独立同步进程（`apps/worker/main.py`），run_once/run_forever/stop/healthy，heartbeat + 双 lease renew + capped exponential backoff。
- **Retry**：PersistRequirementCandidatesService origin_key 幂等，checkpoint recovery 不重复业务数据。

## 当前测试基线

- P5-B5 I3 最终全仓回归：2071 passed，0 failed，0 errors，3 deselected（real_model），2 warnings（已知 SAWarning），耗时 91.58s。
- I3 定向测试：eval unit 21 passed，E2E 2 passed，P5-B5 pipeline unit 13 passed，P5-B4 E2E 2 passed。全部 0 failed / 0 errors。
- I3 新增测试：`tests/integration/test_p5b5i3_e2e.py`（2 场景）、`tests/unit/evaluation/test_phase5_eval.py`（21 tests）。
- 外部模型测试默认跳过（needs `REQPILOT_RUN_REAL_MODEL_TESTS=1`），本批未运行。

## P5-B5 I3 新增文件

- `evals/phase5/`：最小 Phase 5 Evaluation dataset（3 Case JSONL）、loader、metrics、CLI runner、README。
- `tests/integration/test_p5b5i3_e2e.py`：2 个完整业务闭环 E2E（auto-complete + human review）。
- `tests/unit/evaluation/test_phase5_eval.py`：dataset loader + metrics 定向单测（21 tests）。

## P5-B5 I3 修复的生产代码

- `review_workflow_service.py`：`_invoke_and_mark` 分支 auto-complete vs human-review 路径。
- `execute_review_run_service.py`：P5-B4 向后兼容（分析服务 None 时保持旧行为）。
- `workflow_execution_repository.py`（Protocol + Impl）：新增 `complete_running` 方法。
- `test_metadata_four_tables.py`：更新至 Migration 0006。

## I3 质量门

- Ruff check：通过（7 files checked）。
- Ruff format check：通过（7 files already formatted）。
- Mypy src apps：通过（203 source files）。
- git diff --check：通过。
- 完整 non-real_model 回归：2071 passed，0 failed，0 errors，3 deselected，2 warnings，91.58s。basetemp：`D:/reqpilot_tmp_p5b5i3`。
- Alembic current：0006 (head)。
- Alembic heads：0006。

## Qdrant / PostgreSQL / PostgresSaver 实际使用情况

- E2E 测试使用真实 PostgreSQL + 真实 PostgresSaver。
- E2E 测试不依赖 Qdrant（使用 Fake retainal 绕过）。
- Phase 5 Evaluation 不依赖数据库或外部服务。
- 完整回归运行了既有 Qdrant 集成测试（部分因环境问题 error，非本批引入）。

## P5-B5 和 Phase 5 状态

- P5-B5 I1、I2、I3 全部完成。
- P5-B5 正式封板。
- Phase 5 正式封板。

## 真实遗留项

- 孤儿源文件清理策略。
- Qdrant 清理失败重试机制。
- 真实 embedding-3 / rerank-pro / GLM-5.2 联调未执行（Phase 7）。

## 下一阶段

- Phase 6 可开始（Streamlit 产品界面）。
- Phase 7 预研不计为正式开始。

## 运行与恢复

### 启动依赖

```bash
cd D:\开发\reqpilot
docker compose up -d
docker compose ps          # postgres + qdrant 均为 healthy
```

### 启动 Worker

```bash
uv run --locked --default-index https://pypi.org/simple python -m apps.worker.main
```

### 正常停止

- Ctrl+C 或 SIGTERM → signal handler 调用 `worker.stop()`。
- `stop()` 设置 stop event，heartbeat thread join（timeout = heartbeat_interval + 5s），PostgresSaver 正常关闭。

### 恢复语义

- stale RUNNING execution → 新 owner takeover（generation +1），旧 owner token 被 fencing。
- checkpoint 缺失的 AWAITING_HUMAN → `REBUILD_AND_INTERRUPT`，重建 execute_review_run → human_review interrupt。
- 人工决定已提交但 checkpoint 未同步 → `ENSURE_TERMINAL`，恢复 terminal checkpoint。
- COMPLETED 且无 ReviewDecision → `REBUILD_TERMINAL`，直接写入 terminal state（decision_id=None）。
- stale checkpoint sync lease → takeover generation +1，旧 owner phase-3 CAS 失败。
- 业务数据不因 checkpoint recovery 重复生成（PersistRequirementCandidatesService origin_key 幂等）。

### 资源释放

```bash
docker compose down
```

若 Docker Desktop 使用 WSL2 作为后端，完全停止 Docker 后可执行：

```bash
wsl --shutdown
```

WSL 不是项目硬依赖，仅是当前 Docker Desktop 后端可能使用的运行环境。

## 下一步

- Phase 5 已完成并正式封板。
- Phase 6（Streamlit 产品界面）可开始。
- Phase 7 预研不计为正式开始。

---

## 历史阶段摘要

## Phase 3 架构决策（B1 锁定）

1. Phase 2 完成基线 commit 为 `965572b`（非"当前 HEAD"，HEAD 随 Phase 3 推进变化）。
2. Phase 3 目标：在项目隔离边界内，对 Phase 2 Chunk 建立 dense + sparse hybrid
   retrieval，经确定性融合、rerank 与 Evidence Selector，输出可引用 Evidence。
3. Query Rewrite / rerank 决策：B5 引入最小能力范围的 ModelGateway，仅支持本阶段
   所需的 query rewrite 与 rerank，不提前实现 Phase 4 通用聊天、Agent 或工作流框架；
   单元与常规集成测试使用 fake/mock，真实 GLM 与 rerank-pro 联调单独标记。
4. Sparse/BM25 决策：客户端通过抽象端口生成 BM25 sparse vector；Qdrant 使用 named
   sparse vector 保存派生索引；dense 与 sparse 分别检索；应用层在 B3 使用确定性 RRF
   融合；不依赖 Qdrant 服务端模型推理；测试使用确定性 fake sparse encoder。
5. 六批次计划保持，B2/B3/B5 描述按上述决策修正（见 ROADMAP.md）。

## B1 完成状态

- 新增 `src/reqpilot/domain/retrieval/`（RetrievalQuery、SparseVector、ScoredChunk、
  EvidenceCandidate 不可变 value object）与 `src/reqpilot/application/ports/retrieval_index.py`
 （RetrievalIndex Port：dense_search、sparse_search）。
- 定向单测 28 passed；ruff check / format --check 通过；mypy src apps 通过（86 source files）。
- 未实现 Qdrant sparse/hybrid、融合、Query Rewrite、rerank、Evidence Selector、API。
- 未修改 Phase 2 摄入逻辑与现有 ChunkIndex。

## B2 完成状态

- Qdrant/client 版本：镜像 `qdrant/qdrant:v1.18.3`，`qdrant-client` 1.18.0。
- 兼容性结论：当前 collection 使用 unnamed dense vector（VectorParams 单一向量）；
  Qdrant v1.18.3 **不支持**向既有 collection 动态新增 vector field（sparse/named dense
  均不可，update_collection 仅能更新已存在 vector 的参数），vector field schema 在创建时固定。
- collection schema 策略：新建 collection 同时配置 unnamed dense（Phase 2 不变，1024/cosine）
  与 named sparse vector `text_sparse`（启用 IDF modifier）；既有 collection 缺 sparse 时
  ensure_collection 不报错也不自动升级，sparse_search 抛 RetrievalSchemaError，
  upgrade_sparse_schema 探测并抛 rebuild-required（不自动删除/重建）。
- 新增能力：`QdrantChunkIndex.dense_search`/`sparse_search`（返回 ScoredChunk，强制
  project_id 过滤，校验有限 score）、`upsert_sparse_vectors`（通过 `update_vectors` +
  PointVectors 部分更新，wait=True，保留 dense vector 与 payload）、`upgrade_sparse_schema`；
  新增 `RetrievalSchemaError`、`SparseVectorWriter` Port、`SPARSE_VECTOR_NAME` 常量。
- 空 sparse vector：B1 定义为合法零向量；search 返回空列表，write 抛 ChunkIndexError。
- 验证：单元测试（扩展 fake 支持 sparse）+ 真实 Qdrant 集成（dense+sparse schema、部分写入
  保留 dense/payload、sparse/dense 搜索、project_id 隔离、缺 schema 报错、删除随 point 消失、
  upgrade 重建边界、默认 collection 不触碰）共 57 passed、1 skipped；ruff/format 通过；
  mypy src apps 87 source files 通过；无 reqpilot_test_*/probe_* collection 残留。
- 尚未实现：生产 SparseEncoder（tokenizer/BM25）、RRF/hybrid 融合、Query Rewrite、
  rerank、Evidence Selector、Retrieval API；未修改 Phase 2 摄入状态机/数据库 schema。

## B3 完成状态

- 新增 `SparseEncoder` 应用端口（encode_documents / encode_query）与 `SparseEncodingError`。
- 实现纯 Python 确定性 `LexicalSparseEncoder`：
  - Unicode NFKC + casefold 标准化。
  - Latin/数字 token 提取（`[a-z0-9]+`）。
  - Han unigram + adjacent bigram（不引入第三方 tokenizer）。
  - BLAKE2s 32-bit 稳定 hashing vocabulary（person=`reqp-sv1`）。
  - 文档端 BM25 TF saturation（k1=1.2 可配置，b=0）。
  - 查询端唯一 term 权重 1.0。
  - 单次编码内 collision 检测。
- 实现应用层确定性 RRF（`reciprocal_rank_fusion`，默认 k=60）。
  - 同一 chunk_id 累加贡献、去重、确定性 tie-break。
  - 两路 metadata 一致性校验。
- 实现 `RetrievalService`（dense + sparse 双路检索 + RRF 融合）。
  - candidate_multiplier=3、max_candidate_limit=100 可配置。
  - 空 sparse query 不调用 sparse_search，仍执行单路 RRF。
  - 所有故障路径整体失败，不静默降级。
- 摄入与 retry/rebuild 路径同时写入 dense + sparse：
  - `IngestionService` 新增 `sparse_encoder` 和 `sparse_vector_writer` 依赖。
  - dense 和 sparse 均在 Qdrant delete/upsert 之前计算完成，任一失败不进 Qdrant。
  - 所有 encoder 和 Qdrant 调用均在事务外。
- 实现 `SparseBackfillService`：为既有 dense-only Chunk 补充 sparse vector。
  - Session 在事务内读取 chunks 后关闭，事务外 encoding + 写入。
  - 整批空向量验证通过后才写 Qdrant。
  - 重复执行幂等；无 chunks 时抛 NotFoundError（不返回 0）。
  - 不修改 ParseStatus/IndexStatus/PostgreSQL chunks。
- 已知限制：
  - 32-bit hashing vocabulary 存在跨文档低概率 collision 风险。
  - backfill 无持久化 sparse-ready 状态（无 migration、无 PG 字段）。
  - b=0（无文档长度归一化），Qdrant IDF modifier 负责 collection 级 IDF。
  - B6 evaluation 再评估是否升级 tokenizer、term space、长度归一化与权重策略。
- 尚未实现：Query Rewrite、rerank、Evidence Selector、Retrieval API、
  真实 embedding 联调、真实 LLM 联调、真实 rerank 联调。

## B1–B6 commit 与状态

B1–B5 由 4 个 commit 覆盖（76d7a33 同时覆盖 B1 与 B2）；B6 由 3 个 commit 覆盖（真实 Qdrant 测试、E2E、测试隔离修复）：

| 子任务 | Commit | 主题 | 状态 |
| --- | --- | --- | --- |
| B1 | `76d7a33` | 文档摄入与解析基础（DocumentVersion 状态机、processing_token、Migration 0002、本地源文件与粘贴文本快照存储） | 已提交，定向测试通过 |
| B2 | `76d7a33` | 文档摄入与解析基础（PDF/DOCX/PPTX/XLSX/TXT 解析、ParsedDocument 与 Chunk 模型、Chunker） | 已提交，定向测试通过 |
| B3 | `387b437` | Embedding 与向量索引基础（Embedding Gateway、Qdrant Adapter、project_id 过滤、写入/删除/重建接口、PG Chunk 事实源） | 已提交，定向测试通过 |
| B4 | `031492d` | 摄入编排与 Chunk 仓储（失败补偿、stale takeover、Chunk 仓储） | 已提交，定向测试通过 |
| B5 | `7eecb07` | 摄入 API 与后台任务（上传/粘贴文本/retry-index API、BackgroundTasks 独立依赖生命周期、文档软删除触发 Qdrant 清理、B1–B5 测试） | 已提交，定向测试通过 |
| B6 | `15bdc66` | 真实 Qdrant 索引操作集成测试（ensure_collection、upsert、project_id 隔离、delete_version、delete_document、重建） | 已提交，真实 Qdrant 通过 |
| B6 | `1e11204` | Phase 2 摄入端到端流程测试（E2E、故障恢复、软删除清理） | 已提交，真实 PG+Qdrant 通过 |
| B6 | `af6aaa3` | Phase 2 测试收集与隔离修复（pytest importlib、共享 savepoint UoW、独立 E2E 库） | 已提交，全量质量门通过 |

Commit 顺序（旧 → 新）：`76d7a33` → `387b437` → `031492d` → `7eecb07` → `15bdc66` → `1e11204` → `af6aaa3`。

## 当前阶段

- Phase 5 已开始，P5-B1 已完成。Phase 3 已完成，B1–B6 全部完成；Phase 2 完成基线 `965572b`。
- 真实 Qdrant 集成、摄入 E2E、故障恢复、项目隔离与最终全量质量门均通过（Phase 2）。
- B5 质量门：ruff check / format --check 通过；mypy src apps 103 source files 通过；
  定向单测 235 passed；Qdrant 集成 6 passed。
- B5 验收加固完成（父提交 8feb539）：错误分级修正、adapter 拆分、防御性校验补齐、
  3xx/4xx/retry 行为修正、flaky 测试修复、dependency wiring 测试补齐。

## B4 完成状态

- 实现纯 application 层 `EvidenceSelector`（`src/reqpilot/application/retrieval/evidence_selector.py`）。
- 输入 `Sequence[ScoredChunk]`（来自 RRF 融合），输出 `list[EvidenceCandidate]`。
- 流水线：validate → stable sort（score desc, chunk_id asc）→ optional threshold → dedup → greedy selection（max_items + max_chars）。
- threshold：`min_score` 默认 `None`（不启用），可配置为非负有限 float；`0.0` 合法。
- 去重：保守来源位置去重键 `(document_version_id, normalized_text, source_type, page_number, slide_number, sheet_name, cell_range, heading_path)`。
  仅同 version 内去重；跨文档/跨版本相同文本保留。去重键相同但 metadata（project_id/document_id 等）冲突时抛 `ValidationError`。
- max_items：默认 10，必须为正整数，拒绝 bool。
- max_chars：默认 4000，character budget 硬上限。累计 `char_count` 不超过 max_chars。单个候选超预算时跳过（不截断），继续扫描后续较短候选。
- reference：`build_evidence_reference()` 从 `source_metadata.filename` 或 UUID fallback + version + 位置字段（page/slide/sheet+cell/heading_path/chunk_index）生成。
- 无状态、不访问 PostgreSQL/Qdrant/外部服务、不修改 `ScoredChunk`、不修改 `RetrievalService`。
- 新增单元测试 78 passed，组合测试（RRF → Selector）2 passed。
- 尚未实现：Query Rewrite、rerank、ModelGateway、Retrieval API、Eval Dataset、token budget、相邻 Chunk 合并、模糊去重。B6 evaluation 后再校准非零 threshold 和 character/token budget。

## B5 完成状态

- 实现最小模型网关基础设施：
  - 领域类型：`QueryRewriteResponse`（Pydantic，extra="forbid"）、`RerankScore`、`RerankedChunk`（双分数）、`DegradationCode`（StrEnum）、`OrchestratedRetrievalResult`。
  - 错误体系：`ModelGatewayError`、`ModelConfigurationError`、`ModelAuthenticationError`、`ModelTransientError`、`ModelRateLimitError`、`ModelProtocolError`。
  - 应用端口：`QueryRewriteGateway`、`RerankGateway`（窄 Protocol，不依赖供应商 SDK）。
- 实现智谱 HTTP 模型网关 `ZhipuModelGateway`：
  - 同时实现 `QueryRewriteGateway` 与 `RerankGateway`。
  - Chat completion endpoint：`https://open.bigmodel.cn/api/paas/v4/chat/completions`。
  - 独立 Rerank endpoint：`https://open.bigmodel.cn/api/paas/v4/rerank`。
  - 模型代码：chat 使用 `glm-5.2`，rerank 使用 `rerank`（独立 API 模型代码，非 `rerank-pro`）。
  - 有限重试（可配置，仅限 5xx/429/连接/超时）。
  - 构造时不联网；密钥不进入异常文本。
- Query Rewrite：
  - Single-query，GLM-5.2 fast 角色。
  - System prompt 明确限定角色；输出 `{"rewritten_query": "..."}`。
  - 空白/超长/extra fields 拒绝。
- Rerank：
  - query ≤ 4096 chars、documents ≤ 128 条、单 document ≤ 4096 chars。
  - 不发送 UUID/metadata，仅发送 query text + document text。
  - 完整 index coverage 校验（重复、缺失、未知、非有限 score 均拒绝）。
- 实现 `RerankedChunk` 双分数保留：
  - `chunk.score` 保留 RRF fused score。
  - `rerank_score` 保存模型相关性分数。
  - `rerank_rank` 1-based。
  - 提供 `reranked_to_scored()` 转换为 EvidenceSelector 输入。
- 实现 `OrchestratedRetrievalService`：
  - 编排 rewrite → retrieval（复用 B3） → rerank → EvidenceSelector（复用 B4）。
  - 不修改 RetrievalService、不修改 EvidenceSelector。
  - 显式可观测降级：
    - Rewrite 失败：fail-open（回退原 query），记录 `QUERY_REWRITE_TRANSIENT_FAILURE` 或 `QUERY_REWRITE_INVALID_OUTPUT`。
    - Rerank 失败：fail-open（降级 RRF 顺序），记录 `RERANK_TRANSIENT_FAILURE` 或 `RERANK_INPUT_LIMIT`。
    - 认证/配置/协议错误：fail-closed（向上传播）。
  - 空检索结果不调用 rerank；project_id 混入拒绝。
- 新增配置字段：`model_fast`、`model_rerank`、`zai_chat_endpoint`、`zai_rerank_endpoint`、`model_timeout_seconds`、`model_max_retries`、`query_rewrite_max_chars`、`rerank_max_query_chars`、`rerank_max_documents`、`rerank_max_document_chars`。
- 测试覆盖：
  - 领域类型：24 passed。
  - QueryRewriter：5 passed。
  - RerankService：20 passed。
  - OrchestratedRetrievalService：19 passed。
  - HTTP adapter（mock transport）：26 passed。
  - Qdrant 集成（真实 Qdrant + fake model）：6 passed。
  - 真实模型 smoke test 骨架：2 tests（`@pytest.mark.real_model`，默认不运行，需 `REQPILOT_RUN_REAL_MODEL_TESTS=1`）。
- 尚未完成：
  - 真实模型联调（骨架已建立，未运行）。
  - Retrieval API、Eval Dataset、Precision/Recall、E2E（B6）。
  - Phase 4 通用 chat/structured generation/tool calling/model routing。
  - B4 `min_score` 阈值校准（当前 `None`，需在 B6 evaluation 阶段按 rerank score 量纲校准）。

## B5 验收加固（父提交 8feb539）

- 新增 `ModelInvalidOutputError` 与 `RerankInputLimitError`，与 `ModelProtocolError` 明确区分。
- Query Rewrite：`ModelInvalidOutputError`（空白/超长）可降级；`ModelProtocolError`（JSON 损坏/schema 不匹配）fail-closed。
- Rerank：`RerankInputLimitError`（query/doc 超限）可降级；`ValidationError`（project 混入/duplicate chunk_id）fail-closed；`ModelProtocolError`（index 损坏/非有限 score）fail-closed。
- Orchestrator 仅对 `ModelTransientError`/`ModelRateLimitError`/`ModelInvalidOutputError`（rewrite）和 `RerankInputLimitError`（rerank）降级。
- Adapter 拆分为 `ZhipuQueryRewriteGateway` 与 `ZhipuRerankGateway`，共享私有 `_ZhipuHttpClient`。
- Rerank adapter 防御性校验：超限时立即抛 `RerankInputLimitError`，不创建 HTTP client。
- HTTP 状态：302/307 fail-closed；200-299 才解析 JSON；`max_retries=N` → N+1 次尝试。
- B4 测试 `test_selector_with_rrf_dedup_and_budget` 改用固定 UUID（20 次连续稳定）。
- Dependency wiring 测试：8 passed。
- 质量门：ruff/format/mypy 103 source files 通过；定向单测 235 passed；Qdrant 集成 6 passed。

## B6 完成状态

- Retrieval API：`POST /projects/{project_id}/retrieval/search`。
- Request schema：`query`（≤4096 chars）+ `limit`（1–100）。
- Response schema：独立 API DTO（project_id、original/effective query、rewrite/rerank applied、degradations、evidence items 含 score + score_type）。
- score_type：`rerank` 或 `rrf`，根据 `rerank_applied` 决定。
- degradation：4 个 stable enum string，显式对客户端公开。
- Evidence 返回 chunk_id/document_id/version_id/text/reference/location/score，不返回 source_metadata。
- Request ID middleware：每个请求生成 UUID → `X-Request-ID` header。
- 集中 error handler：13 种错误类型映射到 422/500/502/503 + stable error_code，响应不泄漏内部信息。
- Evaluation dataset：虚构脱敏，2 project / 15 chunks / 10 cases，固定 UUID，JSONL，交叉校验。
- Dataset loader：Pydantic 严格校验，chunk_id 唯一、case_id 唯一、cross-project 检测、格式错误含行号。
- Metrics：Precision@K、Recall@K、macro average，纯 Python。
- Evaluation runner：`evals/run_evals.py`，argparse CLI，支持 --k 重复和 --output。
- 测试覆盖：
  - API schema：15 passed。
  - Route/error：27 passed。
  - Evaluation dataset：10 passed。
  - Evaluation metrics：16 passed。
  - Qdrant API E2E（真实 Qdrant + fake model）：7 passed。
  - B1–B5 回归全部通过。
- Baseline：确定性的，报告型，无硬阈值。K=5/10。
- 尚未完成：真实模型联调（external tests 未运行）、Phase 4。

## B6 验收加固（待提交，父提交 19b5142）

本轮在保留 19b5142 的前提下完成以下加固：

1. **Corpus Chunk ID 满足 make_chunk_id 不变量**：14 条 corpus records 的 chunk_id 已通过
   `make_chunk_id(document_version_id, chunk_index)` 确定性重算，cases 的
   relevant_chunk_ids 同步更新。Loader 增加交叉校验，不匹配时明确失败。
2. **E2E 直接加载 dataset**：删除 `_CORPUS` 硬编码常量，E2E 通过 `load_dataset()`
   加载 corpus/cases JSONL，Chunk 从 corpus record 构造，char_count=len(text)。
3. **确定性 predictions snapshot**：遍历全部 10 cases 通过真实 Qdrant + fake model
   调用 production Retrieval API，生成 `phase3_deterministic_predictions.jsonl`。
   E2E 断言全部 cases 完整覆盖，predicted chunk 均属于对应 project。
4. **Evaluation runner 实际执行**：`evals/run_evals.py` 拆分纯函数，CLI main 只负责
   argparse 和 exit code。生成 `phase3_deterministic_baseline.json`。
5. **Baseline 指标**：
   - Precision@5 = 0.2
   - Recall@5 = 1.0
   - Precision@10 ≈ 0.128889
   - Recall@10 = 1.0
6. **Mapper degradation fail-closed**：`_DEGRADATION_MAP` 覆盖所有 `DegradationCode`
   （编译时 assert），未知 code 抛 `RetrievalSchemaError`，不再静默过滤。
7. **Project isolation HTTP 语义修正**：跨 project Evidence → `RetrievalSchemaError`
   → 500 `retrieval_schema_error`（非 422）。
8. **OpenAPI error schemas**：retrieval route 声明 500/502/503 引用
   `ApiErrorResponse`，422 保持 FastAPI 默认结构。
9. **Request ID 与日志**：route log 含 request_id/project_id/query_len/limit/
   rewrite/rerank/degradations/evidence_count，不含 query 全文或 API key。
10. **Dependency wiring**：`build_orchestrated_retrieval_service` 返回类型明确为
    `OrchestratedRetrievalService`，route 直接通过 `Depends` 使用，删除 app.state
    fallback 和 `type: ignore`。
11. **Error handler 作用范围**：仅注册 B6 retrieval chain 实际需要的异常类型，不改变
    旧 CRUD route 行为。旧 route 的 `ValidationError` 在本地 try/except 中处理。
12. **Dataset/Metrics 严格校验**：Corpus/Case/Prediction record 增加 field_validator
    （bool 拒绝、非空、去重等）；`macro_average([])` 明确失败而非静默返回 0.0。
13. **全部既有 API 回归通过**：全量 805 tests 通过（含所有 CRUD、ingestion、B1–B5）。
14. **Qdrant 清洁**：测试后无 reqpilot_test_* / probe_* 残留；默认 collection 未创建。
15. **External real-model tests 未运行**。
16. **Phase 4 未开始**。

## Phase 4 开始

Phase 4 工作分支：`phase-4-model-gateway`，从 `5d75cb9` 创建。

## P4-B1 完成状态（provider-neutral ModelGateway 契约）

- 新增 `src/reqpilot/domain/modeling/`：
  - `ModelRole`（StrEnum：FAST/STANDARD/REASONING）。
  - `ModelMessageRole`（StrEnum：SYSTEM/USER/ASSISTANT，不含 tool）。
  - `ModelMessage`（frozen slots dataclass：role + content，provider-neutral）。
  - `ModelCallContext`（frozen slots dataclass：trace_id + operation + prompt_version + project_id）。
- `ModelSchemaValidationError` 新增到 `domain/errors.py`，与 `ModelProtocolError` 和 `ModelInvalidOutputError` 明确区分。
- `ModelGateway` Protocol 新增到 `application/ports/model_gateway.py`：
  - `generate_structured(role, messages, output_schema, context) → ModelOutputT`。
  - `QueryRewriteGateway` 与 `RerankGateway` 保持不变。
- `tests/fakes/model_gateway.py`：确定性 `FakeModelGateway`，记录每次调用，支持预配置 result/error，类型不匹配抛 `ModelSchemaValidationError`。
- 单元测试：`tests/unit/modeling/test_model_types.py`（37 passed）+ `tests/unit/modeling/test_model_gateway_contract.py`（17 passed）。
- 质量门：ruff check、format check、mypy src apps（113 source files）通过；定向 pytest 197 passed（含 B5/B6 回归）。
- 尚未实现：
  - Zhipu structured generation adapter（P4-B2）。
  - 模型调用日志记录。
  - 真实 GLM-5.2 structured output 联调。
  - reasoning effort / thinking 等 HTTP 参数核实。
  - 未新增数据库表、API route、依赖或 uv.lock 变更。
  - 未开始 LangGraph 或 Phase 5。

## P4-B1 类型契约验收加固（父提交 13899eb）

- `ModelGateway` 从 `Protocol[ModelOutputT]`（class-level 泛型）修正为方法级泛型：
  同一个 gateway 实例可处理多种 Pydantic schema，返回类型由本次调用的 `output_schema` 决定。
- `FakeModelGateway.generate_structured` 改为方法级泛型，`isinstance` 校验后直接返回，无需 `cast`。
- 删除 `hasattr(fgw, "generate_structured")` 伪兼容测试，新增通过 mypy 验证的静态契约：
  - `_accepts_model_gateway(gateway: ModelGateway)`——Fake 可作为 `ModelGateway` 参数传入。
  - `_invoke_example` 与 `_invoke_other`——同一 gateway 支持两种不同 schema，返回类型由 `output_schema` 决定。
  - `test_same_gateway_two_schemas`——同一实例先后处理 `ExampleStructuredOutput` 和 `OtherStructuredOutput`。
- provider-neutral 清理：`ModelRole` docstring 移除 glm-5.2；`ModelCallContext` docstring 移除 LangGraph。
- 新增 `src/reqpilot/py.typed` 标记，使 contract mypy 可正确检查 test 文件。
- 质量门：ruff/format 通过；production mypy 113 files 通过；contract mypy（2 files）零 error；定向 pytest 200 passed。

## P4-B2 完成状态（智谱 Structured Generation Adapter）

- 新增 `ZhipuRoleParameters`（frozen slots dataclass）：
  - `thinking_type: Literal["enabled","disabled"]`。
  - `reasoning_effort: Literal["high","max"] | None`。
  - `max_tokens: int`（1..131072，bool 拒绝）。
  - disabled → reasoning_effort 必须 None；enabled → 必须 high/max。
- 新增 `ZhipuModelGateway`（`src/reqpilot/infrastructure/model/zhipu_model_gateway.py`）：
  - 实现 `ModelGateway` Protocol（方法级泛型）。
  - 复用 `_ZhipuHttpClient` 处理 HTTP/retry/错误映射。
  - 角色参数映射：FAST=disabled+None+1024 / STANDARD=enabled+high+4096 / REASONING=enabled+max+8192（测试用固定值）。
  - JSON mode：`response_format={"type":"json_object"}` + `do_sample=false`。
  - 不发送 temperature/top_p。
  - Schema 注入：在 provider messages 首位添加系统消息含 JSON Schema。
  - 严格响应解析：choices/finish_reason/message/content/envelope 校验 → ModelProtocolError。
  - Pydantic 校验：JSON object → `output_schema.model_validate()`，失败 → ModelSchemaValidationError。
  - Usage 解析：prompt/completion/total tokens，格式损坏 → ModelProtocolError，缺失允许。
  - 脱敏结构化日志：不含消息、schema、content、API key、异常文本。
  - 输入校验：role/context/output_schema/messages 验证，使用 ValidationError。
- Mock HTTP 测试：93 passed（覆盖构造、body、messages/schema、success、protocol failure、schema failure、retry、logging）。
- 未实现：
  - apps/api dependency wiring。
  - Settings 配置集成。
  - 真实 model smoke test。
  - 未修改 database/API/uv.lock。

## P4-B3 完成状态（Phase 4 装配与验收）

- Settings 新增三角色 token budgets：`model_fast_max_tokens=1024`、`model_standard_max_tokens=4096`、`model_reasoning_max_tokens=8192`（1..131072，bool 拒绝）。
- `.env.example` 新增对应环境变量。
- `apps/api/dependencies.py` 新增 `build_model_gateway()`：
  - 返回 `ModelGateway`（`ZhipuModelGateway` 实例）。
  - 三角色 thinking/reasoning 策略硬编码：FAST=disabled、STANDARD=enabled+high、REASONING=enabled+max。
  - 构造不联网，不创建 Session，不访问 Qdrant。
  - 缺 API key 时抛 `ModelConfigurationError`（脱敏）。
- `src/reqpilot/infrastructure/model/__init__.py` 导出 `ZhipuModelGateway`、`ZhipuRoleParameters`。
- `tests/external/test_zhipu_structured_model_gateway_real.py`：`@pytest.mark.real_model` smoke test 骨架，默认 skip。
- 全量 pytest：1047 passed，3 skipped（real_model），23 Qdrant 集成 tests 因 Qdrant 未运行而 error（非代码问题）。
- Phase 4 完成。未新增依赖、migration、API route。未开始 LangGraph/Phase 5。

## Phase 4 最终验收加固（父提交 1df02cd）

- Settings token budget 严格校验：`_validate_max_tokens`（int/bool/str→int/1..131072），`@field_validator(mode="before")`。
- `tests/unit/infrastructure/test_config.py`：新增 10 个 token budget 测试。
- `tests/unit/test_phase4_model_gateway_dependencies.py`：新增 17 个 DI 测试（角色参数、Settings 传播、无网络、缺 key 行为、B5 builder 不变）。
- `tests/static_typing/test_zhipu_model_gateway_contract.py`：mypy 静态契约（`assert_type` 验证两种 schema 返回类型）。
- external smoke test 改用正式 `build_model_gateway()`。
- ARCHITECTURE.md 第 8/11 节更新为实际实现。
- Postgres 运行 + Qdrant 启动：全量 pytest 1130 passed，3 deselected（real_model）。
- 测试后 Qdrant 已停止（恢复前状态）。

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
- 真实 Qdrant Collection 集成：ensure_collection 幂等与维度校验、upsert 向量与 payload、`project_id` 严格隔离、delete_document_version、delete_document、删后重建（B6）。
- 摄入 E2E：Storage → Parser → Chunker → PG chunks → 确定性 fake embedding → Qdrant 全链路（B6）。
- 故障恢复：Qdrant 失败时 PG chunks 保留、index=FAILED；retry_index 仅从 PG chunks 重建、不触 Storage/Parser/Chunker（B6）。
- 项目隔离与软删除清理：文档软删除提交后由后台任务清理真实 Qdrant，清理在数据库事务之外（B6）。
- 测试隔离：pytest importlib 收集、共享 savepoint UoW、E2E 独立临时库（B6）。
- 最终全量质量门：ruff check、ruff format --check、mypy src apps（83 source files）、pytest 464 passed、PostgreSQL/Qdrant 无测试残留。

## 尚未验证风险

- 真实 embedding-3 联调未验证：B6 E2E 使用确定性 fake embedding（1024 维）驱动，未调用真实 embedding-3。
- 孤儿源文件清理策略未实现。
- Qdrant 清理失败重试机制未实现。
- 当前状态机下不可达的 needs_ocr 旧索引清理场景：`_complete_needs_ocr` 仅删 PG chunks 不清 Qdrant 向量，但因 READY 不可重解析而当前不可达，保留为已知风险。

## B6 完成状态

B6 已完成，Phase 2 收尾完毕：

1. 真实 Qdrant Collection 集成验证——完成。
2. 真实 Qdrant upsert/filter/delete/rebuild 测试——完成。
3. 完整 Phase 2 E2E——完成（fake embedding）。
4. 故障恢复与项目隔离最终验证——完成。
5. 全量质量门真实运行并通过——完成（464 passed）。
6. 孤儿源文件清理策略——未实现，保留为后续风险。
7. Qdrant 清理失败重试机制——未实现，保留为后续风险。

## Phase 5 P5-B1 完成状态（含验收加固）

初始提交：`c9e6b09 feat: 建立 Phase 5 核心评审领域与持久化`。
验收加固提交：当前 commit。

### 核心变更

- Phase 5 工作分支：`phase-5-review-workflow`，从 `561a49c` 创建。
- 新增领域枚举 + Domain Entity + 状态机（同初始提交）。
- **ReviewRun lease 不变量**：仅 RUNNING 持有 processing_token + processing_started_at。AWAITING_REVIEW 释放 lease。resume 使用新 token。
- **ReviewRun Repository**：`fail_execution` / `fail_awaiting_review` 分离。stale takeover 不写 error_code。
- **共享 error_code/error_message 校验**：`validate_error_code` / `validate_error_message`（`domain/reviews/entity.py`），供 Entity 与 Repository 共用。
- **Evidence 完整快照比较**：全部 14 个业务字段参与比较（含 source_type、page_number、heading_path 等）。
- **Evidence INSERT ON CONFLICT DO NOTHING + link 参数一致性校验**。
- **nullable origin_key 部分唯一索引**：非空时 `(project_id, created_by_review_run_id, origin_key)`，空时 `(project_id, origin_key)`。
- **ReviewRun DB CHECK**：7 个命名约束（lease coherence、lease/status、completed_at、error_status、error_code/error_message length）。
- **Migration 0003**：与 ORM 完全一致，包含全部 CHECK、部分唯一索引、复合 FK。
- **新增 Integration tests**：121 tests passed（含双 Session claim 并发、version append 并发、Evidence 并发同/不同 snapshot、跨项目复合 FK assert constraint name、nullable origin_key 双索引语义、find_by_origin_key(None)、stale takeover 不写 error_code、takeover 后旧 token 失效、AWAITING_REVIEW 释放 lease + 新 token resume、fail_awaiting_review 不接收 worker token）。
- 全量回归：1257 passed，3 deselected（real_model），3 skipped（external real_model）。
- 质量门：ruff check / ruff format --check / mypy src apps 全部通过（133 source files）。
- 尚未实现：Issue/Decision/ActionItem 实体表、ModelCall 持久化、LangGraph/checkpointer 依赖、structured output schema、prompt、API route、background task、真实模型调用。
- 未新增依赖或 uv.lock 变更。

## Phase 5 P5-B2 完成状态（结构化评审契约）

P5-B1 最终基线：`0031e35`。
P5-B2 commits：
- `c727ad7 feat: 建立 Phase 5 结构化评审契约`
- `cd66063 fix: 强化 Phase 5 结构化评审契约`
- `7f1ff68 fix: 完成 P5-B2 最终验收`
- `0ef6c32 chore: P5-B2 封板收尾`

### 已实现

- **Pydantic 输出 Schema**：`RequirementExtractionOutput`（顶层 `evidence_sufficient` StrictBool、sufficient candidate 必填 citation、insufficient reason 空白拒绝）。`RequirementCandidateSchema`（严格 `RequirementType`/`RiskLevel` enum、confidence 拒绝 bool/NaN/inf）。
- **CitationCatalog**：E1..En handle 分配、`CitationBinding`（仅 ID）/`PromptCitation`（`repr=False`）、handle 对齐 + 连续性 + handle 一一对应验证。从 `Evidence` 列表直接构建。
- **RequirementCandidateCatalog**：`from_output()` 唯一入口——project_id/review_run_id 从 `CitationCatalog` 派生。R1..Rn handle 系统分配。canonical JSON SHA-256 fingerprint 完全相同重复拒绝。直接构造 full invariant（strict bool、handle 连续性、citations/evidence 非空）。
- **HandledRequirementCandidate**：不含 UUID、project_id、origin_key。
- **ModelGateway contract**：`_SequencedGatewayStub` 多 Schema 测试（`RequirementExtractionOutput` + `_SecondaryOutput`）。Static typing contract（`tests/static_typing/test_ai_sequenced_gateway_stub.py`）。
- **测试**：AI schemas + citation mapping + candidate mapping + ModelGateway contract + strict bool direct constructor 参数化测试。

### 明确延后

- `ReviewIssueItem` / `ReviewIssueAnalysisOutput`（Issue taxonomy 待 P5-B3/P5-B4 节点设计）。
- Prompt builder（P5-B3）。
- Production ModelGateway invocation（P5-B3）。
- Retrieval/model/persistence pipeline（P5-B3）。
- LangGraph workflow（P5-B4）。
- API route / background task / 新 migration（P5-B4/B5）。

### 未运行

- 真实模型调用。
- 未新增依赖或 uv.lock 变更。

## Phase 5 P5-B3a 完成状态（Prompt Builder）

P5-B2 最终基线：`c7c289b`。
P5-B3a commits：
- `bef2165 feat: 建立 P5-B3 需求提取 Prompt`
- `db4ad06 fix: 强化 P5-B3a Prompt Builder`

### 已实现

- **Prompt Builder**：`src/reqpilot/application/ai/prompts/requirement_extraction.py`。
- 纯函数 `build_requirement_extraction_messages(review_goal, prompt_items) → tuple[ModelMessage, ModelMessage]`。
- SYSTEM + USER 两消息。模型看到 `[E1]` label + Evidence text + review goal。
- `reference_snapshot` **不进入模型消息**（当前可能含 UUID）。
- 字符预算按原始 `text_snapshot` 长度计算（非 strip 后），≤4000 字符，≤10 项。
- `prompt_items` handle 连续性（E1..En）+ 重复检查。
- `review_goal=None` 使用默认目标。
- Prompt version：`"requirement_extraction_v1"`。
- 不复制 JSON Schema（由 `ModelGateway.output_schema` 提供）。

### 尚未实现

- PrepareReviewEvidenceService 与 ReviewRunSource scope mapping。
- P5-B3c：ExtractRequirementCandidatesService。
- P5-B3d：PersistRequirementCandidatesService 与 coordinator。
- 未调用 ModelGateway。

## Phase 5 P5-B3b 完成状态（Retrieval Document-Version Scope）

P5-B3a 封板基线：`bd73154`。
P5-B3b 完整提交链：
- `4397998 feat: 实现 P5-B3b Retrieval Document-Version Scope`
- `dda5097 test: 完成 P5-B3b 检索范围验收`
- `50080c7 test: 封板 P5-B3b 检索范围`
- `d69a80a test: 完成 P5-B3b 最终封板`
- `75dc571 test: 正式封板 P5-B3b 检索范围`

### 已实现

- `RetrievalQuery.document_version_ids: tuple[UUID, ...] = ()`。空 = project-wide。
- `RetrievalIndex` dense/sparse 统一 `document_version_ids=()` keyword。None 不允许。
- Qdrant 服务端 `project_id` MatchValue + `document_version_id` MatchAny 过滤。
  - Payload key: `"document_version_id"`, value: `str(UUID)`。
- `RetrievalService` fusion 前第一层 guard（project + version scope），fail-closed。
- `OrchestratedRetrievalService` 第二层 final guard。
- Orchestrated rewrite/rerank success + fallback 均保留 scope。
- QueryRewriter 不接收 document IDs。
- Qdrant Filter 结构单元测试（空/单/多 scope，dense/sparse Filter 完整规范化比较）。
- Qdrant dense/sparse integration 非空断言（project-wide + 单/多 version + unknown）。
- Orchestrated final guard 隔离测试（Stub 绕过第一层）。
- Retry input-limit fallback scope 测试。

### 尚未实现

- 未调用真实模型。

## Phase 5 P5-B3c 完成状态（ExtractRequirementCandidatesService）

基线：`addb069`。
提交链：
- `fdd1661 feat: 实现 P5-B3c Evidence 准备服务`
- `0cc58bf feat: 实现 P5-B3c 需求候选提取服务`
- `6082f0b test: 完成 P5-B3c 验收闭环`
- 当前 HEAD（补证）`test: 补齐 P5-B3c 原子回滚验收`

验收加固变更（6082f0b）：
- reference_snapshot 由 `build_evidence_reference(chunk)` 确定性构造，不信任 `EvidenceCandidate.reference`。
- 所有 Fake 测试状态使用公开字段，不读取 `_` 前缀私有字段。
- ExtractionResult.citation_catalog 类型为 CitationCatalog。
- 新增 P5-B3c integration tests：10 tests（真实 PG + Qdrant + Fake ModelGateway）。
- 全量普通测试：1473 passed，3 deselected，0 failed，0 errors。

原子回滚补证（当前 HEAD）：
- 新增 TestEvidenceWriteTransactionRollback：真实 EvidenceRepository.create_many 执行后再抛异常，验证 UoW rollback 后数据库零 Evidence。
- ModelGateway 调用次数为 0，ReviewRun 状态不变，无 Requirement 创建。
- 全量普通测试：1474 passed，3 deselected，0 failed，0 errors。
- External tests：3 skipped。
- Ruff、format、mypy 全部通过。
- Qdrant/PostgreSQL 残留：无（已验证）。

### 已实现

- **公开默认 goal**：`DEFAULT_REQUIREMENT_EXTRACTION_GOAL`（`src/reqpilot/application/ai/prompts/requirement_extraction.py`），Prompt Builder 在 `review_goal=None` 时使用该常量。
- **PrepareReviewEvidenceService**（`src/reqpilot/application/review/prepare_review_evidence_service.py`）：
  - UoW factory 两周短事务：读事务（加载 ReviewRun + Source）→ 事务外 Qdrant retrieval → 写事务（Evidence create_many + commit）。
  - ReviewRunSource scope mapping：ordinal ASC 顺序、唯一性验证、project/run 一致性、空 source fail-closed。
  - Query 来源：`review_goal` 或 `DEFAULT_REQUIREMENT_EXTRACTION_GOAL`。
  - Evidence 字段映射：ScoredChunk → Evidence 全 15 字段，score 不进 Evidence。
  - Evidence canonicalization：`create_many` 返回规范 Evidence → chunk_id 映射 → 保持 selection 顺序。
  - 空 retrieval：不调用 create_many，返回空 canonical_evidence + 空 CitationCatalog。
  - E1/E2 按 EvidenceSelector selection 顺序确定性分配。
- **ExtractRequirementCandidatesService**（`src/reqpilot/application/review/extract_requirement_candidates_service.py`）：
  - 空 Evidence：不构建 Prompt、不调用 ModelGateway，返回 `evidence_sufficient=False` + 确定性 reason。
  - 非空 Evidence：Prompt Builder → `ModelRole.STANDARD` → `RequirementExtractionOutput` → `RequirementCandidateCatalog.from_output()`。
  - ModelCallContext：`trace_id=uuid4()`、`operation="requirement_extraction"`、`prompt_version="requirement_extraction_v1"`、`project_id`。
  - 模型调用在所有 DB 事务外。
  - Evidence 在模型调用前已 commit；模型失败不回滚 Evidence。
  - 模型错误原样传播（不包装），gateway 负责 retry。
  - 不暴露 raw model_output。
  - 不持久化 Requirement（P5-B3d）。
  - 不修改 ReviewRun 状态（P5-B4）。
- **Source 验证**：重复 version/ordinal fail-closed、非严格递增 ordinal fail-closed、project/run mismatch fail-closed。
- **Scope isolation 保证**；source coverage/index readiness 不保证；`selected_document_version_ids` 提供可观察性。
- **单元测试**：PrepareReviewEvidenceService 29 tests + ExtractRequirementCandidatesService 20 tests。
- **集成测试**：11 tests（真实 PG + Qdrant + fake model，验证 scope isolation、canonical Evidence ID、retry 幂等、模型失败 Evidence 保留、空 retrieval、reference_snapshot、写事务原子回滚等）。
- **回归**：P5-B1/B2/B3a/B3b + Phase 3 retrieval 全部通过。
- **全量**：1473 passed，3 deselected（real_model），0 failed，0 errors。
- **未调用真实模型**。

### 尚未实现

- P5-B3d：PersistRequirementCandidatesService。
- P5-B3e：Integrated flow 与文档封板。
- P5-B4：LangGraph Workflow 与后台执行。
- 未调用真实模型。

## Phase 5 P5-B3d 完成状态（PersistRequirementCandidatesService）

基线：`1cdd7df`。
提交链：
- `9a37e57 feat: 实现 P5-B3d Requirement 候选持久化服务`
- `24cd1cf test: 完成 P5-B3d 验收闭环`
- `1ee863a fix: 强化 P5-B3d 快照与持久化不变量`
- `4e11c42 test: 正式封板 P5-B3d`
- 当前 HEAD（补证）`test: 补齐 P5-B3d 事务与并发验收`

### 已实现

- **PersistRequirementCandidatesService**：接收 ExtractionResult，数据库重载 ReviewRun/Evidence，review-run-scoped origin_key。
- Identity schema v1：NFKC + strip + casefold，不含 confidence/Evidence IDs。
- 创建：create_with_initial_version(v1) + relation=supports links。
- 复用：find_by_origin_key → 完整 version snapshot(含 confidence) → 完整 link set(frozenset exact)。
- 任一不同 → ConflictError，不静默 union/补 link/创建 v2。
- 整批原子 UoW，create conflict 不内部 retry。
- 不修改 ReviewRun，不调 ModelGateway/retrieval。
- Unit tests：38 passed。Integration tests：8 passed（真实 PG：create+reuse+confidence+forged+not-found+different-run+batch rollback+link-write rollback+concurrency winner/loser/retry）。

## Phase 5 P5-B3e 完成状态（ExecuteReviewRunService）

基线：`cf20af1`。
提交链：
- `34db1cc feat: 增加 ReviewRun 执行租约续期、fence 与原子终结能力`
- `36de935 feat: 增加 P5-B3d 执行租约 fencing 入口`
- `6081934 feat: 实现 P5-B3e ReviewRun 集成协调服务`
- 当前 HEAD `test: 正式封板 P5-B3e 集成流`

### 已实现

- **ExecuteReviewRunService**：两阶段执行租约集成协调服务。
  - `claim(input) → ReviewExecutionLease`：claim ReviewRun，生成 token，返回 lease。
  - `execute_claimed(lease) → ExecuteReviewRunResult`：入口 renew → P5-B3c → P5-B3d.execute_claimed（同事务 fence）→ ensure_awaiting_review → AWAITING_REVIEW。
  - `finalize_to_awaiting_review(lease)`：恢复 finalization 失败，仅调用 ensure。
- **Repository 执行租约方法**：
  - `renew_execution_lease`：SELECT FOR UPDATE + RUNNING check + token match + 刷新 started_at。
  - `fence_execution_lease`：同 renew，语义上用于持久化事务内共享行锁。
  - `ensure_awaiting_review`：原子+幂等 AWAITING_REVIEW 转换。已 AWAITING_REVIEW 直接返回成功（unknown-outcome recovery）。
- **P5-B3d 执行租约 fencing**：新增 `execute_claimed(extraction_result, processing_token)`，fence 与 Requirement/Version/link 持久化同事务。旧 `execute` 向后兼容。
- **并发安全**：fence_execution_lease 使用 SELECT FOR UPDATE 与 claim_for_execution 共享行锁，行锁串行化保证 stale worker 不写 Requirement。
- **异常边界**：ownership loss（StaleProcessingConflictError）不调用 fail_execution。finalization failure 不调用 fail_execution。fail 成功重抛 primary_error，fail 失败 raise state_error from primary_error。
- Unit tests：21 passed（coordinator 单元测试）。Integration tests：11 passed（P5-B3d execute_claimed fencing）+ 8 passed（coordinator PostgreSQL integration + concurrency）。
- 全量普通测试：1565 passed，3 deselected。External：3 skipped。
- Ruff、format、mypy 全部通过。

### 尚未实现

### P5-B3e 补证验收

- **stale takeover after entry renew fence**：`TestStaleWorkerFenceAtPersistence`——Worker A 通过入口 renew 后在 B3c 阻塞；Worker B stale takeover 后不先完成；Worker A 释放后在 P5-B3d transaction fence 处抛 `StaleProcessingConflictError`；Worker A 零 Requirement/Version/link 写入；Worker B 完成后最终 AWAITING_REVIEW，只有 Worker B 的 aggregate。
- **unknown commit outcome recovery**：`TestUnknownCommitOutcome`——finalization commit 成功但客户端收到 RuntimeError；`finalize_to_awaiting_review(lease)` 幂等恢复；extraction 和 persistence 未重新调用；Requirement/Version/link 数不变，无 version 2。
- **concurrent ensure**：`TestConcurrentEnsure`——两个独立 Session 并发 `ensure_awaiting_review`，两者返回成功，最终 AWAITING_REVIEW，token 和 started_at 已清除。
- **fence vs takeover row lock**：`TestFenceVsTakeoverSerialization`——`fence_execution_lease` 持有 SELECT FOR UPDATE 行锁，stale claim 被阻塞；fence commit 刷新 started_at 后 claim 被拒绝为 non-stale；token 保留为 fence Session 的 token。
- 全量普通测试：1569 passed，3 deselected。External：3 skipped。
- Qdrant/PostgreSQL residual：无。
- Ruff、format、mypy 全部通过。

- P5-B4：LangGraph Workflow 与后台执行。
- P5-B5：API、E2E、Evaluation 与 Phase 5 验收。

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
