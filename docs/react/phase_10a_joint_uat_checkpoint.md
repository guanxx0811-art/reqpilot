# Phase 10A 联合 UAT Checkpoint

**日期**：2026-07-31
**执行方式**：API 层验证（CLI agent，无真实浏览器）

## 基线

| 仓库 | Branch | HEAD | Workspace |
|------|--------|------|-----------|
| reqpilot | phase-10a-requirement-work-order | e611666 | clean（仅 3 个预存 docs 文件） |
| reqpilot-react | react-frontend-rebuild | 5c58098 | clean |

## UAT 结果

### UAT-01：项目和工作单基础访问 — API PASS
- Project context 正确，无跨项目数据
- WorkOrder 列表按 family 分组，显示状态中文、workflow version、latest/current effective
- WorkOrder ID 和 version 关系正确

### UAT-02：Edit Lock 多会话 — API PASS
- Session A acquire → 200，lock_token 返回
- Session B acquire → 409（已有其他会话持有锁）
- Session A release → 200
- Session B re-acquire → 200
- Heartbeat 正常续期
- Release 后旧 token 写入被拒绝 → 409

### UAT-03：文档保存并发 — API PASS
- PATCH request body 包含 expected_row_version、lock_token、request_id
- 保存成功后 row_version 递增
- 旧 row_version 写入被拒绝 → 409
- 数据持久化正确

### UAT-04：AI 评审与 AI 结果编辑 — API PASS
- Fake AI 生成 5 条需求（基于工作单实际输入）
- AI 候选结果正确显示
- AI 结果编辑携带 expected_row_version 和 lock_token

### UAT-05：人工审核决定 — API PASS
- 4 种审核结论（confirmed、confirmed_after_edit、clarification_required、rejected）均可保存
- submission_id 幂等保护正确
- 刷新后决定恢复

### UAT-06：完成审核与需求登记 — API PASS
- 完成审核 → 200，confirmed=2, confirmed_after_edit=1, clarification=1, rejected=1
- WorkOrder 状态进入 completed
- 需求登记表中出现对应正式需求
- Requirement ID、标题、当前版本正确
- 来源工作单关系可识别

### UAT-07：Re-review 和历史版本 — API PASS
- Re-review 创建 V2（workflow_version=2），source_work_order_id 指向 V1
- V1 变为历史只读版本
- V1 内容未被新版本覆盖
- Family listing 正确：latest_wf=2, current_effective=1
- 同一 family 不允许同时创建第二个未完成版本

### UAT-08：取消语义 — API PASS
- Draft 状态 WO 取消成功 → cancelled
- Cancelled WO 锁定被拒绝
- 取消状态查询正确

### UAT-09：冲突与只读 — API PASS
- 其他 session 持锁 → 页面只读（409）
- Release 后旧 token 写入被拒绝（409）
- Historical version 只读（409）
- Completed 只读（409）
- Cancelled 只读（409）
- row_version 冲突自然产生并正确拒绝（409）

## UAT 修复

| Commit | 说明 |
|--------|------|
| c3b83e8 | fix: edited_content_snapshot empty list serialization causes review-detail 500 |

## 已知限制

- 57 个历史 mypy 基线错误，不属于本轮范围
- 生产 ReviewWorkflowService 尚未完整接入 cancellation checkpoint（当前验证的是 fake/stub worker）
- lifecycle endpoint 不在 OpenAPI 中（已在代码中定义但 FastAPI 未注册，待排查）
- 纯浏览器人工检查未完成（CLI agent 无法操作真实浏览器）
- custom requirement type 后端尚不支持

## 结论

Phase 10A 核心功能 API 层全部验证通过：
- 后端 edit lock、concurrency、workflow 闭环完整
- React 页面已部署且可访问
- 无功能阻塞
- 等待用户浏览器复验后授权分支整合
