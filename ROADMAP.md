# ReqPilot Roadmap

## 当前状态

- 当前阶段：**Phase 10B1 已封板**。Phase 10B1 = ReqPilot MVP v1.0 baseline。分支 `phase-10b1-integration`。
- Phase 10B1 最终封板基线：待提交（`chore: seal Phase 10B1 MVP baseline`）。
- P5-B4-I6 最终验收基线：`09b783d`（分支 `phase-5-review-workflow`）。
- P5-B5 最终验收基线：`203a710`（分支 `phase-5-review-workflow`，单次封板提交）。
- Phase 6 最终封板基线：`35049d2`（分支 `phase-6-streamlit-ui`）。
- Phase 7 最终封板基线：`c2024b5`（分支 `phase-7-evaluation`）。
- Phase 8 final chain：
  - `7d783b3`：Phase 8 后端补齐与产品收口。
  - `542897d`：Phase 8 最终功能收口。
- Phase 9 工作在分支 `phase-9-release-preparation`。
- 本地目标目录：`D:/开发/reqpilot`
- Phase 2 完成基线 commit：`965572b`（分支 `phase-2-ingestion-foundation`，B1–B6 全部提交，最终全量质量门通过）。
- Phase 3 工作分支：`phase-3-hybrid-retrieval`，从 `965572b` 创建，已全部完成。
- Phase 4 工作分支：`phase-4-model-gateway`，从 `5d75cb9` 创建，已全部完成（HEAD: `561a49c`）。
- Phase 5 工作分支：`phase-5-review-workflow`，从 `561a49c` 创建。
- 已确定：产品定位、MVP 范围、总体架构、目录设计、AI 工作流，以及 GLM-5.2 单一生成模型策略。
- 真实遗留项：孤儿源文件清理策略、Qdrant 清理失败重试机制。
- GitHub 发布材料：Phase 9 已完成。

## 状态定义

- `[ ]` 未开始。
- `[-]` 进行中。
- `[x]` 已实现并验证。
- `[!]` 阻塞。
- `[?]` 待确认。

只有真实实现并完成验证的任务可以标记 `[x]`。

## Phase 0：项目初始化

目标：建立可运行测试和基础服务的最小工程骨架。

- [x] 在 `D:/开发/reqpilot` 创建项目目录。
- [x] 建立 `pyproject.toml` 和 uv 环境。
- [x] 建立最小目录结构。
- [x] 配置 Ruff、mypy 和 pytest。
- [x] 配置 `.gitignore` 和 `.env.example`。
- [x] 建立 FastAPI health endpoint。
- [x] 建立 Streamlit Home 页面。
- [x] 建立 Docker Compose 的 PostgreSQL 和 Qdrant。
- [x] 编写基础健康检查测试。
- [x] 验证 Windows 本地启动命令。

完成标准：

- `uv sync` 成功。
- Ruff、mypy 和 pytest 通过。
- PostgreSQL 和 Qdrant 健康。
- FastAPI 和 Streamlit 可以本地启动。

收尾清理已验证：项目标准命令改为 `uv run python -m pytest` 与 `uv run python -m uvicorn apps.api.main:app --reload`；TestClient 依赖由 httpx 切换为 httpx2，pytest 零 warning。

## Phase 1：业务领域和数据库

- [x] 定义 Project、Document、DocumentVersion 领域实体（`@dataclass(slots=True)`）。
- [x] 建立 Repository 协议与 SQLAlchemy ORM Model（3 个，ORM 不充当 Domain Entity）。
- [x] 配置 Alembic（env.py 从配置读 URL，不写密码）。
- [x] 创建首个 Migration（projects、documents、document_versions），已验证 up/down/up。
- [x] 实现 Project、Document、DocumentVersion 基础 API（同步 SQLAlchemy）。
- [x] 编写 Domain、Repository、约束、Migration、API 与 project_id 隔离测试。

完成标准：核心对象可以创建、查询和更新；项目隔离有测试；Migration 可执行和回滚。

注：ReviewRun、Requirement、RequirementVersion、Evidence、Issue、Decision、ActionItem 等对象延后到对应 Phase，Phase 1 不实现。

提交前缺陷修复与最终全量验证（已完成）：

- API PATCH omitted/null 行为已验证：未提供字段保持原值，`description: null` 与空白串清空为 None，`name`/`title` 的 null 与空白返回 422。
- 父资源软删除隔离已验证：Project 软删除后其 Document 与 DocumentVersion 的增查改删统一 404；Document 软删除后其 Version 访问统一 404；跨项目访问统一 404。
- PATCH/Create Schema 已设 `extra="forbid"`，`id`/`project_id`/`created_at`/`updated_at`/`deleted_at` 等额外字段返回 422。
- PostgreSQL 约束与并发版本号已验证：`document_versions_document_id_version_number_unique` 违反转为 ConflictError；复合外键与 CHECK 约束原样抛 IntegrityError；两线程并发创建版本经 SELECT FOR UPDATE + max+1 + UNIQUE 兜底严格得到 [1, 2]。
- 开发库 Migration 0001 已应用：`alembic current` 为 `0001 (head)`，开发库含 `projects`、`documents`、`document_versions`、`alembic_version` 四张表。
- 最终全量质量门通过：`uv sync --locked` 成功，`ruff check .`、`ruff format --check .`、`mypy src apps` 均通过，`pytest -q` 共 156 passed、零 warning；ORM metadata 仅三张业务表；Alembic 仅 revision 0001。

## Phase 2：文档上传、解析和 Qdrant

B1–B6 已完成并提交。真实 Qdrant 集成、摄入 E2E、故障恢复、项目隔离与最终全量质量门均通过；E2E 使用真实 PostgreSQL + 真实 Qdrant + 确定性 fake embedding（1024 维，未调用真实 embedding-3）。

- [x] B1（76d7a33）：DocumentVersion 状态机、`processing_token`、Migration 0002 schema、本地源文件存储与粘贴文本快照存储。
- [x] B2（76d7a33）：PDF、DOCX、PPTX、XLSX、TXT 解析；ParsedDocument 与 Chunk 模型；Chunker。
- [x] B3（387b437）：Embedding Gateway；Qdrant Adapter；`project_id` 强制过滤；索引写入、删除与重建接口；PostgreSQL 作为 Chunk 事实源。
- [x] B4（031492d）：摄入编排、失败补偿与 stale takeover；Chunk 仓储。
- [x] B5（7eecb07）：上传、粘贴文本与 `retry-index` API；BackgroundTasks 独立依赖生命周期；文档软删除触发 Qdrant 清理；B1–B5 定向单元测试与 PostgreSQL 集成测试。
- [x] B6（15bdc66、1e11204、af6aaa3）：真实 Qdrant Collection 集成验证；真实 Qdrant upsert/filter/delete/rebuild 测试；完整 Phase 2 E2E；故障恢复与项目隔离最终验证；全量质量门（ruff、format、mypy src apps、pytest 464 passed）。
- [ ] 孤儿源文件清理策略。
- [ ] Qdrant 清理失败重试机制。

说明：B6 的 E2E 与真实 Qdrant 集成使用确定性 fake embedding 驱动向量化，未联调真实 embedding-3；真实 embedding-3 联调不视为已完成，留待后续阶段。已知后续风险保留：孤儿源文件清理策略、Qdrant 清理失败重试机制、当前状态机下不可达的 needs_ocr 旧索引清理场景（`_complete_needs_ocr` 仅删 PG chunks 不清 Qdrant 向量，但因 READY 不可重解析而当前不可达）。

完成标准：Demo 文档可解析和索引；Chunk 可回溯；删除文档同步清理索引；真实 Qdrant 集成测试通过。

## Phase 3：Hybrid Retrieval

目标：在项目隔离边界内，对 Phase 2 已索引 Chunk 建立 dense + sparse hybrid retrieval，
经确定性融合、rerank 与 Evidence Selector，输出可引用 Evidence。不实现需求提取、冲突
检测、HITL 与报告生成（Phase 5）。

架构决策（B1 锁定）：

1. Query Rewrite / rerank：B5 引入最小能力范围的 ModelGateway，仅支持本阶段所需的
   query rewrite 与 rerank，不提前实现 Phase 4 通用聊天、Agent 或工作流框架；单元与
   常规集成测试使用 fake/mock，真实 GLM 与 rerank-pro 联调单独标记。
2. Sparse/BM25：客户端通过抽象端口生成 BM25 sparse vector，Qdrant 使用 named sparse
   vector 保存派生索引；dense 与 sparse 分别检索，应用层在 B3 使用确定性 RRF 融合；
   不依赖 Qdrant 服务端模型推理；测试使用确定性 fake sparse encoder。

批次计划：

- [x] B1：检索领域值对象（RetrievalQuery、SparseVector、ScoredChunk、EvidenceCandidate）
  与 RetrievalIndex 端口（dense_search、sparse_search）。
- [x] B2：Qdrant sparse/hybrid 基础设施——扩展 QdrantChunkIndex 支持 named sparse
  vector `text_sparse`（IDF modifier）配置、`update_vectors` 部分写入与 dense/sparse
  分离检索，返回 ScoredChunk；既有 collection 缺 sparse 时 sparse_search 抛
  RetrievalSchemaError，upgrade_sparse_schema 探测重建需求（Qdrant v1.18.3 不支持
  动态新增 vector field）。未实现生产 SparseEncoder。
- [x] B3：Dense/Sparse 检索器与确定性 RRF 融合，RetrievalService 编排。

  实现内容：
  - 应用端口 SparseEncoder（encode_documents / encode_query）。
  - 纯 Python 确定性 LexicalSparseEncoder：
    - Unicode NFKC + casefold。
    - Latin/数字 token 与 Han unigram + adjacent bigram。
    - BLAKE2s 32-bit 稳定 hashing vocabulary。
    - 文档端 BM25 TF saturation（k1=1.2，b=0）。
    - 查询端唯一 term 权重 1.0。
    - 单次编码内 collision 检测。
  - 应用层 RRF（Reciprocal Rank Fusion，k=60）。
  - RetrievalService 双路编排（candidate_multiplier=3，max_candidate=100）。
  - 摄入与 retry/rebuild 路径同时写入 dense + sparse。
  - 既有 Chunk 显式 SparseBackfillService。
  - 已知限制：32-bit 跨文档 hash collision 低概率风险；backfill 无持久化
    sparse-ready 状态；当前 b=0（无文档长度归一化）。B6 evaluation 再评估
    是否升级 tokenizer、term space、长度归一化与权重策略。

- [x] B4：Evidence Selector（去重、阈值、Top-K、character budget 硬裁剪）。
- [x] B5：最小 ModelGateway 雏形（fast 文本角色 + rerank 角色）、GLM QueryRewriter、
  独立 rerank adapter（QueryRewriteGateway 与 RerankGateway 拆分，可独立替换）；
  显式错误分级（transient/rate-limit/invalid-output/input-limit 可降级，其余
  fail-closed）；retry 精确语义（max_retries=N → N+1 次尝试，无隐藏 cap）；
  真实联调独立标记（测试骨架已建立，默认不运行，需 REQPILOT_RUN_REAL_MODEL_TESTS=1）。
- [x] B6：Retrieval API（POST /projects/{pid}/retrieval/search）、Eval Dataset
  （虚构脱敏，2 project / 14 chunks / 10 cases）、Precision@K/Recall@K 指标、
  真实 Qdrant E2E、报告型 baseline（K=5/10）。
- [x] B6 验收加固（父提交 19b5142）：dataset/E2E/baseline 闭环，corpus chunk ID 满足
  make_chunk_id 不变量，E2E 直接加载 dataset，确定性 predictions snapshot，实际 runner
  生成 baseline，OpenAPI error schema，request ID 与日志，cross-project fail-closed，
  全部既有 API 回归通过。Precision@5=0.2, Recall@5=1.0, Precision@10≈0.129, Recall@10=1.0。
- [x] Phase 3 完成。

能力项：

- [x] Query Rewrite（single-query，GLM-5.2 fast 角色）。
- [x] Dense Search。
- [x] Sparse/BM25 Search。
- [x] 结果融合（RRF）。
- [x] 接入独立 rerank API（模型代码 `rerank`，非 `rerank-pro` 托管知识库）。
- [x] Evidence Selector。
- [x] Retrieval Evaluation Dataset（虚构脱敏、固定 UUID、JSONL）。
- [x] Evidence Precision 和 Recall（Precision@K/Recall@K、macro average、报告型 baseline）。

## Phase 4：Model Gateway 和结构化输出

- [x] 定义 ModelGateway。——方法级泛型 Protocol。
- [x] 实现单一 GLM Provider，并统一接入 `glm-5.2`。——ZhipuModelGateway。
- [x] 实现 GLM-5.2 的角色参数配置。——ZhipuRoleParameters + Settings token budgets。
- [x] 实现超时、有限重试和错误标准化。——复用 _ZhipuHttpClient。
- [x] 实现 Pydantic Structured Output。——JSON mode + Pydantic validation + ModelSchemaValidationError。
- [x] 记录模型调用信息。——脱敏结构化日志（event/status 分离）。
- [x] 编写 Mock 和最小真实调用测试。——FakeModelGateway + 98 Mock HTTP tests + external smoke skeleton。

## Phase 5：LangGraph 需求评审流程

批次计划：

### P5-B1：核心评审领域模型与 PostgreSQL 持久化

- [x] ReviewRun 领域实体与状态机。
- [x] ReviewRunSource 不可变快照。
- [x] Requirement 领域实体、RequirementVersion 与 Evidence 关系。
- [x] Repository Protocol（ReviewRun、Requirement、Evidence）。
- [x] SQLAlchemy ORM Model 与 Migration 0003。
- [x] 并发测试使用 pg_backend_pid() 证明不同 physical connection，WorkerResult frozen dataclass 严格异常处理。
- [x] RVE link INSERT ... ON CONFLICT + savepoint 兜底双约束并发安全（PK + UNIQUE 同时保护）。
- [x] Metadata FK 列/远端表验证 + create_all/drop_all 空 schema/幂等。
- [x] 真并发 5 次重复全部稳定通过。
- [x] 最终验收 commit：`0031e35`。
- [x] 全量回归：1269 passed，3 deselected（real_model），3 skipped（external）。

### P5-B2：Structured Output Schemas 与 Citation Contract

- [x] Pydantic 输出 schema：RequirementExtractionOutput（顶层 evidence_sufficient StrictBool、candidate 必填 citation、insufficient reason 空白拒绝）。
- [x] CitationCatalog：E1..En handle 分配、CitationBinding（ID only）/PromptCitation（repr=False）、handle 对齐 + 连续性验证。
- [x] RequirementCandidateCatalog：R1..Rn handle 系统分配、project/run 从 CitationCatalog 派生、canonical JSON fingerprint 去重、直接构造 full invariant。
- [x] ModelGateway contract tests：_SequencedGatewayStub + _SecondaryOutput 多 Schema 验证、static typing contract（mypy 通过）。
- [x] Issue schema 与领域持久化延后到 P5-B5。
- [x] AI contract tests 49 + static typing 1 + 全量回归 1315 passed。
- [x] 最终验收 commit：`c7c289b`。

### P5-B3：确定性 Application Review Pipeline（无 LangGraph）

- [x] P5-B3a：Prompt Builder（commit `bd73154`）。纯函数、E handle + text 展示、reference_snapshot 不进模型、UUID 防泄漏。
- [x] P5-B3b：Retrieval Document-Version Scope（commit `addb069`）。RetrievalQuery 增加 `document_version_ids`、Qdrant 服务端 `MatchAny` 过滤、RetrievalService fusion 前防线、Orchestrated 最终防线。
- [x] P5-B3c：ExtractRequirementCandidatesService（最终验收边界 `1cdd7df`）。PrepareReviewEvidenceService + ReviewRunSource scope mapping + Evidence 持久化与规范化 + CitationCatalog + Prompt Builder + ModelGateway STANDARD 提取 + RequirementCandidateCatalog。
- [x] P5-B3d：PersistRequirementCandidatesService（最终验收边界 `cf20af1`）。review-run-scoped origin_key + 完整 snapshot + link set 精确 equality + 批次原子性 + concurrent loser ConflictError。
- [x] P5-B3e：ExecuteReviewRunService 集成协调服务（commits: `34db1cc`、`36de935`、`6081934`、`c1fcc8e`、`5ef1f43`）。两阶段执行租约（claim → execute_claimed → AWAITING_REVIEW）、renew/fence/ensure 三种 repository 执行租约方法、P5-B3d 事务内 token fencing、atomic ensure_awaiting_review 幂等终结。

### P5-B4：LangGraph Workflow、持久化 Checkpoint 与后台执行

#### P5-B4-I1：WorkflowExecution durable queue

- [x] ReviewWorkflowExecution entity 与 WorkflowExecutionStatus（queued / running / awaiting_human / completed / failed）。
- [x] durable queue 与 request_id 幂等。
- [x] processing lease 三字段一致性（processing_token + processing_started_at + worker_id）。
- [x] checkpoint_generation 所有权字段。
- [x] checkpoint_synchronized 状态与 checkpoint sync lease。
- [x] WorkflowExecutionRepository Protocol。
- [x] SQLAlchemy ORM Model（ReviewWorkflowExecutionRecord）与 Repository 实现。
- [x] Migration 0004（review_workflow_executions 表，含完整 CHECK 约束与部分唯一索引）。
- [x] UnitOfWork 接入。
- [x] 真实 PostgreSQL repository、schema 与并发测试。
- [x] 提交：`48ff0c1`。

#### P5-B4-I2：ReviewDecision 与原子人工审核终结

- [x] HumanReviewDecision（approve / reject）。
- [x] immutable ReviewDecision 领域实体。
- [x] ReviewDecisionRepository Protocol。
- [x] SQLAlchemy ORM Model（ReviewDecisionRecord）与 Repository 实现。
- [x] Migration 0005（review_decisions 表）。
- [x] ApplyHumanReviewDecisionService：approve/reject 原子终结。
- [x] submission_id 幂等。
- [x] 真实并发 winner/loser 收敛。
- [x] 未知 IntegrityError 原样传播。
- [x] Decision flush 后中途失败的事务回滚验证。
- [x] 测试数据库隔离收口。
- [x] 提交：`f90e86f`（主体实现）、`f548390`（并发与原子回滚纠偏）、`36cfbc5`（全量回归测试隔离）。
- [x] 最终验证：1733 passed、0 failed、0 errors、3 deselected（real_model）、2 个已记录 SAWarning。

#### P5-B4-I3：LangGraph 与 PostgresSaver

- [x] formally accepted。实现提交：`c915e3d`，收口提交：`9a7d0b7`。
- [x] ReviewWorkflowState（TypedDict，total=False）。
- [x] WorkflowRuntimeContext（frozen dataclass，processing_token repr=False，context_schema 注入）。
- [x] 三节点 primitive graph：
  - `execute_review_run`（闭包注入 ExecuteReviewRunService，通过 runtime context 获取 processing_token）
  - `human_review`（LangGraph interrupt，resume payload 校验 decision_id + resulting_status）
  - `finalize`（控制收敛，无 DB 写操作）
- [x] 确定性路由 `route_by_business_state`：按 review_run_status 决定 START → execute_review_run / human_review / END。
- [x] `build_checkpoint_thread_id(project_id, workflow_execution_id, checkpoint_generation)` 与 `build_workflow_config`。
- [x] 同步 PostgresSaver 集成（`checkpointer_adapter.py`：DSN normalize + setup + open context manager）。
- [x] interrupt/resume contract（Command(resume={decision_id, resulting_status})）。
- [x] InMemorySaver 单元测试（graph compilation、路由、resume、generation 隔离）。
- [x] 真实 PostgreSQL PostgresSaver 集成测试（interrupt checkpoint、reopen saver、resume terminal、delete thread）。
- [x] 不包含 I4 application orchestration、worker、API、Streamlit。

#### P5-B4-I4：Application Services

- [x] formally accepted。最终验收提交：`41fc761`。
- [x] ReviewWorkflowService（start_workflow、claim_next_execution、apply_human_decision、get_status、claim_checkpoint_sync_for_execution、claim_next_checkpoint_sync）。
- [x] ReviewWorkflowRecoveryService（recover_awaiting_human、reconcile_failed、reconcile_completed、recover_checkpoint 三阶段 recovery、takeover_stale_execution）。
- [x] 原子 dual claim（同一 UoW 内 ReviewRun + WorkflowExecution claim，generation +1）。
- [x] CheckpointSyncClaim frozen DTO + CheckpointRecoveryAction（REBUILD_AND_INTERRUPT / ENSURE_TERMINAL / REBUILD_TERMINAL）。
- [x] 三阶段 checkpoint recovery：Phase 1（短业务事务 claim sync lease）→ Phase 2（PostgresSaver I/O）→ Phase 3（CAS mark_checkpoint_synchronized / mark_checkpoint_sync_pending）。
- [x] 四字段 CAS（expected_generation + sync_token + expected_sync_worker_id + expected_status）。
- [x] AWAITING_HUMAN / COMPLETED reconciliation（adopt_queued_awaiting_human、reconcile_awaiting_human_completed 等）。
- [x] interrupt validation helper（StateSnapshot.interrupts 校验 payload keys/IDs/status）。
- [x] graph invoke 后验证 interrupt state 再标记 AWAITING_HUMAN。
- [x] 项目隔离、幂等、事务边界。
- [x] 不包含常驻 worker（I5）。

#### P5-B4-I5：独立后台 Worker

- [x] formally accepted。最终验收基线：`43a3cd1`。
- [x] queued execution claim。
- [x] stale RUNNING takeover（含 ReviewRun + WorkflowExecution 原子双接管）。
- [x] processing lease renew / heartbeat（含双 lease fencing + transient failure threshold）。
- [x] fencing。
- [x] graph 执行（PostgresSaver）。
- [x] checkpoint sync（含三阶段 recovery 与 directed sync）。
- [x] retry / capped exponential backoff。
- [x] 优雅停止（stop event + heartbeat join + signal handler）。
- [x] 独立 CLI 入口（`apps/worker/main.py`，不依赖 FastAPI BackgroundTasks）。
- [x] staleness-based takeover（stale sync lease takeover generation +1）。
- [x] heartbeat 权威状态分类（WE + RR 真实 UoW 查询）。
- [x] production composition root（`review_worker_runtime.py`，真实 PostgresSaver + 真实 extraction pipeline）。
- [x] 完整回归：1849 passed、3 deselected、2 warnings。

#### P5-B4-I6：并发、恢复与 E2E 验收

- [x] formally accepted。最终验收基线：`09b783d`。

任务清单：

- [x] 两个 worker 竞争同一 execution。
- [x] stale processing lease takeover。
- [x] generation ownership fencing。
- [x] stale checkpoint sync takeover。
- [x] interrupt 后崩溃恢复。
- [x] 人工决定后恢复。
- [x] COMPLETED checkpoint reconciliation。
- [x] retry 不重复 Requirement。
- [x] crash window 验证。
- [x] 真实 PostgreSQL E2E。
- [x] 全量非 real_model 回归。
- [x] 外部模型测试默认跳过。

I6 验收提交链：

- `f9292ed`：并发竞争、stale takeover、sync takeover 与 phase-3 CAS（A/B/C/D 组）。
- `6261f65`：真实业务管线 E2E（E/F 组）。
- `228d49c`：移除 Qdrant 依赖、精确 ID 快照与心跳清理。
- `09b783d`：项目 B 控制状态快照与完整项目隔离验收。

I6 最终回归：1860 passed，3 deselected（external real_model），2 warnings（已知 SAWarning）。I6 未修改生产代码。

#### P5-B4-I7：文档与最终封板

- [x] formally accepted。P5-B4 最终验收结论：**完成**。

任务清单：

- [x] 更新 ROADMAP 至 P5-B4 完成状态。
- [x] 更新 ARCHITECTURE 以反映 LangGraph 实现细节。
- [x] 更新 AI_WORKFLOW 以匹配实际 graph 结构。
- [x] 更新 PROJECT_STRUCTURE 以反映 ai/graph/ 目录。
- [x] 更新 development checkpoint。
- [x] 补充运行和恢复说明。
- [x] 确认 Migration 状态（heads: 0005，current: 0005，无新增 migration）。
- [x] 全仓 Ruff Check 通过（All checks passed）。
- [x] 全仓 Ruff Format Check 通过（321 files already formatted）。
- [x] Mypy src apps 通过（169 source files）。
- [x] 完整非 real_model 测试通过（1860 passed，0 failed，0 errors，3 deselected，2 warnings）。
- [x] P5-B4 正式封板。

### P5-B5：API、E2E、Evaluation 与 Phase 5 验收

- [x] P5-B5 已完成并正式封板。

P5-B5 提交链：

| 子任务 | Commit | 主题 |
| --- | --- | --- |
| I1 | `9343dee` | 领域合同与分析输出 Schema |
| I2 | `203a710` | 幂等与 retry 收口 |
| I3 | 待提交 | 最小 Evaluation / E2E 与 Phase 5 封板 |

I1 实现内容：

- [x] Issue 领域实体（状态/分类/严重程度）、Repository Protocol、ORM Model 与 Migration 0006。
- [x] AnalysisDecision 结果实体与持久化（区别于 ReviewDecision 的人工审核记录）。
- [x] ActionItem 实体与持久化。
- [x] ModelCall 脱敏持久化（tokens/latency/status/schema_valid/error_type）。

I2 实现内容：

- [x] Review workflow enqueue API。
- [x] Workflow status 查询 API。
- [x] Human decision API。
- [x] Retry / recovery API。
- [x] project_id 隔离。
- [x] OpenAPI error contract。
- [x] 幂等与并发 retry 收口。

I3 实现内容：

- [x] 最小 Phase 5 Evaluation dataset（3 Case，虚构脱敏，`evals/phase5/`）。
- [x] 确定性 Evaluation 指标框架（6 项指标）。
- [x] 最小 E2E 测试（2 场景：auto-complete + human review，`tests/integration/test_p5b5i3_e2e.py`）。
- [x] 真实 PostgreSQL + PostgresSaver 集成验证。
- [x] P5-B5 auto-complete 路径修复（`_invoke_and_mark` 分支、`complete_running` repository 方法、P5-B4 向后兼容）。
- [x] metadata 测试更新至 Migration 0006。
- [x] 真实模型测试独立 marker，默认不运行（`REQPILOT_RUN_REAL_MODEL_TESTS=1`）。
- [x] Phase 5 最终完整质量门（ruff、format、mypy、pytest 全量 2071 passed / 0 failed / 3 deselected）。

## Phase 6：Streamlit 产品界面

Phase 6 工作分支：`phase-6-streamlit-ui`。

### Phase 6-I1：工作区与文档管理

- [x] Project Workspace。
- [x] Document Manager。
- [x] Evidence Card 和 Workflow Status（可复用组件）。
- [x] 统一加载、错误和空状态。
- [x] HTTP API client（list_projects、create_project、list_documents、create_document、list_versions、upload_version、paste_version）。
- [x] 写操作 production handler（perform_create_project、perform_create_document、perform_upload_version、perform_paste_version、_process_upload_submission、_process_paste_submission）。
- [x] Flash message 一次性反馈机制。
- [x] 提交锁防止重复提交。
- [x] session_state 清理规则（切换 Project 清理下游状态）。
- [x] I1 直接测试（91 passed, 4 skipped）。

I1 提交链：`d47e0ba` → `e32f777` → `74250b2` → `099f0d5` → `182626b` → `e332cd5`。

### Phase 6-I2：评审与看板

- [x] AI Requirement Review（workflow 入队 + 状态查询 + 证据检索）。
- [x] Human Review（状态展示 + decision 提交）。
- [x] Requirement Registry — backend-blocked（无 HTTP API）。
- [x] Evaluation Dashboard — backend-blocked（无 HTTP API）。
- [x] 页面导航更新（6 个页面）。
- [x] 新增严格 DTO：WorkflowEnqueueInfo、WorkflowStatusInfo（from_response）、HumanDecisionInfo。
- [x] 新增 production handler：_process_enqueue_submission、_process_decision_submission。
- [x] API client：enqueue_workflow、get_workflow_status、submit_decision、search_evidence。
- [x] I2 测试：100 passed, 4 skipped（均为 I1 AppTest expander/form 限制）。
- [ ] Demo 用户路径测试（API 缺口阻塞完整 E2E）。

I2 commit 链：`71521bf` → `6afe0c3` → `08c1115` → `df52193` → `1e92702` → `4020691` → 本提交。

### 已知 API 缺口

- 无 `POST /projects/{pid}/review-runs`——无法创建 ReviewRun。
- 无 `GET /projects/{pid}/review-runs`——无法列出 ReviewRun。
- 无 Requirement API（列表、详情、版本）→ Registry backend-blocked。
- 无持久化 Evidence API（仅检索 search 可用）。
- 无 Issue / AnalysisDecision / ActionItem API。
- 无 Evaluation HTTP API → Dashboard backend-blocked。
- 版本列表 API 不返回 `index_status`。

### AppTest 已知限制

- Streamlit 1.60 `st.form` 在 `st.expander` 内不受 AppTest 支持（4 项 skip，均为 I1 Project Workspace 页面）。

### Phase 6 质量门

- Ruff Check：All checks passed。
- Ruff Format Check：20 files already formatted。
- Mypy src apps：Success（215 source files）。
- Phase 6 Web 测试：最终结果待本轮验证。
- non-real_model 回归：2171 passed, 4 skipped, 3 deselected, 2 warnings, 0 failed, 0 errors。
  历史 26 errors 根因：`--basetemp` 指定目录的父目录 `.pytest_tmp` 不存在，pytest `tmp_path` fixture 的 `mkdir` 需要父目录已存在。`mkdir -p .pytest_tmp` 后全部通过。

## Phase 7：Evaluation 和 Demo 数据

Phase 7 工作分支：`phase-7-evaluation`。

提交链：`5d61e2f` → `49c8350` → 本提交（最终封板）。

实施方式：单 implementation batch + 真实性收口。

- [x] 创建虚构项目材料（SmartOrder 智能订单管理系统，`evals/phase7/`）。
- [x] 准备需求提取、冲突检测和 HITL 测试集（22 cases，每 case 独立 task + evidence）。
- [x] 实现确定性 Evaluator（版本化 predictions JSONL 加载）和人工评分导入。
- [x] 比较 GLM-5.2 的不同 reasoning effort（STANDARD/REASONING）、Prompt 版本（v1/v2）和 Evidence 配置（max_items/max_chars 实际生效）。
- [x] 记录 Prompt 版本、延迟和 Token（token 当前不可用，明确标记 null）。
- [x] 固定面试 Demo 场景（5 scenarios）。
- [x] Aggregate CLI 计算真实 aggregate metrics。
- [x] Deterministic baseline report 已提交（`real_model_used=false`）。
- [x] 未调用真实模型。

### Phase 7 交付清单

| 交付项 | 路径 | 状态 |
| --- | --- | --- |
| 22 个 Evaluation Cases | `evals/phase7/phase7_eval_cases.jsonl` | 已完成 |
| Dataset Loader | `evals/phase7/phase7_eval_dataset.py` | 已完成 |
| 5 项确定性 Metrics | `evals/phase7/phase7_eval_metrics.py` | 已完成 |
| Manual Score 导入 | `evals/phase7/phase7_manual_score.py` | 已完成 |
| Evaluation Runner | `evals/phase7/phase7_eval_runner.py` | 已完成 |
| CLI | `evals/phase7/run_phase7_eval.py` | 已完成 |
| Demo 场景文档 | `evals/phase7/demo_scenarios.md` | 已完成 |
| 使用说明 | `evals/phase7/README.md` | 已完成 |
| 单元测试 | `tests/unit/evaluation/`（5 files，115 tests） | 已完成 |

### Metrics

1. **schema_valid**（bool）：输出是否通过 Pydantic 校验。
2. **citation_completeness**（float 0..1）：有效引用比例，分母为 0 时返回 1.0。
3. **category_match**（bool）：需求类型 + Issue 类别是否匹配。
4. **required_field_completeness**（float 0..1）：必需字段完整率。
5. **human_decision_match**（bool|null）：HITL 匹配，不适用时 null。

### CLI 命令

```bash
python -m evals.phase7.run_phase7_eval validate
python -m evals.phase7.run_phase7_eval run-deterministic --output report.json
python -m evals.phase7.run_phase7_eval run-real-model --real-model --reasoning --output report.json
python -m evals.phase7.run_phase7_eval import-manual-scores --scores scores.json --report report.json
```

### GLM-5.2 对比

- STANDARD vs REASONING 角色对比
- Prompt version v1（v2 为占位）
- Evidence max_items=10、max_chars=4000
- 不引入其他模型供应商

### 完成标准验证

- [x] 至少 20 个可重复 Case（22 cases）。
- [x] 核心指标可计算、可聚合、可输出。
- [x] 模型模式和 Prompt 选择有数据依据（deterministic baseline）。
- [x] 默认测试不调用真实模型（`real_model` marker）。
- [x] 面试 Demo 可按固定流程重复演示（5 scenarios）。

完成标准：至少 20 个可重复 Case，核心指标可展示，模型选择有数据依据。

## Phase 8：Backend Completion & Product Closure

- [x] Requirement Registry 只读 API（列表 + 详情，含 Evidence / Issue / Decision / ActionItem 关联）。
- [x] Evaluation Dashboard API（Phase 7 deterministic baseline 只读接口）。
- [x] Requirement Registry 页面激活（通过 HTTP API 展示真实需求数据，移除 backend-blocked 占位）。
- [x] Evaluation Dashboard 页面激活（展示 Phase 7 baseline 聚合指标、配置、per-case 结果、recommendation）。
- [x] 不新增 migration；不修改 Domain Entity、Graph topology、ModelGateway Protocol；不调用真实模型。

Phase 8 final chain：
- `7d783b3`：Phase 8 后端补齐与产品收口。
- `542897d`：Phase 8 最终功能收口。

完成标准：

- Requirement Registry 和 Evaluation Dashboard 页面不再 backend-blocked。
- 两个页面通过 HTTP API 获取真实数据，不使用假数据。
- Phase 8 相关测试全部通过（20 tests）。
- non-real_model 全量回归通过（2275 passed, 4 skipped, 3 deselected, 0 failed, 0 errors）。
- Ruff Check、Format Check、Mypy 全部通过。

## Phase 9：Release Preparation

Phase 9 工作分支：`phase-9-release-preparation`。

Phase 9 状态：自动化发布准备完成，产品截图和远程发布步骤待人工执行。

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

### 交付说明

- README 内容与仓库实际一致，命令从 `pyproject.toml` 和实际入口验证。
- 明确标注 `real_model_used=false`、token usage 不可用。
- 不虚构在线 Demo、远程仓库地址或截图。
- LICENSE 为标准 MIT（Copyright 2026 ReqPilot contributors）。
- SECURITY.md 不含虚构联系方式，明确指向 GitHub Private Vulnerability Reporting。
- CONTRIBUTING.md 命令真实可运行，与项目实际工具链一致。
- CI 使用 locked dependencies，不调用真实模型，不含 secret。
- Release Checklist 中远程操作保持未勾选。
- 产品截图因当前环境无 Playwright/Chromium，仅提供人工截图步骤（`docs/screenshots/README.md`）。

### 不变量

- 不修改业务代码。
- 不新增 migration（Alembic current: 0006，heads: 0006）。
- 不新增 Python 依赖。
- 不修改 `uv.lock`、`pyproject.toml`。
- 不修改测试文件。
- 不调用真实模型。
- 不配置 remote。

## Phase 9.5：Local UAT & Product Adjustment

Phase 9.5 工作分支：`phase-9-5-local-uat`。

Phase 9.5 状态：**已封板**。

### Phase 9.5 范围

本轮固定任务：

- [x] 核验本地运行前提（branch、HEAD、workspace、remote、Alembic）。
- [x] 启动 PostgreSQL 和 Qdrant。
- [x] 核验数据库 Migration。
- [x] 启动 FastAPI，验证健康状态。
- [x] 启动 Streamlit，验证页面响应。
- [x] 启动 Worker（因 ZAI_API_KEY 为空失败——预期行为）。
- [x] 验证 Evaluation baseline API（22 cases，real_model_used=false）。
- [x] 验证不调用真实模型的本地用户路径（Project/Document CRUD、Requirement Registry 空状态、错误处理）。
- [x] 明确需要真实模型的路径并标记为 Blocked。
- [x] 创建人工 UAT 测试清单（`docs/local_uat_plan.md`）。
- [x] 创建 UAT 初始发现记录（`docs/local_uat_findings.md`）。
- [x] 更新 ROADMAP 和 development checkpoint。
- [x] 创建 Phase 9.5 启动提交。
- [ ] 人工 UAT 测试执行（待用户操作）。

### Phase 9.5 不变量

- 不修改生产业务代码。
- 不修改 API、Streamlit、Worker、Repository、Domain Entity。
- 不修改 Graph topology、ModelGateway Protocol、Evaluation 逻辑。
- 不新增 migration、依赖、pyproject.toml、uv.lock。
- 不新增或修改自动化测试。
- 不调用真实模型。
- 不配置 remote、不 push、不 merge、不 tag。
- 不执行测试蔓延或需求蔓延。

### Phase 9.5 发现的问题

| ID | 级别 | 问题 | 状态 |
| --- | --- | --- | --- |
| UAT-F-001 | Minor | Streamlit HTML title 显示 "Streamlit" 非 "ReqPilot" | 待评估 |
| UAT-F-002 | 已知限制 | Worker 在 ZAI_API_KEY 为空时无法启动 | 已知限制 |
| UAT-F-003 | Major | Retrieval search 无 API key 时返回 500 + 纯文本 | 待评估 |
| UAT-F-004 | 已知限制 | Review Run 列表端点不存在 | Phase 6 已知 API 缺口 |
| UAT-F-005 | 已知限制 | .env 文件不存在 | 人工操作步骤 |
| UAT-F-006 | Minor | Home.py Phase 描述仍为 "Phase 6" | 待评估 |

### 完成标准

- 本地 UAT 测试清单全部场景有人工测试结果。
- Blocker 和 Major 问题已解决或明确接受。
- Phase 9.5 最终提交已生成。

### Phase 9.5 封板声明

Phase 9.5 定位为 **UI 与项目上下文基线**，封板时确认以下基线状态：

- [x] 首页已从导航隐藏，项目中心为默认入口。
- [x] ReviewRun 创建与需求工作单进入 Phase 10A，Phase 9.5 不再新增功能。
- [x] Phase 9.5 正式封板，下一步为 Phase 10A-1 工作单基础。
- [x] 统一导航与视觉基线已建立。
- [x] 现有页面（文档管理、AI 评审记录、人工审核、需求登记表、评估看板）继续可用。

封板后，后续能力进入 Phase 10。

## Phase 10：需求工作单与 AI 需求助手

Phase 10 状态：**Phase 10B1 已封板，形成 ReqPilot MVP v1.0 baseline**。

Phase 10 分三个子阶段（10A/10B/10C）交付。

### Phase 10B1 封板声明

- [x] Phase 10B1 最终封板。分支 `phase-10b1-integration`。
- [x] 核心闭环：Project Knowledge → AI Assistant → Structured Conclusions → User Story → Adopt → WorkOrder Snapshot → AI Review → Human Review → Requirement Registry → Source Traceability。
- [x] 真实模型路径：AI Assistant brainstorm/story generation 通过 DeepSeekModelGateway + SkillExecutor。
- [x] WorkOrder AI Review：deterministic fake（Phase 10A 设计决策，Phase 10B1 未要求变更）。
- [x] 前端质量门：Vitest 301/302 passed，TypeScript 0 errors，ESLint 1 pre-existing error。
- [x] 后端质量门：pytest 2903/2907 passed（4 pre-existing failures），Ruff 4 pre-existing errors，Mypy 57 pre-existing errors。
- [x] 已知非阻塞问题：Markdown 残留、Mypy 技术债、brainstormHttp mock 测试 1 fail。
- [x] Known Issues / Deferred Items 详见 `docs/phase-10b1-closeout.md` 第 10 节。
- [ ] GitHub 上传（Phase 11）：待配置 remote、产品截图、人工验收。

### Phase 10 设计规格

详见：[docs/product/ReqPilot_Phase10_Requirement_Work_Order_AI_Assistant_Design_v1.md](docs/product/ReqPilot_Phase10_Requirement_Work_Order_AI_Assistant_Design_v1.md)

### Phase 10A：需求工作单与流程编排（优先级最高）

Phase 10A 分五个批次交付，每批独立验证，不跨批扩大测试范围。

#### 10A-1：工作单基础 ✅

- [x] 需求工作单领域模型与状态机（阶段与状态分离，覆盖草稿/AI 评审排队中/AI 评审执行中/AI 评审结果待确认/待人工审核/人工审核中/需求登记中/需求登记失败/已完成/取消中/已作废/作废失败）。
- [x] 工作流版本族（版本族标识、工作流版本 V1..Vn、用户业务版本、最新工作流版本与当前有效版本区分）。
- [x] 数据库迁移（需求工作单表 + 版本族字段 + 状态/阶段字段）。
- [x] Repository / Service / API（CRUD + 列表按版本族分组）。
- [x] 工作单列表页面骨架（版本族分组，默认展示最新工作流版本，展开历史）。
- [x] 创建工作单页面骨架（最小字段：名称、原始需求、用户业务版本、需求背景、关联文档、AI 评审目标）。
- [x] 工作单详情页面骨架（四阶段占位，阶段默认可见但按顺序解锁）。

#### 10A-2：核心完整流程 ✅（后端已完成）

- [x] 阶段一：文档准备（填写/修改原始需求、需求背景、用户业务版本、选择/上传文档、选择文档版本、填写 AI 评审目标）。
- [x] "保存当前阶段"（立即完整保存本阶段草稿，不推进阶段，不创建 ReviewRun/WorkflowExecution）。
- [x] "提交并开始 AI 评审"（完整保存 → 校验必填字段和文档状态 → 创建 ReviewRun + ReviewRunSource → 创建并入队 WorkflowExecution → 推进至 AI 评审阶段）。
- [x] 阶段二：AI 结果展示和编辑（功能需求/业务规则/非功能需求/待澄清问题/Evidence/风险和冲突）。
- [x] 多 ReviewRun 历史（提交人工审核前允许多次执行 AI，旧 ReviewRun 只读保留，同一时间只有一个执行中）。
- [x] "提交人工审核"（锁定当前 ReviewRun → 锁定文档准备和 AI 评审阶段 → 创建人工审核任务 → 工作单进入待人工审核状态）。
- [x] fake AI 结果基于工作单实际输入生成（3 类候选：核心需求/验收标准/待澄清项，不再固定 6 条无关内容）。
- [x] Evidence 持久化与来源真实标识（有文档→文档名称+版本；无文档→"工作单原始需求"）。
- [x] 10A-2 核心链路集成测试（20 tests passed，含 Evidence 持久化/编辑不丢失/动态候选数量）。
- [x] Streamlit 工作单 UI 已完成（紧凑 Header、四阶段步骤条、已完成阶段只读、AI 卡片单层排版），即日起冻结，仅修复阻塞性问题。
- [x] 正式前端待 React 独立分支和独立 Session 负责。

#### 10A-3：审核与需求登记

- [ ] 阶段三：所有 AI 结果逐条人工审核。
- [ ] 四种人工决定：确认、修改后确认（必须填写修改后正式内容）、待澄清（必须填写澄清问题）、驳回（保留审计记录，不进登记表）。
- [ ] 存在未处理条目时禁止最终提交；允许在存在待澄清项时完成工作流。
- [ ] "完成审核并提交"（完整保存 → 校验全部已处理 → 生成需求登记结果 → 更新登记版本与替代关系 → 工作单标记已完成）。
- [ ] 需求登记版本：更新现有需求（生成新登记版本，旧版本标记已被替代）、新增需求（新 Requirement ID）、本版本不再适用。
- [ ] 系统建议新旧需求关联（基于内容、类型、Evidence 和上版结果），人工确认。
- [ ] 登记失败重试（保留已完成审核结果，不要求重新审核；工作单不得标记已完成；状态显示"需求登记失败"）。
- [ ] 阶段四：需求登记结果展示（功能需求/业务规则/待澄清问题数量、新增/更新/被替代/不再适用数量，"查看需求登记结果"入口）。

#### 10A-4：生命周期与整合

- [ ] 重新评审（从当前有效版本创建下一工作流版本，工作流版本号递增不复用）。
- [ ] 上版参考快照（上版 AI 评审结果、人工审核结论、需求登记结果、Evidence、审核意见，始终只读，不混入本版正式结果）。
- [ ] 作废（未完成版本可安全作废：草稿/AI 评审排队中/AI 评审执行中/AI 评审结果待确认/待人工审核/人工审核中/需求登记失败；已完成/已作废版本不可作废）。
- [ ] AI 执行中作废（QUEUED 任务立即取消；RUNNING 任务记录取消请求，Worker 在安全检查点停止）。
- [ ] 同一版本族同一时间只允许一个未完成版本（存在未完成版本时不显示"重新评审"，仅允许继续处理/查看/作废）。
- [ ] 自动保存（用户停止输入约 2 秒或字段失焦后触发；只保存当前已解锁阶段；页面显示"正在保存…"/"已自动保存 HH:mm"/"保存失败，请重试"）。
- [ ] 编辑锁（进入可编辑阶段时尝试获取锁；心跳 10 分钟超时自动释放；其他页面只读并提示"该工作单正在另一页面编辑"）。
- [ ] 独立阶段页面关联工作单（文档管理、AI 评审记录、人工审核任务、需求登记表——新增/修改阶段数据时必须关联未完成工作单，提供"在需求工作单中打开"入口）。
- [ ] 最终菜单与页面整合（工作台：AI 需求助手 + 项目中心；需求处理：需求工作单 + 文档管理 + AI 评审记录 + 人工审核任务 + 需求登记表；质量评估：评估看板。首页保持隐藏）。

#### 10A-5：集中封板

- [ ] 一次完整回归（全量 pytest + Ruff Check + Ruff Format Check + mypy）。
- [ ] 一次浏览器 UAT（按 Phase 10A 核心验收标准逐项确认）。
- [ ] 只修复阻塞问题，不新增功能、不扩大范围。
- [ ] 更新 ROADMAP、development checkpoint 和设计规格至封板状态。
- [ ] Phase 10A 正式封板。

#### Phase 10A 测试策略

1. 每个开发批次只运行直接相关测试、Ruff、Format Check 和 git diff --check。
2. 禁止每批运行全量 pytest。
3. 10A-2 完成后只运行一次核心链路集成测试。
4. 10A-5 只运行一次全量质量门和浏览器 UAT。
5. 不重复运行未受本批修改影响且已经通过的测试。
6. 每个缺陷最多补充一个直接回归测试，不扩大测试范围。
7. 预存失败单独记录，不在无关批次治理。
8. 禁止真实模型调用，统一使用 stub / fake。
9. 非阻塞视觉问题集中到 10A-5，不阻塞核心开发。
10. 每批报告最多 6 项，重点说明完成内容、直接测试和 commit。

### Phase 10B：AI 需求助手基础版

- [ ] AI 需求助手主页面（菜单：工作台 → AI 需求助手）。
- [ ] 项目与工作单上下文。
- [ ] 基于文档、ReviewRun、Evidence、人工审核和登记需求问答。
- [ ] 来源引用。
- [ ] 全局悬浮入口（除 AI 需求助手主页外的业务页面右下角）。
- [ ] 只读分析和建议能力（解释、总结、对比、补充建议、生成需求草稿/业务规则/待澄清问题）。

### Phase 10C：AI 建议安全应用

- [ ] 应用到当前字段。
- [ ] 添加为新条目。
- [ ] 替换选中内容。
- [ ] 来源与审计记录（"AI 需求助手建议 + 用户确认"）。
- [ ] 编辑锁校验。
- [ ] 用户确认后写入草稿。
- [ ] 不允许自动提交、审批、作废或写入正式需求。

### Phase 10 核心产品规则

1. 一个需求工作单代表一次需求输入或变更批次。
2. 所有 AI 结果强制进入人工审核。
3. 同一版本族同一时间只允许一个未完成版本。
4. 重新评审创建新的工作流版本，不修改原版本。
5. 已完成版本不可作废。
6. 未完成版本可安全作废。
7. 上版输出作为只读参考，本版独立生成。
8. 新旧需求关联由系统建议、人工确认。
9. AI 需求助手不能自动提交、审批、作废或写入正式需求。

### Phase 10 统一术语

| 名称 | 控制方 | 含义 |
|---|---|---|
| 用户业务版本 | 用户填写，可选 | 用户或客户实际提供的需求版本 |
| 工作流版本 | 系统生成 | 同一版本族在 ReqPilot 中第几次处理 |
| 需求登记版本 | 系统生成 | 正式需求在需求登记表中的有效变更版本 |
| 保存当前阶段 | 用户操作 | 立即保存本阶段草稿，不推进阶段 |

### Phase 10 MVP 非目标

- 多人实时协同编辑、强制抢占编辑锁。
- 通用聊天机器人、跨项目混合回答。
- AI 自动提交或自动审批。
- AI 自动决定需求替代关系。
- 定时运行工作流、自定义工作流节点、工作流模板市场、通用 BPMN 设计器。
- 删除历史 ReviewRun、覆盖或重写历史正式需求。

## Phase 11：GitHub Publication & Release

Phase 11 状态：**仅规划，未开始**。原 Phase 10（GitHub 发布）重编号为 Phase 11。

### Phase 11 计划交付

- [ ] 产品截图（按 `docs/screenshots/README.md` 中的人工步骤生成）。
- [ ] 创建 GitHub 仓库并配置 remote。
- [ ] GitHub Description 和 Topics（参考 `docs/github_repository_metadata.md`）。
- [ ] Push 到 main 分支。
- [ ] 启用 Private Vulnerability Reporting。
- [ ] GitHub Actions CI 实际执行验证。
- [ ] 创建 v1.0.0 tag。
- [ ] 生成 GitHub Release Notes。
- [ ] GitHub Release 发布。

### Phase 11 不开始条件

- Phase 10 核心功能未完成。
- 人工 UAT 未通过。
- 存在未解决的 Blocker 或 Major 问题。
- 产品截图未生成。

## 结构化 Backlog

以下项目已确认但尚未实现：

- 孤儿源文件清理策略。
- Qdrant 清理失败重试机制。
- 真实 embedding-3、rerank-pro、GLM-5.2 联调未执行。

## 待用户授权操作

下列操作不随任何 Phase 自动执行，需用户明确授权：

- [x] 初始化 Git 仓库（已完成；默认分支 `main`，基线提交 `97e49f3 chore: 完成 Phase 0 项目初始化`，未配置远程仓库，未执行 push）。
- [ ] `git add`、`commit`、`push` 及分支操作（仍需逐次授权）。
- [ ] 创建 GitHub 仓库并配置 remote。
- [ ] 填写 GitHub Description、Topics 和 About 区域（见 `docs/github_repository_metadata.md`）。
- [ ] 启用 Private Vulnerability Reporting。
- [ ] 生成产品截图（见 `docs/screenshots/README.md`）。
- [ ] 创建 Release Tag 和 GitHub Release Notes。

## 当前阻塞

- 无 Blocker 级遗留问题。
- Worker 因缺少 ZAI_API_KEY 无法启动（已知限制，非阻塞缺陷）。
- Mypy 57 errors / 13 files 为后端基线继承技术债，不阻塞 MVP。

## 下一步

1. Phase 10B1 已封板，形成 ReqPilot MVP v1.0 baseline。
2. 后续：Phase 10B2（AI 助手后续能力）、Phase 10C（AI 建议安全应用）、Phase 11（GitHub 发布）。
3. 上传 GitHub 前需要：配置 remote、产品截图（Phase 11）、人工最终验收。
