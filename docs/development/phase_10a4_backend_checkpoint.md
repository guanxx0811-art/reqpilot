# Phase 10A-4 Backend Checkpoint

> 状态: Phase 10A-4 后端已完成。等待 React 接入与 Phase 10A-5 联合验收。

## Commits

| Commit | Description |
|--------|-------------|
| `7f9990f` | feat: add work order re-review versioning |
| `e890ae3` | feat: add safe work order voiding |
| `bc8d476` | feat: add work order edit locking infrastructure |
| `2af9c70` | feat: complete work order edit lock and concurrency |
| `30d57a8` | docs: seal phase 10A-4 backend contracts |
| `c99ea49` | fix: complete work order lifecycle concurrency and recovery |
| `fad9996` | fix: close phase 10A-4 lifecycle verification gaps |

## Migrations

| Revision | Description |
|----------|-------------|
| 0013 | row_version + work_order_edit_locks table |
| 0014 | work_order_save_requests table (request_id idempotency) |

## Implemented

### Re-Review
- [x] POST re-review (COMPLETED current effective only)
- [x] DB partial UNIQUE: one unfinished per family
- [x] workflow_version monotonic
- [x] Family versions listing
- [x] Previous version read-only snapshot (expanded: AI results, decisions)

### Void
- [x] DRAFT/QUEUED/IN_PROGRESS → CANCELLED
- [x] RUNNING → CANCELLING (worker checkpoints)
- [x] COMPLETED/CANCELLED blocked
- [x] Cancellation status query

### Edit Lock
- [x] work_order_edit_locks table (Migration 0013)
- [x] EditLockService: acquire/get/heartbeat/release
- [x] API: POST/GET/POST-heartbeat/DELETE
- [x] Partial UNIQUE: one active lock per WorkOrder
- [x] Same client_session_id re-entry
- [x] Other session 409
- [x] Expired lock takeover
- [x] Terminated WorkOrder blocked
- [x] DB-level concurrency (partial UNIQUE index)

### Row Version
- [x] row_version on work_orders + increment on update
- [x] WorkOrderRead includes row_version
- [x] DocumentPreparationUpdate accepts expected_row_version, lock_token, request_id
- [x] Transitional: lock optional, will enforce with React integration

### Worker Cancellation
- [x] Checkpoint 1: before claim (CANCELLING → skip)
- [x] Checkpoint 2: before writing candidates (CANCELLING → skip)
- [x] Cancelled execution not claimable
- [x] Worker safe stop preserves data

### Previous Version Reference (Expanded)
- [x] Basic WorkOrder info
- [x] Document preparation snapshot
- [x] AI results (candidates)
- [x] Human review decisions
- [x] Read-only, no mutation

### Lifecycle Detail
- [x] GET /lifecycle endpoint
- [x] is_latest_version / is_current_effective_version
- [x] has_unfinished_version / unfinished_work_order_id
- [x] can_edit / can_re_review / can_void
- [x] Stage permissions per phase
- [x] previous_version_reference_available

### Auto-Save Backend Contract
- [x] DocumentPreparationUpdate supports request_id, expected_row_version, lock_token
- [x] Save does not advance phase
- [x] Save does not create ReviewRun/WorkflowExecution
- [x] 2-second timer is frontend responsibility

## Test Coverage

- Edit lock + concurrency: 8 tests
- Row version + lock: 3 tests
- Request idempotency: 2 tests
- Worker cancellation: 2 tests
- Lifecycle + prev-ref: 2 tests
- Re-review: 7 tests
- Void: 6 tests
- Phase 10A-3 core chain: 6 tests
- Phase 10A-3 API: 16 tests
- **Final: Phase 10A-4: 19 + 13 = 32 tests, Phase 10A-3: 6 + 16 = 22 tests**
- **All: 54 tests passed, 0 failed, 0 errors, 0 skipped, 0 deselected**

## Known Limitations

- lock_token enforcement is transitional (optional in write APIs)
- Worker cancellation checkpoints integrated in fake worker only
- Production ReviewWorkflowService not yet connected to cancellation

## Non-Scope

- React UI / Streamlit UI
- AI assistant
- Full pytest (Phase 10A-5)
- Browser UAT
