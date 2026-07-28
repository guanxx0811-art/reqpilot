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

## 2. 当前实现：P5-B4 三节点 Graph

P5-B4 已实现 LangGraph 三节点 primitive graph。P5-B5 将扩展 Issue 检测、风险评估和报告生成节点。

### ReviewWorkflowState

```python
class ReviewWorkflowState(TypedDict, total=False):
    workflow_execution_id: UUID
    project_id: UUID
    review_run_id: UUID
    review_run_status: str | None
    workflow_status: str | None
    decision_id: UUID | None
    safe_error_code: str | None
```

processing token、lease、完整业务输入和敏感内容不得写入 checkpoint state。大对象通过 `WorkflowRuntimeContext`（frozen dataclass，processing_token repr=False）传递。

### Graph 拓扑

```text
START
  └─ route_by_business_state（确定性路由）
       ├─ RUNNING → execute_review_run
       ├─ AWAITING_REVIEW → human_review
       └─ 其他 → END

execute_review_run → human_review → finalize → END
```

### 节点职责

**execute_review_run**：闭包注入 `ExecuteReviewRunService`。完整执行：

1. 入口 renew（ReviewRun execution lease）。
2. `PrepareReviewEvidenceService`：加载 ReviewRun source → retrieval → Evidence 持久化。
3. `ExtractRequirementCandidatesService`：Prompt Builder → ModelGateway STANDARD → Candidate Catalog。
4. `PersistRequirementCandidatesService.execute_claimed`：事务内 fence + Requirement/Version/link 持久化。
5. `ensure_awaiting_review`：原子幂等转换 ReviewRun → AWAITING_REVIEW。
6. 返回 `{review_run_status: "awaiting_review", workflow_status: "awaiting_human"}`。

**human_review**：`interrupt(payload)` 暂停，payload 仅含冻结四字段（`workflow_execution_id`、`project_id`、`review_run_id`、`status`）。通过 `Command(resume={decision_id, resulting_status})` 恢复。恢复后返回 `{decision_id, review_run_status: "completed", workflow_status: "completed"}`。

**finalize**：控制收敛节点，无数据库写操作，返回空 patch `{}`。

### Interrupt / Resume Contract

- interrupt payload：`{"workflow_execution_id": str, "project_id": str, "review_run_id": str, "status": "awaiting_review"}`
- resume payload：`{"decision_id": str(UUID), "resulting_status": "completed"}`
- 恢复时验证 decision_id 为合法 UUID，resulting_status 必须为 `"completed"`。

### Decision Bridge

`ApplyHumanReviewDecisionService`（原子人工审核终结）：

1. submission_id 幂等检查。
2. SELECT FOR UPDATE 锁定 AWAITING_HUMAN WorkflowExecution。
3. 创建 ReviewDecision（approve/reject）。
4. ReviewRun：AWAITING_REVIEW → RUNNING（新 token）→ COMPLETED。
5. WorkflowExecution：AWAITING_HUMAN → COMPLETED（generation +1）。
6. checkpoint sync claim + 三阶段 recovery → ENSURE_TERMINAL。

### Checkpoint Recovery

三阶段：

1. **Phase 1（短业务事务）**：claim sync lease + 读取 execution/decision DTO → commit。
2. **Phase 2（PostgresSaver I/O）**：不持有业务 UoW，执行 graph rebuild/resume。
3. **Phase 3（CAS mark）**：新业务事务，四字段 CAS（generation + sync_token + worker + expected_status）标记 synchronized。

三个恢复动作：

- `REBUILD_AND_INTERRUPT`：AWAITING_HUMAN，checkpoint 缺失或不兼容 → 重建 execute_review_run → human_review interrupt。
- `ENSURE_TERMINAL`：COMPLETED + 存在真实 ReviewDecision → resume 或重建后 resume 到 terminal。
- `REBUILD_TERMINAL`：COMPLETED + 无 ReviewDecision → 直接写入 terminal state。

### Retry 不重复 Requirement

`PersistRequirementCandidatesService` 通过 review-run-scoped `origin_key`（决定性 SHA-256 fingerprint）实现幂等：

- 首次执行：`INSERT` Requirement + Version + Evidence links。
- 恢复重执行：`find_by_origin_key` 复用已有记录，完整 version snapshot + link set equality 确认。
- 任一不同 → `ConflictError`，不静默合并。

## 3. P5-B5 扩展计划（尚未实现）

以下节点属于 P5-B5 或更晚范围，当前 graph 不包含：

### detect_issues（待 P5-B5）

检测 Direct Conflict、Version Conflict、Permission Conflict、Data/Privacy Conflict、Ambiguity、Missing Exception、Missing Acceptance Criteria、Insufficient Evidence 和 Prompt Injection 风险。

复杂情况升级到 `reasoning` 配置，实际模型仍为 `glm-5.2`。

### assess_risk（待 P5-B5）

确定性规则优先。以下情况强制 High 或 Critical：

- 权限范围扩大。
- 敏感信息暴露。
- 数据删除或不可逆变更。
- 正式版本冲突。
- 证据不足但准备形成正式结论。
- 外部系统写操作。
- Prompt Injection 风险未解决。

### save_results（待 P5-B5）

确定性事务节点，保存 Issue、Decision（结果实体）、ActionItem 和 ModelCall 记录。必须幂等，失败整体回滚。

### generate_report（待 P5-B5）

LLM 负责语言组织，确定性代码负责数据清单和引用。报告不得加入正式结果中不存在的新结论。

## 4. 模型升级条件（P5-B5+）

从 `standard` 升级到 `reasoning`：

- 三个及以上文档版本。
- Evidence 超过阈值。
- 涉及权限、隐私或复杂数据规则。
- 第一次分析未通过语义一致性校验。
- 存在间接冲突。
- 用户主动选择深度分析。

## 5. 错误处理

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

## 6. Checkpoint

- PostgresSaver 管理 durable checkpoint（控制平面，可重建）。
- `thread_id` = `review:{project_id}:{workflow_execution_id}:{checkpoint_generation}`。
- `checkpoint_ns` = `""`。
- generation 变更时 thread_id 变更，实现不同 attempt 的 checkpoint 隔离。
- Interrupt 依赖持久化；可以恢复失败或等待人工操作的 Run。
- Checkpoint 不代替正式 Decision 和 Requirement。

## 7. 节点级 Evaluation（P5-B5+）

- Retrieval：Evidence Recall / Precision。
- Extraction：字段准确率、漏提和误提。
- Version Compare：匹配准确率。
- Issue Detection：Conflict Recall。
- Risk：HITL Trigger Accuracy。
- Report：引用完整性和 Unsupported Claim Rate。

## 8. 流程边界

- 不允许模型自由生成无限任务。
- 不允许模型自行增加工具。
- 不允许模型绕过 HITL。
- 不允许模型未经审批执行外部写操作。
- 不允许文档内容修改系统规则或 Prompt。
