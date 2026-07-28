# Phase 7 Evaluation：评估基线与面试 Demo

## 概述

Phase 7 完成以下交付（final chain: `5d61e2f` → `49c8350` → 本提交）：

- 虚构 Demo 项目材料（SmartOrder 智能订单管理系统）
- **22 个 Evaluation Cases**——每个 Case 有独立的 task 和 evidence（JSONL + Pydantic 校验）
- **5 个确定性 Metrics**（schema_valid、citation_completeness、category_match、required_field_completeness、human_decision_match）
- **Manual Score 导入**（JSON 格式，含校验）
- **Deterministic Runner**——加载版本化 predictions JSONL，按 case_id 匹配计算指标
- **Real-model Runner**——逐 Case 构造 messages，按 evidence config 截断，支持 v1/v2 Prompt
- **JSON Baseline Report**——deterministic baseline，已提交
- **CLI**（validate、run-deterministic、run-real-model、import-manual-scores、aggregate）
- **5 个固定面试 Demo 场景**

## 关键设计决策

- **Deterministic runner 使用版本化 predictions**：`phase7_deterministic_predictions.jsonl`，非按 Case ID 硬编码 fake 结果
- **每个 Case 有独立 task 和 evidence**：不再共享全局 evidence 列表
- **Prompt v2 具有真实不同的 message content**：`_build_messages_v2()` 使用不同 SYSTEM prompt 和 USER 格式（含分类指南和来源标注）
- **Evidence max_items/max_chars 实际生效**：`_filter_evidence()` 按字符预算确定性截断，首条超长时截断文本，保留 evidence_id 和 reference
- **Aggregate CLI 计算真实 aggregate metrics**：从 per_case_results 重新计算 6 项指标
- **Token usage 当前不可用**：`ModelGateway Protocol does not expose token usage metadata`，token 字段为 null
- **Baseline report 为 deterministic**：`real_model_used=false`，未调用真实模型
- **Phase 8 未开始**

## 目录结构

```
evals/phase7/
├── __init__.py
├── phase7_eval_dataset.py                  # Dataset loader + EvidenceItem + 交叉校验
├── phase7_eval_cases.jsonl                 # 22 evaluation cases
├── phase7_deterministic_predictions.jsonl  # 22 deterministic predictions
├── phase7_baseline_report.json             # Deterministic baseline report
├── phase7_eval_metrics.py                  # 5 deterministic metrics + aggregate
├── phase7_manual_score.py                  # Manual score import
├── phase7_eval_runner.py                   # Deterministic + real-model runner
│                                           #   - load_predictions()
│                                           #   - _filter_evidence() (strict char budget)
│                                           #   - _build_messages_v1() / _build_messages_v2()
├── run_phase7_eval.py                      # CLI entry point
├── demo_scenarios.md                       # Demo scenario documentation
└── README.md                               # This file
```

## CLI 命令

```bash
# Validate dataset
python -m evals.phase7.run_phase7_eval validate

# Deterministic evaluation (no model calls)
python -m evals.phase7.run_phase7_eval run-deterministic \
  --predictions evals/phase7/phase7_deterministic_predictions.jsonl \
  --output evals/phase7/phase7_baseline_report.json

# Real model evaluation (requires --real-model opt-in)
python -m evals.phase7.run_phase7_eval run-real-model \
  --real-model --reasoning --output report.json

# Import manual scores
python -m evals.phase7.run_phase7_eval import-manual-scores \
  --scores scores.json --report report.json

# Aggregate reports
python -m evals.phase7.run_phase7_eval aggregate \
  --reports r1.json r2.json --output aggregate.json
```
