# Phase 5 Evaluation

最小 Phase 5 Evaluation 数据集和确定性评估入口。

## 文件

- `phase5_eval_cases.jsonl`：3 个虚构脱敏 Case（正常需求、明确冲突、证据不足）。
- `phase5_eval_dataset.py`：Pydantic 严格校验的 dataset loader。
- `phase5_eval_metrics.py`：6 项确定性指标纯函数。
- `run_phase5_eval.py`：CLI runner（`--run-fake` 使用确定性 fake 输出验证框架）。

## 指标

1. structured output 是否可验证
2. 是否提取到必要 Requirement
3. 是否发现预期 Issue category
4. risk / HITL 路由是否符合预期
5. citation / handle 是否引用已有 catalog 项
6. 重复执行是否没有重复业务结果

## 使用

```bash
# 仅加载并验证 dataset 格式
uv run python evals/phase5/run_phase5_eval.py

# 使用 fake 输出运行指标
uv run python evals/phase5/run_phase5_eval.py --run-fake
```

## 约束

- 默认不调用任何模型。
- 不建立复杂人工标注体系。
- 真实模型评估留待 Phase 7。
- 至少 20 Case 属于 Phase 7。
