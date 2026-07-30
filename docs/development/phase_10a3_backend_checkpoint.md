# Phase 10A-3 Backend Checkpoint

> 封板 commit: `467c810`
> 状态: 后端完成，API 契约冻结

## Commits

| Commit | Description |
|--------|-------------|
| `b7c4dce` | feat: add work order human review decisions |
| `0aef2bb` | feat: register reviewed requirements |
| `c8a9c30` | fix: enforce human review submission idempotency |
| `ff8071a` | fix: complete human review API and version handling |
| `467c810` | fix: harden human review submission and API contracts |

## Migrations

| Revision | Description |
|----------|-------------|
| 0010 | work_order_review_decisions table |
| 0011 | payload_fingerprint column |
| 0012 | work_order_review_submissions table (batch idempotency) |

## API Endpoints

| Method | Path | Purpose |
|--------|------|---------|
| GET | `.../review-detail` | AI 候选 + 已保存决定 + edited_content |
| POST | `.../review-decisions` | 保存部分/全部决定（submission_id 幂等）|
| POST | `.../complete-review` | 完成审核并自动登记 |
| POST | `.../retry-registration` | 重试失败登记 |
| GET | `.../registration-result` | 登记结果摘要 |

Full path prefix: `/projects/{project_id}/work-orders/{work_order_id}/`

## API Contract

`docs/development/phase_10a3_api_contract.md` — 完整 request/response schema、枚举、错误码、幂等语义。

## Idempotency Model

- **Batch-level**: `work_order_review_submissions` 表，UNIQUE(project_id, work_order_id, review_run_id, submission_id)
- **Per-candidate**: `work_order_review_decisions` 表，UNIQUE(project_id, work_order_id, review_run_id, requirement_id)
- **Fingerprint**: SHA-256 of canonical JSON (sorted by requirement_id)
- **Semantics**: same fingerprint → idempotent return; different fingerprint → 409 Conflict

## edited_content Contract

- Request: `EditedContentSchema` (Pydantic, extra="forbid", all RequirementVersion business fields)
- Response: `EditedContentResponseSchema` (includes internal fields for round-trip)
- Domain bridge: `EditedContentSnapshot` (internal JSONB serialization)
- Full round-trip verified

## Test Coverage

- Domain unit: 15 tests
- Repository integration: 9 tests
- Service integration: 6 tests
- Version selection regression: 1 test
- API TestClient: 16 tests
- **Total: 47 tests**

## React Accessible

- All 5 endpoints with stable schemas
- Typed edited_content (not generic dict)
- Submission idempotency via UUID
- Clear error codes (404/409/422/503)

## Non-10A-3 Scope

- Re-review / versioning (10A-4)
- Void / cancellation (10A-4)
- Edit locking (10A-4)
- Auto-save (10A-4)
- Lifecycle detail API (10A-4)
- Streamlit / React UI
