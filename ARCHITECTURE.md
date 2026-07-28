# ReqPilot 技术架构

## 1. 架构目标

架构需要同时满足：

- 快速完成可运行 Demo。
- 清楚展示 AI 产品和工程能力。
- 业务流程可控。
- 模型和供应商可替换。
- 支持证据追踪、HITL 和 Evaluation。
- 不引入与 MVP 无关的分布式复杂度。

因此采用：

> Monorepo + 模块化单体 + LangGraph 状态工作流。

## 2. 总体架构

```text
┌──────────────────────────────────────────────┐
│                  Streamlit                   │
│ Project / Documents / Review / HITL / Eval  │
└──────────────────────┬───────────────────────┘
                       │ HTTP / SSE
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

## 3. 为什么使用 LangGraph

ReqPilot 的核心不是一个自由工具循环，而是确定性业务流程中嵌入 AI 判断：

```text
Parse
→ Index
→ Retrieve
→ Extract
→ Validate
→ Compare
→ Detect Issues
→ Assess Risk
→ Human Review
→ Save
→ Report
```

LangGraph 负责：

- 显式 State。
- 节点和条件路由。
- 确定性步骤与 LLM 步骤混合。
- Checkpoint。
- 暂停和恢复。
- Human-in-the-loop。
- 节点级重试和可观测性。

LangChain 可用于模型消息、Tool 抽象、供应商集成、Structured Output 辅助和部分 Retriever 组件，但不替代主业务流程。

## 4. 模块职责

### Streamlit

负责页面、表单、工作流状态、证据卡片、人工审核和 Evaluation 图表。

不得直接访问数据库、Qdrant 或模型 API。

### FastAPI

负责 API、参数校验、依赖注入、Application Service 调用、状态接口和统一错误响应。

### Domain

负责 Requirement 生命周期、风险策略、Decision 规则、业务枚举和不变量。

Domain 不知道 LangGraph、Qdrant、FastAPI 或具体模型。

### Application

负责业务用例、事务边界、调用 Domain 与 Infrastructure，以及启动或恢复 ReviewRun。

### AI Layer

- `graph`：State、Node、Routing、Interrupt 和 Checkpoint。
- `models`：Model Gateway、Provider Adapter、Fallback 和模型路由。
- `retrieval`：Query Rewrite、Hybrid Search、Filter、Fusion、Rerank 和 Evidence Selection。
- `prompts`：Prompt 模板和版本。
- `schemas`：Pydantic 结构化输出。
- `tools`：受控工具接口。

### Infrastructure

负责 PostgreSQL、Alembic、Qdrant、文档解析、文件存储、日志和 Metrics。

## 5. 数据所有权

### PostgreSQL：业务事实源

保存：

- Project。
- Document。
- ReviewRun。
- WorkflowExecution（durable queue + ownership）。
- Requirement。
- RequirementVersion。
- Evidence 元数据和引用。
- ReviewDecision（HITL approval/rejection）。
- Conflict、Clarification、Decision、ActionItem（P5-B5+）。

LangGraph checkpoint 数据由 PostgresSaver 独立管理（控制平面，可重建），不使用业务库的同一 schema。

### Qdrant：可重建检索索引

保存：

- Chunk 文本。
- Dense Vector。
- Sparse Vector 或 BM25 索引。
- Metadata Payload。
- 文档定位信息。

原则：

- Qdrant 数据可从 PostgreSQL 和原始文件重建。
- 正式 Requirement 和 Decision 不以 Qdrant 为事实源。
- 所有检索强制过滤 `project_id`。

### 文件存储

MVP 使用：

```text
data/uploads/{project_id}/{document_id}/
```

未来可替换为 MinIO，不改变 Domain 和 Application 接口。

## 6. 主要数据流

### 文档入库

```text
Upload
→ Store Original File
→ Create Document Record
→ Parse
→ Normalize
→ Chunk
→ Embed
→ Upsert Qdrant
→ Mark Document Ready
```

### 需求评审（P5-B4 已实现）

```text
Create ReviewRun + WorkflowExecution (QUEUED)
→ Worker claim (QUEUED → RUNNING, dual lease)
→ LangGraph execute_review_run node
  → Prepare Evidence → Extract Candidates → Persist → AWAITING_REVIEW
→ LangGraph human_review node (interrupt)
→ Human Decision (approve/reject)
→ LangGraph finalize → COMPLETED
→ Checkpoint sync (3-phase recovery if needed)
```

## 7. 检索架构

MVP 使用 Qdrant 原生 Hybrid Search：

- Dense：语义相似。
- Sparse / BM25：精确术语。
- Payload Filter：项目、版本、文档类型和章节。
- RRF 或等价融合。
- `rerank-pro` 对候选结果重排。
- Evidence Selector 控制传入 LLM 的最终证据。

MVP 不同时维护 PostgreSQL Full-text Search，避免双套索引和融合逻辑。只有 Evaluation 证明有必要时再增加。

## 8. 模型架构

Phase 4 已实现（`src/reqpilot/infrastructure/model/zhipu_model_gateway.py`）：

```text
LangGraph Node (Phase 5)
→ ModelGateway (Protocol, 方法级泛型)
→ ZhipuModelGateway
→ _ZhipuHttpClient (复用 B5)
→ 智谱 chat/completions API
```

- `ModelGateway.generate_structured(role, messages, output_schema, context) → ModelOutputT`。
- 返回类型由本次调用的 `output_schema` 决定，同一实例支持多种 Pydantic schema。
- `ModelRole`：FAST / STANDARD / REASONING，控制 thinking 与 reasoning_effort。
- JSON mode（`response_format={"type":"json_object"}`）后仍执行 Pydantic validation。
- `ModelCallContext` 仅用于本地脱敏日志，不发送给供应商。
- 不包含 streaming / tools / provider routing / schema repair。
```

节点只声明角色：

- `fast`
- `standard`
- `reasoning`
- `embedding`
- `rerank`

其中 `fast`、`standard` 和 `reasoning` 全部映射到 `glm-5.2`，通过 Thinking、reasoning effort、超时和输出预算区分。`embedding` 使用 `embedding-3`，`rerank` 使用 `rerank-pro`。

## 9. AI 输出契约

Phase 5 P5-B2 已建立 provider-neutral application AI contract（`src/reqpilot/application/ai/`）。

### 模型输出 Schema

- `RequirementExtractionOutput`：需求提取的模型输出，evidence sufficiency 位于顶层（`StrictBool`）。
  - `evidence_sufficient=true`：每个 candidate 必须至少引用一个 E handle。
  - `evidence_sufficient=false`：candidates 必须为空，reason 非空。这是合法业务结果，不是错误。
- Issue taxonomy（`ReviewIssueItem`）延后到 P5-B3/P5-B4。

### Citation Mapping

- `CitationCatalog`：按 Evidence 输入顺序分配 E1..En handle。
- `CitationBinding`：仅含 handle + evidence_id/project_id/review_run_id（不含文本）。
- `PromptCitation`：含 text_snapshot/reference_snapshot 但 `repr=False`。
- Citation 全部解析成功后才分配 R handles。

### Candidate Mapping

- `RequirementCandidateCatalog`：project_id/review_run_id 从 CitationCatalog 派生，不可覆盖。
- R1..Rn handles 由系统连续分配，canonical JSON SHA-256 fingerprint 去重。
- Candidate 不生成数据库 UUID、project_id 或 origin_key。

### Prompt Builder（P5-B3a 已完成）

- `Requirement Extraction Prompt Builder`（`src/reqpilot/application/ai/prompts/requirement_extraction.py`）。
- 纯函数：输入 `review_goal` + `Sequence[PromptCitation]` → `tuple[ModelMessage, ModelMessage]`。
- 模型看到 `[E1]` label + Evidence text + review goal。
- `reference_snapshot` 不进入模型消息（当前可能包含 UUID）。
- 字符预算按原始 `text_snapshot` 长度计算，最大 4000 字符，最多 10 项。
- Prompt version：`"requirement_extraction_v1"`（稳定代码常量）。
- 不复制 JSON Schema——Schema 由 `ModelGateway.output_schema` 提供。

### Retrieval Document-Version Scope（P5-B3b 已完成）

- `RetrievalQuery` 新增 `document_version_ids: tuple[UUID, ...] = ()`。空 tuple = project-wide。
- `RetrievalIndex.dense_search/sparse_search` 统一接收 `document_version_ids` keyword。
- Qdrant 使用服务端 `project_id`（MatchValue）+ `document_version_id`（MatchAny）过滤。
  - Payload key: `"project_id"` / `"document_version_id"`，值类型: `str(UUID)`。
- `RetrievalService` 在 RRF fusion 前分别校验 dense/sparse 返回结果（project + version scope），fail-closed。
- `OrchestratedRetrievalService` 保留最终 project/version guard。rewrite/rerank success 与 fallback 均保留 scope。
- QueryRewriter 不接收 document IDs。Rerank/EvidenceSelector 只消费已过滤 chunks。
- ReviewRunSource 到 document_version_ids 的映射尚未实现（待 P5-B3c PrepareReviewEvidenceService）。

### ExtractRequirementCandidatesService（P5-B3c 已完成，`fdd1661`）

- `PrepareReviewEvidenceService`（`src/reqpilot/application/review/prepare_review_evidence_service.py`）：
  - UoW factory 两周短事务：读事务（加载 ReviewRun + Source）→ 事务外 Qdrant retrieval → 写事务（Evidence create_many + commit）。
  - ReviewRunSource scope mapping：按 ordinal ASC 排序、验证唯一性和 project/run 一致性、fail-closed on 重复/空 source。
  - Query 来源：`review_goal` 或 `DEFAULT_REQUIREMENT_EXTRACTION_GOAL`。
  - Evidence 持久化与规范化：`create_many` 返回规范 Evidence → chunk_id 映射保持 selection 顺序。
  - CitationCatalog 按 EvidenceSelector selection 顺序分配 E1..En handle。
  - 空 retrieval 返回空 CitationCatalog 和空 canonical_evidence。
- `ExtractRequirementCandidatesService`（`src/reqpilot/application/review/extract_requirement_candidates_service.py`）：
  - 空 Evidence 不构建 Prompt、不调用 ModelGateway，返回 `evidence_sufficient=False` 空结果。
  - 非空 Evidence：`ModelRole.STANDARD` → `RequirementExtractionOutput` → `RequirementCandidateCatalog.from_output()`。
  - 模型调用在所有 DB 事务外。
  - Evidence 在模型调用前已 commit；模型失败不回滚 Evidence。
  - 不暴露 raw model_output。
- scope isolation 保证；source coverage/index readiness 不保证；`selected_document_version_ids` 提供可观察性。
- 未进入 LangGraph（P5-B4）。

### PersistRequirementCandidatesService（P5-B3d 已完成，`9a37e57`）

- `PersistRequirementCandidatesService`（`src/reqpilot/application/review/persist_requirement_candidates_service.py`）：
  - 接收 P5-B3c ExtractionResult，验证内部一致性后在一个短写 UoW 内原子持久化整个 candidate batch。
  - review-run-scoped persistence identity：`origin_key = "req:{64-hex-sha256}"`（schema `requirement_persistence_identity_v1`）。
  - 文本规范化：NFKC + strip + casefold。confidence 不参与 identity，参与完整 version snapshot。
  - Evidence IDs 不参与 identity。business_rules/acceptance_criteria sorted 参与 identity，原始顺序参与 snapshot。
  - 创建：create_with_initial_version(version_number=1) + link_to_requirement_version(relation=supports)。
  - 复用：find_by_origin_key → 比较完整 version snapshot（含 confidence）→ 比较完整 link set（frozenset exact）。
  - 任一不同 → ConflictError。不静默 union、补 link、创建 version 2。
  - create conflict → 不内部 retry，ConflictError 原样传播。caller 新 UoW retry → find_by_origin_key 复用 winner。
  - 不修改 ReviewRun 状态。不调用 ModelGateway、retrieval、Prompt Builder。
  - 批量单元测试 38 tests + 真实 PG 集成测试 5 tests。

### ExecuteReviewRunService（P5-B3e 已完成，`34db1cc`）

- `ExecuteReviewRunService`（`src/reqpilot/application/review/execute_review_run_service.py`）：
  - 两阶段执行租约：`claim(input) → ReviewExecutionLease`，`execute_claimed(lease) → ExecuteReviewRunResult`。
  - `execute_claimed` 完整执行：入口 renew → P5-B3c → P5-B3d `execute_claimed`（同事务 fence）→ `ensure_awaiting_review` → AWAITING_REVIEW。
  - `finalize_to_awaiting_review(lease)` 恢复 finalization 失败——仅调用 `ensure_awaiting_review`。
  - 成功 result 不含 token/lease/error_code/error_message。
  - 不实现后台 heartbeat。

### 执行租约 Repository 方法（P5-B3e 已完成，`34db1cc`）

- `renew_execution_lease`：独立 UoW lease 续期。SELECT FOR UPDATE → 校验 RUNNING + token → 刷新 processing_started_at。
- `fence_execution_lease`：事务内 fence。语义同 renew，但用于 P5-B3d 持久化共享行锁。
- `ensure_awaiting_review`：原子+幂等 AWAITING_REVIEW 转换。SELECT FOR UPDATE 内：RUNNING+token → AWAITING_REVIEW、已 AWAITING_REVIEW → 幂等返回、其他状态/token → 拒绝。
- 已有 `claim_for_execution`/`mark_awaiting_review`/`complete`/`fail_execution` 全部保留。

### 尚未实现

- LangGraph workflow（P5-B4）。

## 10. 文档模态边界

（原 §9）GLM-5.2 是文本模型。文件解析流程负责从 PDF、DOCX、PPTX 和 XLSX 中提取文本、表格和定位信息。

- 可提取文本的文档进入正常流程。
- 扫描 PDF 和纯图片页面标记为 `needs_ocr`。
- OCR 是可选基础设施，不属于第二个生成模型。
- 没有可靠文本的页面不得生成正式业务结论。
- MVP 不承诺图表、流程图和截图的视觉语义理解。

## 11. P5-B4 Graph 与 Checkpoint

### Graph

LangGraph 为三节点 primitive graph：

1. `execute_review_run`：闭包注入 `ExecuteReviewRunService`，完整执行 P5-B3e 管线。
2. `human_review`：`interrupt(payload)` 暂停，等待通过 `Command(resume={decision_id, resulting_status})` 恢复。
3. `finalize`：控制收敛，无数据库写操作。

拓扑：

```text
START → route_by_business_state
  RUNNING → execute_review_run → human_review → finalize → END
  AWAITING_REVIEW → human_review → finalize → END
  其他 → END
```

路由为确定性规则，按 `review_run_status` 字段决定。

### State

`ReviewWorkflowState`（TypedDict，total=False）只包含最小控制字段：

- `workflow_execution_id`、`project_id`、`review_run_id`
- `review_run_status`、`workflow_status`
- `decision_id`、`safe_error_code`

processing token、lease、完整业务输入和敏感内容不得写入 checkpoint state。大对象通过 `WorkflowRuntimeContext` 传递（processing_token repr=False）。

### Checkpoint

- PostgresSaver 管理 durable checkpoint（控制平面，可重建）。
- thread ID：`review:{project_id}:{workflow_execution_id}:{checkpoint_generation}`
- `checkpoint_ns`：`""`
- interrupt payload 仅保留冻结四字段：`workflow_execution_id`、`project_id`、`review_run_id`、`status`
- resume payload：`{decision_id: str(UUID), resulting_status: "completed"}`
- saver 关闭重开后 checkpoint 仍可恢复。

## 12. Ownership 与 Generation

- ReviewRun 与 WorkflowExecution processing lease 分离，token 相互不同。
- claim、renew、stale takeover 在同一业务事务内原子协调。
- checkpoint_generation 生命周期：
  - enqueue: 0
  - 首次 execution claim: +1
  - stale execution takeover: +1
  - recover/adopt AWAITING_HUMAN: +1
  - recover/adopt COMPLETED: +1
  - RUNNING → AWAITING_HUMAN: 不变
  - AWAITING_HUMAN → COMPLETED（decision）: +1
  - stale checkpoint sync takeover: +1
  - checkpoint sync success/failure: 不变
- 阶段 3 CAS：generation + token + worker + expected_status 四字段全部匹配才标记 synchronized。

## 13. Worker

独立同步进程（`apps/worker/main.py`），不依赖 FastAPI BackgroundTasks。

行为：`run_once()` / `run_forever()` / `stop()` / `healthy`。

run_once 顺序：

1. checkpoint sync claim + recovery
2. queued execution claim
3. stale RUNNING takeover
4. CLAIMED → heartbeat + graph execution → targeted checkpoint sync
5. reconciled → targeted checkpoint sync

结果枚举：`CHECKPOINT_SYNCED` / `EXECUTION_COMPLETED` / `EXECUTION_RECONCILED` / `NO_WORK` / `RETRYABLE_FAILURE` / `OWNERSHIP_LOST`。

heartbeat 使用独立线程（non-daemon），fresh UoW 双 lease renew，权威状态分类，failure threshold 触发 unhealthy。capped exponential backoff，stop event + join，SIGINT/SIGTERM handler。

CLI 入口：

```bash
python -m apps.worker.main
```

## 14. Checkpoint Recovery

三阶段：

1. 短业务事务 claim sync lease + 读取 DTO → commit。
2. 不持有业务 UoW 时执行 PostgresSaver I/O。
3. 新业务事务通过四字段 CAS 标记 synchronized。

Recovery 动作：

- `REBUILD_AND_INTERRUPT`：AWAITING_HUMAN，checkpoint 缺失或不兼容。
- `ENSURE_TERMINAL`：COMPLETED + 存在真实 ReviewDecision。
- `REBUILD_TERMINAL`：COMPLETED，不存在 ReviewDecision。

业务数据不因 checkpoint recovery 重复生成（origin_key 幂等）。

## 15. P5-B5 尚未实现

以下能力明确延后至 P5-B5：

- Issue 检测与分类（detect_issues 节点）。
- 风险评估（assess_risk 节点）。
- 报告生成（generate_report 节点）。
- Issue、Decision（结果实体，非 ReviewDecision）、ActionItem、ModelCall 持久化。
- Phase 5 API route、Evaluation dataset 与真实模型联调。

## 16. 持久化和恢复

## 17. 可观测性

每次节点执行记录：

- `trace_id`
- `review_run_id`
- `node_name`
- `model_role`
- `provider`
- `model_id`
- `prompt_version`
- `latency_ms`
- `input_tokens`
- `output_tokens`
- `status`
- `error_type`
- `schema_valid`
- `retry_count`

MVP Phase 4 已实现脱敏结构化日志（event/status 分离，不含消息/content/key）。ModelCall 数据库表待 Phase 5。

## 18. 本地部署

Docker Compose 服务：

- `postgres`
- `qdrant`
- `api`
- `web`

开发阶段可以只用 Docker 启动基础设施，API 和 Web 分别本地启动。

## 19. 明确不采用

MVP 不采用微服务、消息队列、Celery、Kubernetes、Multi-Agent、Fine-tuning、独立 API Gateway、事件溯源和 CQRS。

这些技术不会直接提升当前 Demo 对 AI 产品设计、工作流控制和质量评估的展示价值。
