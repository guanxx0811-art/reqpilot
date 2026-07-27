# ReqPilot Roadmap

## 当前状态

- 当前阶段：Phase 5 已开始。P5-B1（核心评审领域与持久化）已完成。P5-B2 尚未开始。
- 本地目标目录：`D:/开发/reqpilot`
- Phase 2 完成基线 commit：`965572b`（分支 `phase-2-ingestion-foundation`，B1–B6 全部提交，最终全量质量门通过）。
- Phase 3 工作分支：`phase-3-hybrid-retrieval`，从 `965572b` 创建。
- Phase 4 工作分支：`phase-4-model-gateway`，从 `5d75cb9` 创建，已完成（HEAD: `561a49c`）。
- Phase 5 工作分支：`phase-5-review-workflow`，从 `561a49c` 创建。
- 已确定：产品定位、MVP 范围、总体架构、目录设计、AI 工作流，以及 GLM-5.2 单一生成模型策略。
- 待执行：Phase 3 剩余批次（B2–B6）；孤儿源文件清理策略与 Qdrant 清理失败重试机制作为已知后续风险保留。
- GitHub 发布材料：暂不生成，项目准备发布后单独处理。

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

- [x] P5-B1：核心评审领域模型、ReviewRun 状态机、Requirement/Evidence 不可变快照与 PostgreSQL 持久化（四轮加固验收）。
  - [x] 并发测试使用 pg_backend_pid() 证明不同 physical connection，WorkerResult frozen dataclass 严格异常处理。
  - [x] RVE link INSERT ... ON CONFLICT + savepoint 兜底双约束并发安全（PK + UNIQUE 同时保护）。
  - [x] Metadata FK 列/远端表验证 + create_all/drop_all 空schema/幂等。
  - [x] 真并发 5 次重复全部稳定通过。
  - [x] 全量回归：1269 passed，3 deselected（real_model），3 skipped（external）。

- [x] P5-B2：Structured Output Schemas 与 Citation Contract。
  - 提交：c727ad7、cd66063、7f1ff68（封板）。
  - [x] Pydantic 输出 schema：RequirementExtractionOutput（顶层 evidence_sufficient StrictBool、candidate 必填 citation、insufficient reason 空白拒绝）。
  - [x] CitationCatalog：E1..En handle 分配、CitationBinding（ID only）/PromptCitation（repr=False）、handle 对齐 + 连续性验证。
  - [x] RequirementCandidateCatalog：R1..Rn handle 系统分配、project/run 从 CitationCatalog 派生、canonical JSON fingerprint 去重、直接构造 full invariant。
  - [x] ModelGateway contract tests：_SequencedGatewayStub + _SecondaryOutput 多 Schema 验证、static typing contract（mypy 通过）。
  - [x] Issue schema 延后到 P5-B3/P5-B4。
  - [x] AI contract tests 49 + static typing 1 + 全量回归 1315 passed。
- [x] P5-B3：确定性 Application Review Pipeline（无 LangGraph）。
  - [x] P5-B3a：Prompt Builder（`bef2165`）。纯函数、E handle + text 展示、reference_snapshot 不进模型、UUID 防泄漏。
  - [x] P5-B3b：Retrieval Document-Version Scope（`4397998`）。RetrievalQuery 增加 `document_version_ids`、Qdrant 服务端 `MatchAny` 过滤、RetrievalService fusion 前防线、Orchestrated 最终防线。
  - [x] P5-B3c：ExtractRequirementCandidatesService（`fdd1661`）。PrepareReviewEvidenceService + ReviewRunSource scope mapping + Evidence 持久化与规范化 + CitationCatalog + Prompt Builder + ModelGateway STANDARD 提取 + RequirementCandidateCatalog。
  - [x] P5-B3d：PersistRequirementCandidatesService（`9a37e57`）。review-run-scoped origin_key + 完整 snapshot + link set精确 equality + 批次原子性 + concurrent loser ConflictError。
  - [x] P5-B3e：ExecuteReviewRunService 集成协调服务（`34db1cc`、`36de935`、当前 HEAD）。两阶段执行租约（claim → execute_claimed → AWAITING_REVIEW）、renew/fence/ensure 三种 repository 执行租约方法、P5-B3d 事务内 token fencing、atomic ensure_awaiting_review 幂等终结。
- [ ] P5-B4：LangGraph Workflow 与后台执行。
- [ ] P5-B5：API、E2E、Evaluation 与 Phase 5 验收。

LangGraph 节点（待 P5-B4）：

- [ ] ReviewState。
- [ ] `prepare_review`。
- [ ] `retrieve_evidence`。
- [ ] `extract_requirements`。
- [ ] `validate_requirements`。
- [ ] `compare_versions`。
- [ ] `detect_issues`。
- [ ] `assess_risk`。
- [ ] `human_review` interrupt。
- [ ] PostgreSQL Checkpointer。
- [ ] `save_results`。
- [ ] `generate_report`。
- [ ] 节点和 E2E 测试。

完成标准：正常路径完整；高风险强制暂停；人工操作后恢复；重试不产生重复 Requirement。

尚未实现：Issue/Decision/ActionItem 实体表、ModelCall 持久化、LangGraph/checkpointer 依赖、
structured output schema、prompt、API route、background task、真实模型调用。

## Phase 6：Streamlit 产品界面

- [ ] Project Workspace。
- [ ] Document Manager。
- [ ] AI Requirement Review。
- [ ] Human Review。
- [ ] Requirement Registry。
- [ ] Evaluation Dashboard。
- [ ] Evidence Card 和 Workflow Status。
- [ ] 错误和空状态。
- [ ] Demo 用户路径测试。

## Phase 7：Evaluation 和 Demo 数据

- [ ] 创建虚构项目材料。
- [ ] 准备需求提取、冲突检测和 HITL 测试集。
- [ ] 实现确定性 Evaluator 和人工评分导入。
- [ ] 比较 GLM-5.2 的不同 reasoning effort、Prompt 版本和 Evidence 配置。
- [ ] 记录 Prompt 版本、延迟和 Token。
- [ ] 固定面试 Demo 场景。

完成标准：至少 20 个可重复 Case，核心指标可展示，模型选择有数据依据。

## Phase 8：发布准备

暂不执行。功能稳定后再建立中文 GitHub README、仓库描述、License、Security、Contributing、CI、Release Checklist、截图和 Secret Scan。

## 待用户授权操作

下列操作不随任何 Phase 自动执行，需用户明确授权：

- [x] 初始化 Git 仓库（已完成；默认分支 `main`，基线提交 `97e49f3 chore: 完成 Phase 0 项目初始化`，未配置远程仓库，未执行 push）。
- [ ] `git add`、`commit`、`push` 及分支操作（仍需逐次授权）。

## 当前阻塞

- 暂无已确认阻塞。
- Phase 0 开始前需要完成本机开发环境只读检查。
- 如果缺少必要工具，将其记录为阻塞，不要自动安装。

## 下一步

Phase 2 完成基线 commit `965572b`。Phase 3 已全部完成。Phase 4 已全部完成（P4-B1/P4-B2/P4-B3）。Phase 5（LangGraph 需求评审流程）尚未开始。
