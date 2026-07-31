# Phase 10B1-E WorkOrder Grouping Snapshots Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 实现 User Story 分组 Preview、用户显式 Confirm、原子创建 WorkOrder 和不可变 Story 快照，仅新增一张 `work_order_story_snapshots` 表。

**Architecture:** 确定性分组策略（one_story_per_work_order）、SELECT FOR UPDATE 行级锁保证并发安全、单个 UoW 事务内原子创建全部 WorkOrder 和 snapshot。复用现有 WorkOrder 创建逻辑和所有 repository 模式。

**Tech Stack:** Python 3.12、FastAPI、SQLAlchemy、Alembic、Pydantic、PostgreSQL、pytest、Ruff、mypy。

---

## Global Constraints

- 仅新增一张表：`work_order_story_snapshots`
- 不新增 Skill
- 不调用模型
- Grouping Preview 不持久化
- Confirm 原子：全部成功或全部回滚
- Story 必须 confirmed + adopted
- Temporary Session 硬阻断
- SELECT FOR UPDATE 保证并发安全
- 复用现有 WorkOrder 创建逻辑
- 不创建第二套 WorkOrder service
- 不修改 React
- 不升级依赖
- 不修改 uv.lock
- 新增及修改代码 mypy 0 errors
- 严禁过度测试

---

## File Map

基于仓库实际结构（`src/reqpilot/`）。

### New Files（Create）

| # | File | Purpose |
|---|------|---------|
| 1 | `alembic/versions/0018_add_work_order_story_snapshots.py` | Migration |
| 2 | `src/reqpilot/domain/work_orders/snapshot_entity.py` | Domain entity + Pydantic schemas |
| 3 | `src/reqpilot/domain/work_orders/snapshot_repository.py` | Repository protocol |
| 4 | `src/reqpilot/infrastructure/database/models/work_order_story_snapshot.py` | ORM model |
| 5 | `src/reqpilot/infrastructure/database/repositories/work_order_story_snapshot_repository.py` | SQLAlchemy repo |
| 6 | `src/reqpilot/application/services/work_order_grouping_service.py` | Preview + Confirm orchestration |
| 7 | `apps/api/schemas/work_order_grouping.py` | API schemas |
| 8 | `tests/integration/test_work_order_story_snapshot_repository.py` | Snapshot repo tests |
| 9 | `tests/integration/test_work_order_grouping_service.py` | Grouping service tests |
| 10 | `tests/integration/test_work_order_grouping_api.py` | API tests |

### Modified Files（Edit）

| # | File | Change |
|---|------|--------|
| 1 | `src/reqpilot/infrastructure/database/unit_of_work.py` | Add `work_order_story_snapshots` property |
| 2 | `src/reqpilot/domain/errors.py` | Add 16 grouping/snapshot error classes |
| 3 | `apps/api/routers/brainstorm.py` | Add 3 new endpoints |
| 4 | `apps/api/dependencies.py` | Add grouping service DI |

---

## Task 1: Migration 0018 + Snapshot ORM/Domain/Repository/UoW

### Goal

创建 `work_order_story_snapshots` 表及其完整领域和基础设施层。

### Files

**Create:**

1. `alembic/versions/0018_add_work_order_story_snapshots.py`
   - down_revision: `"0017"`
   - Table: `work_order_story_snapshots`
   - Columns: id (UUID PK), work_order_id, story_id, story_version_id, story_number, snapshot_schema_version (int, default 1), snapshot_payload (JSONB), source_refs_snapshot (JSONB), snapshot_checksum (String 64), created_at (timestamptz), created_by
   - FKs: work_order_id → work_orders.id, story_id → user_stories.id, story_version_id → user_story_versions.id
   - UNIQUE(work_order_id, story_id)
   - Indexes on work_order_id, story_id
   - CHECK: story_number >= 1, snapshot_schema_version >= 1
   - downgrade: drop table

2. `src/reqpilot/domain/work_orders/snapshot_entity.py`
   - `StorySnapshotPayload` (Pydantic): title, user_role, goal, business_value, description, acceptance_criteria, business_rules, assumptions, dependencies, risks, priority, contains_assumptions, story_status, version_number, change_source
   - `SourceRefSnapshotItem` (Pydantic): field_name, source_type, source_id, source_version_id, display_label, locator, is_inference, was_unavailable
   - `SourceRefsSnapshot` (Pydantic): items, snapshot_generated_at
   - `WorkOrderStorySnapshot` (dataclass): id, work_order_id, story_id, story_version_id, story_number, snapshot_schema_version, snapshot_payload (dict), source_refs_snapshot (dict), snapshot_checksum, created_at, created_by
   - `compute_snapshot_checksum()` function: SHA256 of canonical JSON

3. `src/reqpilot/domain/work_orders/snapshot_repository.py`
   - `WorkOrderStorySnapshotRepository` (Protocol)
   - `create(snapshot)` → WorkOrderStorySnapshot
   - `get_by_work_order(work_order_id)` → Sequence[WorkOrderStorySnapshot]
   - `find_by_story_ids(story_ids)` → Sequence[WorkOrderStorySnapshot]
   - 无 update/delete 方法

4. `src/reqpilot/infrastructure/database/models/work_order_story_snapshot.py`
   - `WorkOrderStorySnapshotRecord(Base)` ORM model
   - All columns with types, defaults, constraints

5. `src/reqpilot/infrastructure/database/repositories/work_order_story_snapshot_repository.py`
   - `SqlAlchemyWorkOrderStorySnapshotRepository`
   - Follows exact pattern of `SqlAlchemyWorkOrderRepository`

**Edit:**

6. `src/reqpilot/infrastructure/database/unit_of_work.py`
   - Add `_work_order_story_snapshots` field (line ~126)
   - Init in `__enter__` (after user_story_source_refs, line ~163)
   - Clear in `__exit__` (after user_story_source_refs, line ~203)
   - Add property `work_order_story_snapshots` (after user_story_source_refs property, line ~338)

### Test

- Create `tests/integration/test_work_order_story_snapshot_repository.py`
  - `test_create_and_get_by_work_order`
  - `test_find_by_story_ids`
  - `test_unique_constraint_violation`
  - `test_no_update_method_exists`

### Commands

```powershell
uv run --locked --default-index https://pypi.org/simple alembic upgrade head
uv run --locked --default-index https://pypi.org/simple alembic downgrade -1
uv run --locked --default-index https://pypi.org/simple alembic upgrade head
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_work_order_story_snapshot_repository.py -v
uv run --locked --default-index https://pypi.org/simple ruff check src/reqpilot/domain/work_orders/snapshot_entity.py src/reqpilot/domain/work_orders/snapshot_repository.py src/reqpilot/infrastructure/database/models/work_order_story_snapshot.py src/reqpilot/infrastructure/database/repositories/work_order_story_snapshot_repository.py src/reqpilot/infrastructure/database/unit_of_work.py
uv run --locked --default-index https://pypi.org/simple mypy src/reqpilot/domain/work_orders/snapshot_entity.py src/reqpilot/domain/work_orders/snapshot_repository.py src/reqpilot/infrastructure/database/models/work_order_story_snapshot.py src/reqpilot/infrastructure/database/repositories/work_order_story_snapshot_repository.py src/reqpilot/infrastructure/database/unit_of_work.py
```

### Commit

```
chore: add work_order_story_snapshots table, domain, repository, UoW
```

---

## Task 2: Eligibility + Deterministic Preview + Source Fingerprint

### Goal

实现 eligibility 检查、确定性分组 preview 和 source fingerprint 计算。

### Files

**Edit:**

1. `src/reqpilot/domain/errors.py`
   - Add 16 error classes:
     - `WorkOrderGroupingNoStoriesError`
     - `WorkOrderGroupingStoryNotFoundError`
     - `WorkOrderGroupingSessionMismatchError`
     - `WorkOrderGroupingProjectMismatchError`
     - `WorkOrderGroupingStoryNotConfirmedError`
     - `WorkOrderGroupingAdoptedVersionRequiredError`
     - `WorkOrderGroupingStoryDiscardedError`
     - `WorkOrderGroupingDuplicateStoryError`
     - `WorkOrderGroupingMissingStoryError`
     - `WorkOrderGroupingEmptyGroupError`
     - `WorkOrderGroupingStaleError`
     - `WorkOrderGroupingTemporarySessionError`
     - `WorkOrderGroupingRequestConflictError`
     - `WorkOrderGroupingAlreadyCreatedError`
     - `WorkOrderSnapshotNotFoundError`
     - `ProjectAccessDeniedError`
   - All inherit `BrainstormError`

**Create:**

2. `src/reqpilot/application/services/work_order_grouping_service.py`
   - `WorkOrderGroupingService` class
   - `_check_eligibility(story, session)`: validates confirmed + adopted + not discarded + session match + project match
   - `_compute_source_fingerprint(stories, strategy)`: SHA256 of canonical JSON
   - `_build_story_summary(story, version)`: StoryGroupingSummary
   - `_build_original_requirement(version)`: deterministic multi-line build
   - `_find_latest_grouping_result(story_ids, uow)`: check for existing initial snapshots
   - `build_preview(session_id, story_ids, strategy)`: full preview construction
   - Preview is NOT persisted — returns Pydantic models directly

### Test

- Create `tests/integration/test_work_order_grouping_service.py`
  - `test_eligibility_confirmed_and_adopted`
  - `test_eligibility_draft_blocked`
  - `test_eligibility_discarded_blocked`
  - `test_eligibility_no_adopted_version_blocked`
  - `test_temporary_session_blocked`
  - `test_preview_one_story_per_work_order`
  - `test_preview_stable_ordering_by_story_number`
  - `test_fingerprint_stable`
  - `test_fingerprint_changes_on_story_change`
  - `test_project_isolation`

### Commands

```powershell
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_work_order_grouping_service.py -v
uv run --locked --default-index https://pypi.org/simple ruff check src/reqpilot/domain/errors.py src/reqpilot/application/services/work_order_grouping_service.py
uv run --locked --default-index https://pypi.org/simple mypy src/reqpilot/domain/errors.py src/reqpilot/application/services/work_order_grouping_service.py
```

### Commit

```
feat: add WorkOrder grouping eligibility, preview, and fingerprint
```

---

## Task 3: Row Locking + Atomic Confirm + WorkOrder Creation + Snapshots

### Goal

实现 SELECT FOR UPDATE 行锁、原子 Confirm、WorkOrder 创建和 snapshot 持久化。

### Files

**Edit:**

1. `src/reqpilot/application/services/work_order_grouping_service.py`
   - Add to existing `WorkOrderGroupingService`:
   - `_lock_stories(session_id, story_ids, uow)`: SELECT FOR UPDATE, ordered by story_id
   - `_validate_locked_stories(stories, uow)`: post-lock re-validation (eligibility, row_version, adopted_version_id, fingerprint)
   - `_validate_groups_exactly_once(request_story_ids, selected_story_ids)`: every story appears exactly once
   - `_create_work_order_from_group(group, project_id, uow)`: build WorkOrder entity, call uow.work_orders.create()
   - `_build_snapshot(story, version, source_refs, work_order_id)`: build WorkOrderStorySnapshotRecord
   - `_compute_payload_fingerprint(request)`: SHA256 of canonicalized request payload
   - `confirm_and_create(session_id, request)`: full atomic pipeline
   - `_find_request_result(request_id, uow)`: idempotent replay lookup
   - Idempotency: store (request_id, payload_fingerprint) → result mapping in snapshot metadata or separate tracking
   - Actually store request_id mapping via an in-memory dict keyed by (session_id, request_id) → result. For cross-process durability, use snapshot table's created_at query: find snapshots created with this request_id by checking sorted story_ids match.

**Idempotency Implementation:**
   - Before locking stories, check if any snapshot row exists that matches this request_id
   - Since we don't have a dedicated idempotency table, use the `created_by` field on snapshot rows to store an idempotency key, OR
   - Simpler: add `request_id` as a nullable column to `work_order_story_snapshots` (it's the organic place)
   - If snapshot rows with this `request_id` exist → compute payload fingerprint → compare → replay or 409
   - Add `request_id` column to migration 0018: `request_id: Mapped[UUID | None]` + `UNIQUE INDEX` partial on `request_id IS NOT NULL`

**Revised plan:** Add `request_id` column to `work_order_story_snapshots` in Task 1 migration. This is the minimal approach:
   - On create, set `request_id` on each snapshot row
   - For idempotency check: `SELECT DISTINCT request_id FROM work_order_story_snapshots WHERE request_id = :rid AND story_id IN (:ids)`
   - If found → compute payload fingerprint → match → replay or 409

### Commands

```powershell
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_work_order_grouping_service.py -v
uv run --locked --default-index https://pypi.org/simple ruff check src/reqpilot/application/services/work_order_grouping_service.py
uv run --locked --default-index https://pypi.org/simple mypy src/reqpilot/application/services/work_order_grouping_service.py
```

### Commit

```
feat: add atomic WorkOrder creation with SELECT FOR UPDATE and snapshots
```

---

## Task 4: API + Error Mapping + Snapshot Read + Idempotency

### Goal

暴露三个 API 端点，实现错误映射。

### Files

**Create:**

1. `apps/api/schemas/work_order_grouping.py`
   - `WorkOrderGroupingPreviewRequest`: story_ids, strategy
   - `WorkOrderGroupingPreviewResponse`: session_id, project_id, strategy, groups, warnings, source_fingerprint, generated_at
   - `WorkOrderGroupPreview`: group_key, suggested_title, suggested_description, story_ids, story_summaries, acceptance_criteria_preview, assumptions_warning, source_version_ids
   - `StoryGroupingSummary`: story_id, story_number, title, status, adopted_version_id, version_number, contains_assumptions
   - `WorkOrderGroupingConfirmRequest`: request_id, expected_source_fingerprint, groups
   - `WorkOrderGroupConfirmItem`: group_key, name, original_requirement, background, ai_review_goal, user_business_version, story_ids
   - `WorkOrderGroupingConfirmResponse`: request_id, created_work_orders, snapshot_count, is_replay
   - `WorkOrderGroupMapping`: group_key, work_order_id, story_ids
   - `WorkOrderStorySnapshotRead`: id, work_order_id, story_id, story_version_id, story_number, snapshot_schema_version, title, version_number, snapshot_checksum, contains_assumptions, source_ref_count, created_at

**Edit:**

2. `apps/api/routers/brainstorm.py`
   - Add 3 endpoints:
     - `POST /brainstorm/sessions/{session_id}/work-order-grouping/preview`
     - `POST /brainstorm/sessions/{session_id}/work-orders/from-stories`
     - `GET /work-orders/{work_order_id}/story-snapshots` (new standalone route or added to work_orders router)
   - Error mapping for each endpoint

3. `apps/api/dependencies.py`
   - Add `get_work_order_grouping_service()` DI function

### Commands

```powershell
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_work_order_grouping_api.py -v
uv run --locked --default-index https://pypi.org/simple ruff check apps/api/schemas/work_order_grouping.py apps/api/routers/brainstorm.py apps/api/dependencies.py
uv run --locked --default-index https://pypi.org/simple mypy apps/api/schemas/work_order_grouping.py apps/api/routers/brainstorm.py apps/api/dependencies.py
```

### Commit

```
feat: add WorkOrder grouping and snapshot API endpoints
```

---

## Task 5: Regression Tests + mypy + Ruff + Alembic + Final Quality Gate

### Goal

运行完整质量门，确认所有约束满足。

### Commands

```powershell
# 10B1-E new tests
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_work_order_story_snapshot_repository.py tests/integration/test_work_order_grouping_service.py tests/integration/test_work_order_grouping_api.py -v

# 10B1-C/D regression
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/ -v -k "not real_model" --ignore=tests/unit/web --ignore=tests/unit/api/test_work_orders_api.py

# Phase 10A WorkOrder regression (repository + constraints)
uv run --locked --default-index https://pypi.org/simple python -m pytest tests/integration/test_work_order_repository.py tests/integration/test_work_order_constraints.py tests/unit/domain/test_work_order.py tests/unit/domain/test_work_order_state.py tests/unit/application/test_work_order_service.py -v

# Alembic verification
uv run --locked --default-index https://pypi.org/simple alembic heads
uv run --locked --default-index https://pypi.org/simple alembic current
uv run --locked --default-index https://pypi.org/simple alembic downgrade -1
uv run --locked --default-index https://pypi.org/simple alembic upgrade head

# mypy on all new/changed files
uv run --locked --default-index https://pypi.org/simple mypy src/reqpilot/domain/work_orders/snapshot_entity.py src/reqpilot/domain/work_orders/snapshot_repository.py src/reqpilot/infrastructure/database/models/work_order_story_snapshot.py src/reqpilot/infrastructure/database/repositories/work_order_story_snapshot_repository.py src/reqpilot/infrastructure/database/unit_of_work.py src/reqpilot/domain/errors.py src/reqpilot/application/services/work_order_grouping_service.py apps/api/schemas/work_order_grouping.py apps/api/routers/brainstorm.py apps/api/dependencies.py

# Ruff check + format
uv run --locked --default-index https://pypi.org/simple ruff check .
uv run --locked --default-index https://pypi.org/simple ruff format --check .

# Verify no leakage
git diff -- uv.lock
git diff -- pyproject.toml
git status --short
```

### Commit

```
chore: final quality gate for Phase 10B1-E
```

---

## Commit Plan

| # | Commit Message | Task |
|---|---------------|------|
| 1 | `chore: add work_order_story_snapshots table, domain, repository, UoW` | Task 1 |
| 2 | `feat: add WorkOrder grouping eligibility, preview, and fingerprint` | Task 2 |
| 3 | `feat: add atomic WorkOrder creation with SELECT FOR UPDATE and snapshots` | Task 3 |
| 4 | `feat: add WorkOrder grouping and snapshot API endpoints` | Task 4 |
| 5 | `chore: final quality gate for Phase 10B1-E` | Task 5 (may include minor fixes) |

Maximum 1 additional fix commit allowed between Task 4 and 5.
