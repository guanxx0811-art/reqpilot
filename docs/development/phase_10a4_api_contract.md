# Phase 10A-4 API Contract

> 来源：FastAPI router `apps/api/routers/work_orders.py`
> 最后更新：Phase 10A-4 后端验收修正完成

## New Endpoints

### Re-Review 与版本族

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/projects/{project_id}/work-orders/{work_order_id}/re-review` | 创建重新评审版本 |
| GET | `/projects/{project_id}/work-order-families/{family_id}/versions` | 版本族列表 |
| GET | `/projects/{project_id}/work-orders/{work_order_id}/previous-version-reference` | 上版只读快照 |

### Re-Review Request

```
POST /projects/{pid}/work-orders/{wid}/re-review
→ 201 Created: WorkOrderRead (new version)
→ 404: 源 WorkOrder 不存在
→ 409: 非 COMPLETED / 非当前有效版本 / 已有未完成版本
```

### Version Family

- `latest_workflow_version`: 最大版本号（含已作废）
- `current_effective_version`: 最近 COMPLETED 版本
- 同一 family 最多一个未完成版本（DB partial unique index）

### Previous Version Reference (GET, Read-only)

```json
{
  "source_work_order_id": "uuid",
  "source_workflow_version": 1,
  "source_name": "string",
  "source_user_business_version": "string|null",
  "source_phase": "string",
  "source_status": "completed",
  "source_original_requirement": "string",
  "source_background": "string|null",
  "source_ai_review_goal": "string|null"
}
```

### Void / Cancellation

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/projects/{project_id}/work-orders/{work_order_id}/void` | 安全作废 |
| GET | `/projects/{project_id}/work-orders/{work_order_id}/cancellation-status` | 取消状态 |

#### Void Rules

- DRAFT/QUEUED/IN_PROGRESS → CANCELLED
- RUNNING → CANCELLING (worker checkpoints)
- COMPLETED/CANCELLED → 409

### Edit Lock

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/projects/{project_id}/work-orders/{work_order_id}/edit-lock` | 获取编辑锁 |
| POST | `.../edit-lock/heartbeat` | 心跳续期 |
| DELETE | `.../edit-lock` | 释放锁 |
| GET | `.../edit-lock` | 查询锁状态 |

#### Lock Rules

- 同一 WorkOrder 最多一个活跃锁（DB partial UNIQUE）
- lock_token UUID，前端不可预测
- 10 分钟无 heartbeat 自动过期
- 不支持抢占
- COMPLETED/CANCELLED WorkOrder 不可获取锁

### row_version (Optimistic Concurrency)

- WorkOrder 写入时 `expected_row_version`
- 成功后 `row_version + 1`
- 不匹配 → 409 Conflict
- Migration 0013: column + CHECK(row_version >= 1)

### Error Codes

| Code | Condition |
|------|-----------|
| 404 | 不存在或跨项目 |
| 409 | 非法状态、重复操作、row_version 冲突、锁冲突 |
| 422 | 输入校验失败 |
| 503 | 依赖不可用 |

## React Integration Notes

- `row_version` 必须包含在写请求中
- 写操作前先获取编辑锁
- 编辑锁过期后需要重新获取
- 历史版本 `source_work_order_id != null` → 可以查询上版快照
- `workflow_version` / `family_id` 用于版本族导航
