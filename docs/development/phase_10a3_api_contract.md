# Phase 10A-3 API Contract

> 来源：FastAPI router `apps/api/routers/work_orders.py` + Pydantic Schema `apps/api/schemas/work_order_review.py`。
> 最后更新：`467c810`

## Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/projects/{project_id}/work-orders/{work_order_id}/review-detail` | 人工审核详情 |
| POST | `/projects/{project_id}/work-orders/{work_order_id}/review-decisions` | 保存审核决定 |
| POST | `/projects/{project_id}/work-orders/{work_order_id}/complete-review` | 完成审核并记入登记表 |
| POST | `/projects/{project_id}/work-orders/{work_order_id}/retry-registration` | 重试失败登记 |
| GET | `/projects/{project_id}/work-orders/{work_order_id}/registration-result` | 登记结果摘要 |

Router prefix: `/projects/{project_id}/work-orders`

## Request/Response Schemas

### POST /review-decisions — Request

```json
{
  "submission_id": "uuid",
  "actor_id": "string|null",
  "decisions": [
    {
      "requirement_id": "uuid",
      "decision": "confirmed|confirmed_after_edit|clarification_required|rejected",
      "edited_content": { ... },
      "clarification_note": "string|null",
      "rejection_reason": "string|null",
      "registry_action": "create_new|update_existing|no_longer_applicable|null",
      "target_requirement_id": "uuid|null",
      "comment": "string|null"
    }
  ]
}
```

### edited_content Schema (EditedContentSchema)

```json
{
  "title": "string (required, non-empty)",
  "description": "string|null",
  "requirement_type": "functional|business_rule|permission|non_functional|data|integration",
  "user_role": "string|null",
  "scenario": "string|null",
  "expected_behavior": "string|null",
  "business_rules": ["string"],
  "acceptance_criteria": ["string"],
  "risk_level": "low|medium|high|critical",
  "confidence": "float|null"
}
```

Response includes additional internal fields (EditedContentResponseSchema): `id`, `project_id`, `requirement_id`, `version_number`, `review_run_id`.

### POST /review-decisions — Response (201)

```json
{
  "accepted_count": 1,
  "idempotent": false,
  "work_order_status": "human_review_in_progress",
  "work_order_phase": "human_review"
}
```

### GET /review-detail — Response (200)

```json
{
  "phase": "human_review",
  "status": "human_review_in_progress",
  "current_review_run_id": "uuid|null",
  "ai_candidates": [
    {
      "requirement_id": "uuid",
      "origin_key": "string",
      "status": "draft|confirmed|rejected|...",
      "title": "string",
      "description": "string|null",
      "requirement_type": "string"
    }
  ],
  "saved_decisions": [
    {
      "requirement_id": "uuid",
      "decision": "string",
      "registry_action": "string|null",
      "target_requirement_id": "uuid|null",
      "clarification_note": "string|null",
      "rejection_reason": "string|null",
      "comment": "string|null",
      "edited_content": { ... },
      "decided_at": "ISO8601|null"
    }
  ]
}
```

### POST /complete-review / /retry-registration — Response (200)

```json
{
  "confirmed_count": 0,
  "confirmed_after_edit_count": 0,
  "clarification_required_count": 0,
  "rejected_count": 0,
  "create_new_count": 0,
  "update_existing_count": 0,
  "no_longer_applicable_count": 0,
  "failed_entries": [],
  "work_order_status": "completed",
  "work_order_phase": "requirement_registration"
}
```

### GET /registration-result — Response (200)

```json
{
  "phase": "requirement_registration",
  "status": "completed",
  "current_review_run_id": "uuid|null",
  "counts": {
    "confirmed": 0, "confirmed_after_edit": 0,
    "clarification_required": 0, "rejected": 0,
    "create_new": 0, "update_existing": 0, "no_longer_applicable": 0
  }
}
```

## Enums

| Enum | Values |
|------|--------|
| WorkOrderReviewDecisionType | confirmed, confirmed_after_edit, clarification_required, rejected |
| RegistryAction | create_new, update_existing, no_longer_applicable |
| RequirementType | functional, business_rule, permission, non_functional, data, integration |
| RiskLevel | low, medium, high, critical |
| WorkOrderPhase | document_preparation, ai_review, human_review, requirement_registration |
| WorkOrderStatus | draft, ai_review_queued, ai_review_running, ai_review_pending_confirmation, awaiting_human_review, human_review_in_progress, registration_in_progress, registration_failed, completed, cancelling, cancelled, cancel_failed |

## Error Codes

| Code | Condition |
|------|-----------|
| 404 | Project/WorkOrder/ReviewRun/Requirement 不存在或跨项目 |
| 409 | 非法状态转换、submission_id 冲突（payload 不同）、重复 candidate 决定 |
| 422 | 决定字段不完整、存在未决定候选、无效枚举值、ValueError |
| 503 | 必要依赖不可用 |

## Idempotency

- `submission_id` 幂等通过 `work_order_review_submissions` 表保证
- DB UNIQUE(project_id, work_order_id, review_run_id, submission_id)
- 相同 submission_id + 相同 payload fingerprint → 幂等返回
- 相同 submission_id + 不同 payload → 409 Conflict
- payload fingerprint: SHA-256 of canonical JSON (sorted by requirement_id)

## 正常业务流

1. WorkOrder phase=human_review, status=awaiting_human_review
2. POST review-decisions → status=human_review_in_progress
3. POST complete-review → 自动登记 → status=completed

## registration_failed 重试流

1. complete-review → 部分登记失败 → status=registration_failed
2. POST retry-registration → 仅重试失败条目 → status=completed

## React 接入注意点

- edited_content request: EditedContentSchema (业务字段)
- edited_content response: EditedContentResponseSchema (含内部字段)
- 所有枚举值使用 snake_case 字符串
- submission_id 由前端生成 UUID v4
- 同一批次的多条决定共享同一 submission_id
- 跨项目访问会被 404 拒绝

## 当前不支持的 Phase 10A-4 能力

- 重新评审 (re-review)
- 作废 (void)
- 编辑锁 (edit lock)
- row_version 并发控制
- 自动保存
- 生命周期 detail API
