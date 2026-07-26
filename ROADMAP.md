# ReqPilot Roadmap

## 当前状态

- 当前阶段：Phase 2 已完成并验证（B1–B6 全部提交，最终全量质量门通过）。
- 本地目标目录：`D:/开发/reqpilot`
- 当前分支：`phase-2-ingestion-foundation`，HEAD：`af6aaa3`，工作区干净。
- 已确定：产品定位、MVP 范围、总体架构、目录设计、AI 工作流，以及 GLM-5.2 单一生成模型策略。
- 待执行：Phase 3（Hybrid Retrieval）及后续阶段，待用户确认后开始；孤儿源文件清理策略与 Qdrant 清理失败重试机制作为已知后续风险保留。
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

- [ ] Query Rewrite。
- [ ] Dense Search。
- [ ] Sparse/BM25 Search。
- [ ] 结果融合。
- [ ] 接入 `rerank-pro`。
- [ ] Evidence Selector。
- [ ] Retrieval Evaluation Dataset。
- [ ] Evidence Precision 和 Recall。

## Phase 4：Model Gateway 和结构化输出

- [ ] 定义 ModelGateway。
- [ ] 实现单一 GLM Provider，并统一接入 `glm-5.2`。
- [ ] 实现 GLM-5.2 的角色参数配置，包括 fast、standard 和 reasoning。
- [ ] 实现超时、有限重试和错误标准化。
- [ ] 实现 Pydantic Structured Output。
- [ ] 记录模型调用信息。
- [ ] 编写 Mock 和最小真实调用测试。

## Phase 5：LangGraph 需求评审流程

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

Phase 2 已完成并验证（HEAD `af6aaa3`，分支 `phase-2-ingestion-foundation`；最终质量门：ruff/format 通过、mypy src apps 83 source files 通过、pytest 464 passed、PostgreSQL/Qdrant 无测试残留）。E2E 使用真实 PostgreSQL + 真实 Qdrant + 确定性 fake embedding，未联调真实 embedding-3。下一步进入 Phase 3（Hybrid Retrieval），待用户确认后开始；不提前实现后续业务模块。已知后续风险保留：孤儿源文件清理策略、Qdrant 清理失败重试机制、不可达的 needs_ocr 旧索引清理场景。Git 提交仍保持待授权状态。
