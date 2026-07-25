# ReqPilot AI 工作流设计

## 1. 设计原则

- Workflow-first，Agent-second。
- 固定业务步骤使用显式节点和边。
- 只有不确定性判断使用 LLM。
- 路由优先使用确定性规则。
- 高风险节点必须 Human-in-the-loop。
- 每个节点可独立测试、追踪和重试。
- 所有正式结论必须有证据，或明确标记证据不足。
- `fast`、`standard` 和 `reasoning` 是 GLM-5.2 的逻辑配置角色，不代表不同生成模型。

## 2. ReviewState

建议使用 TypedDict 定义运行状态，业务对象使用 Pydantic Schema。

```python
from typing import TypedDict

class ReviewState(TypedDict, total=False):
    review_run_id: str
    thread_id: str
    project_id: str
    selected_document_ids: list[str]
    review_goal: str
    search_queries: list[str]
    retrieved_chunks: list[dict]
    reranked_evidence: list[dict]
    selected_evidence: list[dict]
    requirement_candidates: list[dict]
    validation_errors: list[dict]
    version_matches: list[dict]
    issues: list[dict]
    overall_risk: str
    requires_human_review: bool
    pending_review_items: list[dict]
    human_decisions: list[dict]
    saved_requirement_ids: list[str]
    report: dict
    current_node: str
    retry_counts: dict[str, int]
    errors: list[dict]
```

State 只保存当前流程所需数据和可序列化引用。大文件和完整二进制内容不得放入 State。

## 3. 主流程

```text
START
  ↓
prepare_review
  ↓
retrieve_evidence
  ↓
extract_requirements
  ↓
validate_requirements
  ├── 可修复 → repair_structured_output → validate_requirements
  ├── 超过重试 → human_review
  └── 通过
        ↓
compare_versions
  ↓
detect_issues
  ↓
assess_risk
  ├── 需要人工确认 → human_review
  └── 不需要
        ↓
save_results
  ↓
generate_report
  ↓
END
```

## 4. 节点定义

### `prepare_review`

确定性节点。验证 Project、Document 和 ReviewRun，检查文档状态，规范化目标并生成初始查询。

### `retrieve_evidence`

执行 Query Rewrite、Qdrant Dense + Sparse/BM25 检索、项目过滤、融合、Rerank 和 Evidence Selection。

无结果时不得直接进入提取；证据不足进入扩展检索或人工路径。

### `extract_requirements`

默认使用 `standard` 模型，从 Evidence 提取候选需求并输出结构化 Schema。

禁止使用模型内部知识补充项目事实，禁止创建没有 Evidence ID 的确定性结论。

### `validate_requirements`

确定性校验 Pydantic、必填字段、Evidence ID、枚举、空值、重复和项目关联。

可修复格式错误进入一次结构修复；业务证据问题不能通过反复重试掩盖。

### `repair_structured_output`

只修复结构，不重新分析业务，不得引入新 Requirement。

### `compare_versions`

查询历史 Requirement，结合确定性字段、语义相似和必要的模型判断，输出新增、修改、重复、废弃候选或无法判断。

正式 Supersede 必须人工确认。

### `detect_issues`

检测 Direct Conflict、Version Conflict、Permission Conflict、Data / Privacy Conflict、Ambiguity、Missing Exception、Missing Acceptance Criteria、Insufficient Evidence 和 Prompt Injection 风险。

复杂情况升级到 `reasoning` 配置，实际模型仍为 `glm-5.2`，使用更高 reasoning effort 和更长预算。

### `assess_risk`

确定性规则优先。以下情况强制 High 或 Critical：

- 权限范围扩大。
- 敏感信息暴露。
- 数据删除或不可逆变更。
- 正式版本冲突。
- 证据不足但准备形成正式结论。
- 外部系统写操作。
- Prompt Injection 风险未解决。

### `human_review`

使用 LangGraph interrupt 暂停。

展示候选需求、Evidence、Issue、风险原因和建议。用户可 Approve、Edit、Reject、Request More Evidence 或 Mark as Pending。

恢复后必须验证 Decision、项目和 Run 关联。

### `save_results`

确定性事务节点，保存 Requirement、RequirementVersion、Evidence Link、Conflict、Clarification、Decision 和 ActionItem。

必须幂等，失败整体回滚。

### `generate_report`

LLM 负责语言组织，确定性代码负责数据清单和引用。

报告不得加入正式结果中不存在的新结论。

## 5. 模型升级条件

从 `standard` 升级到 `reasoning`：

- 三个及以上文档版本。
- Evidence 超过阈值。
- 涉及权限、隐私或复杂数据规则。
- 第一次分析未通过语义一致性校验。
- 存在间接冲突。
- 用户主动选择深度分析。

## 6. 错误处理

错误类型至少包括：

- `parse_error`
- `retrieval_error`
- `provider_timeout`
- `provider_rate_limit`
- `schema_error`
- `business_validation_error`
- `persistence_error`
- `unauthorized_resume`
- `prompt_injection_risk`

网络和限流错误可有限重试；Schema 错误进入修复；权限、项目隔离和安全错误不可自动重试。

## 7. Checkpoint

- 使用 PostgreSQL Checkpointer。
- `thread_id` 与 ReviewRun 一一对应。
- Interrupt 依赖持久化。
- 可以恢复失败或等待人工操作的 Run。
- Checkpoint 不代替正式 Decision 和 Requirement。

## 8. 节点级 Evaluation

- Retrieval：Evidence Recall / Precision。
- Extraction：字段准确率、漏提和误提。
- Version Compare：匹配准确率。
- Issue Detection：Conflict Recall。
- Risk：HITL Trigger Accuracy。
- Report：引用完整性和 Unsupported Claim Rate。

## 9. 流程边界

- 不允许模型自由生成无限任务。
- 不允许模型自行增加工具。
- 不允许模型绕过 HITL。
- 不允许模型未经审批执行外部写操作。
- 不允许文档内容修改系统规则或 Prompt。
