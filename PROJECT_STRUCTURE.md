# ReqPilot 项目目录设计

## 1. 根目录

本地路径：

```text
D:/开发/reqpilot
```

推荐目录：

```text
reqpilot/
├── apps/
│   ├── api/
│   │   ├── main.py
│   │   ├── dependencies.py
│   │   ├── lifespan.py
│   │   └── routers/
│   │       ├── projects.py
│   │       ├── documents.py
│   │       ├── reviews.py
│   │       ├── requirements.py
│   │       ├── decisions.py
│   │       └── evaluations.py
│   ├── worker/
│   │   ├── __init__.py
│   │   └── main.py                # Worker CLI：python -m apps.worker.main
│   └── web/
│       ├── Home.py
│       ├── api_client.py
│       ├── components/
│       └── pages/
├── src/
│   └── reqpilot/
│       ├── core/
│       ├── domain/
│       │   ├── projects/
│       │   ├── documents/
│       │   ├── requirements/
│       │   ├── reviews/
│       │   └── decisions/
│       ├── application/
│       │   ├── dto/
│       │   ├── review/            # Phase 5 评审流程（P5-B3e～P5-B4）
│       │   │   ├── prepare_review_evidence_service.py
│       │   │   ├── extract_requirement_candidates_service.py
│       │   │   ├── persist_requirement_candidates_service.py
│       │   │   ├── execute_review_run_service.py
│       │   │   ├── review_workflow_service.py    # P5-B4 正向 workflow
│       │   │   ├── review_workflow_recovery_service.py  # P5-B4 恢复
│       │   │   ├── review_worker.py              # P5-B4 Worker 循环
│       │   │   └── apply_human_review_decision.py  # P5-B4 HITL 终结
│       │   └── services/
│       ├── ai/
│       │   ├── graph/
│       │   │   ├── __init__.py
│       │   │   ├── review_state.py              # ReviewWorkflowState TypedDict
│       │   │   ├── review_context.py            # WorkflowRuntimeContext
│       │   │   ├── review_workflow.py           # Graph builder + config factory
│       │   │   ├── review_nodes.py              # 三节点实现
│       │   │   ├── interrupt_validation.py     # Interrupt state 校验
│       │   │   ├── checkpointer_adapter.py     # PostgresSaver 同步 adapter
│       │   │   └── checkpoint_sync_claim.py    # Sync claim DTO + RecoveryAction
│       │   ├── models/          # ModelGateway Protocol（Phase 4 已实现）
│       │   │   ├── gateway.py   # → application/ports/model_gateway.py
│       │   │   ├── router.py    # 待 Phase 5+
│       │   │   └── providers/   # 待多 provider 时
│       │   ├── retrieval/        # Phase 3 + P5-B3b scope
│       │   │   ├── retrieval_service.py  # fusion 前 guard
│       │   │   ├── orchestrated_retrieval_service.py  # 最终 guard
│       │   │   ├── fusion.py
│       │   │   └── evidence_selector.py
│       │   ├── prompts/
│       │   ├── schemas/
│       │   └── tools/
│       ├── ai/                 # Phase 5 P5-B2 AI 输出契约
│       │   ├── schemas.py
│       │   ├── citation_mapping.py
│       │   ├── candidate_mapping.py
│       │   ├── errors.py
│       │   └── prompts/        # Phase 5 P5-B3a Prompt Builder
│       │       └── requirement_extraction.py
│       └── infrastructure/
│           ├── database/
│           ├── vector/
│           ├── parsers/
│           ├── storage/
│           └── review_worker_runtime.py  # P5-B4 Worker composition root
│           └── observability/
├── tests/
│   ├── unit/
│   │   ├── ai/              # Phase 5 P5-B2 AI contract tests
│   │   │   └── prompts/     # Phase 5 P5-B3a Prompt Builder tests
│   │   └── application/
│   │       └── review/      # Phase 5 P5-B3c review service tests
│   ├── integration/
│   │   ├── test_p5b4i6_e2e.py              # P5-B4-I6 E2E 验收
│   │   ├── test_review_worker.py           # P5-B4-I5/I6 Worker 集成
│   │   ├── test_review_workflow_services.py # P5-B4 服务集成
│   │   ├── test_review_workflow_graph.py   # P5-B4 Graph + PostgresSaver
│   │   ├── test_extract_requirement_candidates.py  # P5-B3c
│   ├── static_typing/
│   │   └── test_ai_sequenced_gateway_stub.py
│   └── e2e/
├── evals/
│   ├── datasets/
│   ├── evaluators/
│   └── run_evals.py
├── alembic/
├── data/
│   ├── uploads/
│   └── demo/
├── docs/
│   └── decisions/
├── scripts/
├── docker/
├── CLAUDE.md
├── PROJECT_BRIEF.md
├── REQUIREMENTS.md
├── ARCHITECTURE.md
├── PROJECT_STRUCTURE.md
├── AI_WORKFLOW.md
├── MODEL_STRATEGY.md
├── ROADMAP.md
├── pyproject.toml
├── uv.lock
├── alembic.ini
├── docker-compose.yml
├── .env.example
├── .gitignore
└── Makefile
```

## 2. 依赖方向

允许：

```text
apps → application → domain
application → ai interfaces / infrastructure interfaces
ai → domain types / model and retrieval interfaces
infrastructure → domain repository interfaces / external SDKs
```

禁止：

```text
domain → FastAPI / Streamlit / LangGraph / Qdrant / provider SDK
web → database / Qdrant / model API
```

## 3. 目录职责

### `apps/api`

HTTP 边界，只做路由、请求响应 DTO、依赖注入、身份和项目上下文入口，以及错误转换。

### `apps/web`

展示层，只通过 API Client 与后端交互。

### `domain`

业务规则核心，代码应尽可能纯净、可单元测试。

### `application`

实现用户用例，例如 CreateProject、UploadDocument、StartReview、SubmitHumanDecision 和 ExportReport。

### `ai/graph`

LangGraph 主流程。每个 Node 只做一件事。

### `ai/models`

统一封装 GLM-5.2、Embedding-3 和 Rerank API。Node 不得直接 import 智谱 SDK；生成模型 Provider 只保留 GLM 实现，但仍通过 ModelGateway 隔离业务代码。

### `ai/retrieval`

从用户意图到最终 Evidence 的完整检索链路。

### `ai/prompts`

Prompt 必须可追踪版本、与输出 Schema 对应，并有 Evaluation Case。

### `ai/schemas`

仅存放模型结构化输出 Schema，不与 ORM Model 混用。

### `infrastructure/database`

PostgreSQL、ORM 和 Repository 实现。

### `infrastructure/vector`

Qdrant Client、Collection 和索引实现。

### `evals`

评估 AI 质量，不等同于普通代码测试。

## 4. 命名规则

- Python 文件：`snake_case.py`
- Class：`PascalCase`
- Function / Variable：`snake_case`
- Pydantic Schema：表达输出语义，例如 `RequirementExtractionResult`
- ORM Model：表达数据库记录，例如 `RequirementRecord`
- Domain Entity：表达业务实体，例如 `Requirement`
- LangGraph Node：动词开头，例如 `retrieve_evidence`
- Prompt：与 Node 或 Task 对应

## 5. 初始化原则

第一阶段只创建实际需要的目录和最小文件。

不要一次生成全部空模块。每进入一个 Roadmap 阶段，再创建对应实现和测试，避免大量空壳。
