# Phase 7 Evaluation：评估基线与面试 Demo

## 概述

Phase 7 完成以下交付：

- 虚构 Demo 项目材料（SmartOrder 智能订单管理系统）
- 22 个确定性 Evaluation Cases（JSONL + Pydantic 校验）
- 5 个确定性 Metrics（schema_valid、citation_completeness、category_match、required_field_completeness、human_decision_match）
- Manual Score 导入（JSON 格式，含校验）
- Deterministic + Real-model Evaluation Runner
- JSON Baseline Report
- CLI（validate、run-deterministic、run-real-model、import-manual-scores、aggregate）
- 5 个固定面试 Demo 场景

## 目录结构

```
evals/phase7/
├── __init__.py
├── phase7_eval_dataset.py      # Dataset loader + Pydantic models
├── phase7_eval_cases.jsonl     # 22 evaluation cases
├── phase7_eval_metrics.py      # 5 deterministic metrics
├── phase7_manual_score.py      # Manual score import
├── phase7_eval_runner.py       # Deterministic + real-model runner
├── run_phase7_eval.py          # CLI entry point
├── demo_scenarios.md           # Demo scenario documentation
└── README.md                   # This file
```

## Dataset

### 格式

JSONL，每行一个 JSON 对象。Pydantic 严格校验 + 交叉验证。

### Case 字段

| 字段 | 类型 | 说明 |
|---|---|---|
| case_id | str | 唯一 ID |
| title | str | Case 标题 |
| description | str | 场景描述 |
| expected_requirement_count_min/max | int | 期望需求数范围 |
| expected_requirement_types | list[str] | 期望需求类型 |
| must_have_titles | list[str] | 必须包含的标题关键词 |
| min_citation_ids_per_req | int | 每条需求最少引用数 |
| expected_issue_categories | list[str] | 期望 Issue 类别 |
| expected_min_issues | int | 最少 Issue 数 |
| expected_human_review | bool | 是否期望触发 HITL |
| hitl_reason_hint | str\|null | HITL 触发原因 |
| expected_risk_levels | list[str] | 期望风险级别 |
| must_not_contain | list[str] | 不得出现的声明 |
| category | str | 覆盖类别标签 |
| tags | list[str] | 标签 |
| notes | str\|null | 备注 |

### 最少 Case 数

>= 20。少于 20 时 loader 明确拒绝。

## Metrics

| 指标 | 类型 | 说明 |
|---|---|---|
| schema_valid | bool | 输出是否通过 Pydantic 校验 |
| citation_completeness | float 0..1 | 有效引用比例（分母为 0 时返回 1.0） |
| category_match | bool | 需求类型 + Issue 类别是否匹配 |
| required_field_completeness | float 0..1 | 必需字段完整率 |
| human_decision_match | bool\|null | HITL 匹配（不适用时 null） |

## CLI

### validate
```bash
python -m evals.phase7.run_phase7_eval validate
```

### run-deterministic（默认模式，不调用模型）
```bash
python -m evals.phase7.run_phase7_eval run-deterministic --output report.json
```

### run-real-model（需显式 opt-in）
```bash
python -m evals.phase7.run_phase7_eval run-real-model \
  --real-model --reasoning --output report.json
```

### import-manual-scores
```bash
python -m evals.phase7.run_phase7_eval import-manual-scores \
  --scores scores.json --report report.json
```

## Manual Score 格式

```json
[
  {
    "case_id": "p7-01-normal-functional",
    "reviewer": "alice",
    "scores": {"clarity": 8, "completeness": 7},
    "comment": "需求提取完整",
    "reviewed_at": "2026-07-29T10:00:00Z"
  }
]
```

- scores 值范围 0.0-10.0
- 重复 case_id 取最后一个（overwrite）
- 未知 case_id 明确报错
