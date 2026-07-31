# React Frontend API Gaps

> 记录前端迁移过程中发现的真实 API 缺口。不包含"前端尚未实现"的内容。

## 1. 需求类型（Requirement Type）结构化字段

**页面**: WorkOrder 详情阶段三 — 审核决策 "修改后确认"（confirmed_after_edit）

**当前 endpoint**: `PATCH /projects/{project_id}/work-orders/{work_order_id}/review-decisions`

**当前 EditedContentSchema**:
```json
{
  "title": "string",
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

**缺失能力**:
- 无类型专属结构化字段（如 `type_details` discriminated union）
- 无 `custom` / `other` 需求类型
- 无 `custom_type_name` 字段
- 无 `quality_attribute`、`target_metric`、`threshold`（非功能需求专用）
- 无 `resource`、`allowed_actions`、`constraints`（权限需求专用）
- 无 `external_system`、`integration_direction`、`interface_method`（集成需求专用）
- 无 `ai_suggested_type` 字段（前端使用 candidate.requirement_type 作为替代）
- 无 `final_requirement_type` 字段（前端使用 edited_content.requirement_type 作为替代）
- 无 `type_changed_by_human` 字段

**前端当前降级方式**:
- AI 建议类型：读取 `candidate.requirement_type`（来自 ReviewRun 候选）
- 最终类型：写入 `edited_content.requirement_type`
- 类型变更标记：前端根据 `edited_content.requirement_type !== candidate.requirement_type` 判断
- 非功能需求字段：使用 `scenario`（描述范围）+ `expected_behavior`（描述指标）+ `acceptance_criteria`
- 权限需求字段：使用 `user_role` + `scenario`（资源）+ `expected_behavior`（允许的操作）
- 集成需求字段：使用 `description` + `scenario` + `expected_behavior` + `acceptance_criteria`

**是否阻塞**: 否。所有字段通过现有 Schema 的通用字段变通实现，持久化正常。

**推荐后端结构**（建议）:
```json
{
  "ai_suggested_type": "functional|business_rule|...",
  "final_requirement_type": "functional|business_rule|...|custom",
  "type_changed_by_human": "boolean",
  "custom_type_name": "string|null",
  "type_details": {
    "functional": { "user_role": "...", "scenario": "...", "expected_behavior": "..." },
    "non_functional": { "quality_attribute": "...", "target_metric": "...", "threshold": "..." },
    "..."
  }
}
```

---

## 2. 需求登记表列表缺少 source_work_order_id

**页面**: 需求登记表（Requirement Registry）

**当前 endpoint**: `GET /projects/{project_id}/requirements`

**当前 RequirementSummaryResponse**:
- `id`, `project_id`, `origin_key`, `status`, `requirement_type`, `title`, `risk_level`, `current_version`, `created_at`

**缺失能力**: `source_work_order_id` 不在列表响应中，详情 Drawer 中的"查看来源工作单"导航为间接跳转（跳转到工作单列表而非具体工作单）。

**前端当前降级方式**: 列表页面不展示来源 WorkOrder；详情 Drawer 提供"查看来源工作单"按钮跳转到工作单列表。

**是否阻塞**: 否。

---

## 3. 需求历史版本

**页面**: 需求登记表详情 Drawer

**当前 endpoint**: `GET /projects/{project_id}/requirements/{requirement_id}`

**缺失能力**: 无需求历史版本 API。当前只返回 `current_version` 数字，无法获取历史 RequirementVersion 列表。

**前端当前降级方式**: 仅展示 `current_version` 数字，不展示历史版本列表和 superseded 关系。

**是否阻塞**: 否。

---

## 4. AI 结果编辑 response 未返回权威 row_version

**页面**: WorkOrder 详情阶段二 — AI 结果编辑

**当前 endpoint**: `PATCH /projects/{project_id}/work-orders/{work_order_id}/ai-reviews/{review_run_id}/results`

**缺失能力**: 成功响应 `{"status": "ok", "row_version": "<expected>"}` 仅回显前端传入的 `expected_row_version`，不是保存后的真实 `row_version`。

**前端当前降级方式**: 保存成功后通过 `refetch` WorkOrder detail 获取权威 `row_version`，在 refetch 完成前禁止下一次写入。

**推荐后端契约**: 写操作 response 中统一返回最新的 `row_version`（如 `WorkOrderRead` 中的实际值）。

**是否阻塞**: 否。

---

## 5. 人工审核决定 response 未返回 WorkOrder row_version

**页面**: WorkOrder 详情阶段三 — 人工审核决定保存

**当前 endpoint**: `POST /projects/{project_id}/work-orders/{work_order_id}/review-decisions`

**缺失能力**: `SubmitDecisionsResponse` 不包含 `row_version` 字段。

**前端当前降级方式**: 保存成功后通过 `refetch` WorkOrder detail 获取权威 `row_version`。

**推荐后端契约**: `SubmitDecisionsResponse` 增加 `row_version: int` 字段。

**是否阻塞**: 否。
