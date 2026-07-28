# Phase 7 面试 Demo 场景

## 概述

固定 5 个 Demo Cases，覆盖 Phase 7 核心能力展示。
所有场景使用虚构数据，不包含真实客户或敏感信息。

## 输入材料

虚构项目 "SmartOrder — 智能订单管理系统"：

- `PRD v1.0`：初始产品需求文档（15 页，含功能需求、性能指标、业务规则）
- `PRD v2.0`：修订版需求文档（12 页，含权限模型更新、数据导出增强）
- `UAT Feedback`：用户验收反馈（5 页，含安全建议、异常处理反馈）

---

## Demo Case 1：单文档需求提取

### 场景
输入 PRD v1.0 §3.1 用户认证片段，展示基础需求提取能力。

### 操作命令
```bash
cd D:\开发\reqpilot
uv run --locked --default-index https://pypi.org/simple \
  python -m evals.phase7.run_phase7_eval run-deterministic \
  --output evals/phase7/demo_output_1.json
```

### 预期观察点
- 提取 1-2 条需求候选
- 每条有 citation 引用
- 类型为 functional
- schema_valid=true

### 对应指标
- `schema_valid`: true
- `citation_completeness`: 1.0
- `category_match`: true

---

## Demo Case 2：多文档证据引用

### 场景
同一需求在 PRD v1.0、PRD v2.0 和 UAT Feedback 中都有提及，
展示跨文档证据聚合和 citation 分布。

### 操作命令
```bash
uv run --locked --default-index https://pypi.org/simple \
  python -m evals.phase7.run_phase7_eval run-deterministic \
  --output evals/phase7/demo_output_2.json
```

### 预期观察点
- 同一条需求引用多个 E handle
- citation 跨不同文档来源
- min_citation_ids_per_req >= 2

### 对应指标
- `citation_completeness`: 1.0
- `required_field_completeness`: 1.0

---

## Demo Case 3：需求冲突识别

### 场景
PRD v1.0 定义 "普通用户可查看所有订单"，PRD v2.0 修正为
"普通用户仅查看自己订单"——产生直接冲突，应触发人工审核。

### 操作命令
```bash
uv run --locked --default-index https://pypi.org/simple \
  python -m evals.phase7.run_phase7_eval run-deterministic \
  --output evals/phase7/demo_output_3.json
```

### 预期观察点
- 检测到 direct_conflict 或 version_conflict
- expected_human_review=true
- 风险等级 high 或 critical

### 对应指标
- `human_decision_match`: true
- `category_match`: true

---

## Demo Case 4：Human Review 流程

### 场景
高风险场景（涉及权限变更和数据删除），验证 HITL 完整流程：
workflow enqueue → execute → human_review interrupt → decision → complete。

### 操作命令
```bash
# 确定性模式展示 HITL 指标
uv run --locked --default-index https://pypi.org/simple \
  python -m evals.phase7.run_phase7_eval run-deterministic \
  --output evals/phase7/demo_output_4.json
```

### 预期观察点
- expected_human_review=true 的 case 全部通过
- human_decision_match_rate 接近 1.0
- 高风险 case 不出现 false negative

### 对应指标
- `human_decision_match`: true
- `all_correct`: true

---

## Demo Case 5：STANDARD vs REASONING 对比

### 场景
相同输入，分别使用 STANDARD 和 REASONING 角色，
展示 reasoning effort 对输出质量、延迟和 token 的影响。

### 操作命令
```bash
# 确定性模式模拟两种角色
uv run --locked --default-index https://pypi.org/simple \
  python -m evals.phase7.run_phase7_eval run-deterministic \
  --output evals/phase7/demo_output_5.json

# 真实模型模式（需要 API key 和 opt-in）
# uv run --locked --default-index https://pypi.org/simple \
#   python -m evals.phase7.run_phase7_eval run-real-model \
#   --real-model --reasoning \
#   --output evals/phase7/phase7_baseline_report.json
```

### 预期观察点
- 两种配置的指标对比
- latency 和 token 差异
- REASONING 模式不一定优于 STANDARD

### 对应指标
- 两组 aggregate_metrics 对比
- token_summary 中的 latency_p50/p95
- all_correct_rate 对比

---

## 演示失败时的安全降级

如果真实模型不可用：

1. 使用 `run-deterministic` 展示指标框架和 Dataset
2. 展示 baseline report JSON 结构
3. 说明 real-model runner 的 opt-in 机制
4. 不演示实际 API 调用

## 当前状态说明

- 已提交的 `phase7_baseline_report.json` 为 deterministic baseline（`real_model_used=false`）
- 未调用真实 GLM-5.2 API
- Token usage 不可用（`token_usage_available: false`）
- Phase 8 未开始
