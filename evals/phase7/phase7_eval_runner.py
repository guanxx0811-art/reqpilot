"""Phase 7 Evaluation Runner——确定性 + Real-model opt-in。

1. Deterministic：加载版本化 predictions JSONL，按 case_id 匹配计算指标
2. Real-model opt-in：逐 Case 构造 messages，按 evidence config 截断，使用 v1/v2 Prompt
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from evals.phase7.phase7_eval_dataset import (
    EvidenceItem,
    Phase7EvalCase,
    Phase7EvalDataset,
)
from evals.phase7.phase7_eval_metrics import (
    Phase7EvalResult,
    aggregate_metrics,
    build_phase7_metrics_for_case,
)
from evals.phase7.phase7_manual_score import ManualScoreSet
from reqpilot.domain.modeling.types import ModelCallContext, ModelRole

# ------------------------------------------------------------------ #
# Configuration
# ------------------------------------------------------------------ #


@dataclass(frozen=True, slots=True)
class EvalConfiguration:
    model_role: str
    prompt_version: str
    evidence_max_items: int
    evidence_max_chars: int


@dataclass(frozen=True, slots=True)
class ModelCallRecord:
    trace_id: UUID
    role: str
    model: str
    prompt_version: str
    latency_ms: float
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    status: str = "success"
    schema_valid: bool = True
    error_type: str | None = None
    timestamp_utc: str = ""


@dataclass
class PerCaseCallRecords:
    case_id: str
    calls: list[ModelCallRecord] = field(default_factory=list)


# ------------------------------------------------------------------ #
# Prediction Record
# ------------------------------------------------------------------ #


class PredictionRecord:
    """确定性预测记录——单行 JSONL。"""

    __slots__ = (
        "case_id",
        "output_valid",
        "predicted_requirement_types",
        "predicted_issue_categories",
        "citation_ids",
        "required_fields_total",
        "required_fields_valid",
        "actual_human_review",
    )

    def __init__(
        self,
        *,
        case_id: str,
        output_valid: bool,
        predicted_requirement_types: list[str],
        predicted_issue_categories: list[str],
        citation_ids: list[str],
        required_fields_total: int,
        required_fields_valid: int,
        actual_human_review: bool,
    ) -> None:
        self.case_id = case_id
        self.output_valid = output_valid
        self.predicted_requirement_types = predicted_requirement_types
        self.predicted_issue_categories = predicted_issue_categories
        self.citation_ids = citation_ids
        self.required_fields_total = required_fields_total
        self.required_fields_valid = required_fields_valid
        self.actual_human_review = actual_human_review


def _validate_prediction_dict(d: dict[str, object]) -> None:
    required = {
        "case_id",
        "output_valid",
        "predicted_requirement_types",
        "predicted_issue_categories",
        "citation_ids",
        "required_fields_total",
        "required_fields_valid",
        "actual_human_review",
    }
    missing = required - set(d.keys())
    if missing:
        raise ValueError(f"prediction 缺少字段: {sorted(missing)}")
    if not isinstance(d["case_id"], str):
        raise ValueError("case_id 必须为 str")
    if not isinstance(d["output_valid"], bool):
        raise ValueError("output_valid 必须为 bool")
    if not isinstance(d["actual_human_review"], bool):
        raise ValueError("actual_human_review 必须为 bool")


def load_predictions(path: str | Path) -> dict[str, PredictionRecord]:
    """加载版本化 deterministic predictions JSONL。

    Returns:
        {case_id: PredictionRecord} dict
    Raises:
        ValueError: duplicate case_id, missing fields, format error
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Predictions file not found: {path}")

    records: dict[str, PredictionRecord] = {}
    with open(path, encoding="utf-8") as f:
        for lineno, line in enumerate(f, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                obj = json.loads(stripped)
            except json.JSONDecodeError as e:
                raise ValueError(f"line {lineno} JSON parse error: {e}") from e
            if not isinstance(obj, dict):
                raise ValueError(f"line {lineno} not a JSON object")
            _validate_prediction_dict(obj)

            rec = PredictionRecord(
                case_id=str(obj["case_id"]),
                output_valid=bool(obj["output_valid"]),
                predicted_requirement_types=[str(x) for x in obj["predicted_requirement_types"]],
                predicted_issue_categories=[str(x) for x in obj["predicted_issue_categories"]],
                citation_ids=[str(x) for x in obj["citation_ids"]],
                required_fields_total=int(obj["required_fields_total"]),
                required_fields_valid=int(obj["required_fields_valid"]),
                actual_human_review=bool(obj["actual_human_review"]),
            )
            if rec.case_id in records:
                raise ValueError(f"duplicate case_id in predictions: {rec.case_id}")
            records[rec.case_id] = rec

    if not records:
        raise ValueError("Predictions file must contain at least 1 record")
    return records


# ------------------------------------------------------------------ #
# Evidence Filtering
# ------------------------------------------------------------------ #


def _filter_evidence(
    evidence: list[EvidenceItem],
    max_items: int,
    max_chars: int,
) -> tuple[list[EvidenceItem], int, int]:
    """按配置筛选 evidence——稳定顺序，字符预算确定性截断。

    - max_items 和 max_chars 都必须 > 0
    - 最多保留 max_items 条
    - 所有返回 Evidence 的 text 字符总数不超过 max_chars
    - 第一条 Evidence 超过 max_chars 时截断 text（保留 evidence_id 和 reference）
    - subsequent items：若剩余 budget 不足以容纳，停止

    Returns:
        (filtered_items, actual_count, actual_chars)
    """
    if max_items <= 0:
        raise ValueError(f"max_items 必须 > 0，实际: {max_items}")
    if max_chars <= 0:
        raise ValueError(f"max_chars 必须 > 0，实际: {max_chars}")

    items = evidence[:max_items]
    remaining = max_chars
    result: list[EvidenceItem] = []

    for item in items:
        if remaining <= 0:
            break
        text = item.text[:remaining]
        result.append(
            EvidenceItem(
                evidence_id=item.evidence_id,
                text=text,
                reference=item.reference,
            )
        )
        remaining -= len(text)

    actual_chars = max_chars - remaining
    return result, len(result), actual_chars


# ------------------------------------------------------------------ #
# Prompt v1 / v2
# ------------------------------------------------------------------ #


def _build_messages_v1(
    case: Phase7EvalCase,
    filtered_evidence: list[EvidenceItem],
) -> tuple[Any, Any]:  # (ModelMessage, ModelMessage)
    """使用生产 Prompt Builder（v1）。"""
    from reqpilot.application.ai.citation_mapping import CitationHandle, PromptCitation
    from reqpilot.application.ai.prompts.requirement_extraction import (
        build_requirement_extraction_messages,
    )

    prompt_items = []
    for item in filtered_evidence:
        h = CitationHandle(item.evidence_id)
        prompt_items.append(
            PromptCitation(
                handle=h,
                text_snapshot=item.text,
                reference_snapshot=item.reference,
            )
        )

    return build_requirement_extraction_messages(
        review_goal=case.task,
        prompt_items=prompt_items,
    )


def _build_messages_v2(
    case: Phase7EvalCase,
    filtered_evidence: list[EvidenceItem],
) -> tuple[Any, Any]:  # (ModelMessage, ModelMessage)
    """Phase 7 v2 Prompt——与 v1 不同，强调输出质量与评估维度。

    差异：
    - SYSTEM prompt 增加输出质量自查要求
    - USER message 增加分类阈值指南
    """
    from reqpilot.application.ai.citation_mapping import CitationHandle, PromptCitation
    from reqpilot.domain.modeling import ModelMessage, ModelMessageRole

    _SYSTEM_V2 = (
        "你是一个需求分析专家。你的任务是从提供的证据中提取明确、可验证的需求。\n"
        "\n"
        "严格遵循以下规则：\n"
        "\n"
        "1. 只能依据提供的证据。不得使用外部知识或进行猜测。\n"
        "2. 证据以 [E1]、[E2] 等标签标注。每个需求候选必须在 citation_ids 中\n"
        '   引用至少一个 E handle，格式为 ["E1", "E3"]。\n'
        "3. 输出 JSON 结构，每个候选包含：\n"
        "   - title: 需求标题（1-200 字符，明确具体）\n"
        "   - requirement_type: functional / business_rule / permission"
        " / non_functional / data / integration\n"
        "   - description: 描述需求细节\n"
        "   - user_role: 涉及的用户角色\n"
        "   - scenario: 使用场景\n"
        "   - expected_behavior: 预期行为\n"
        "   - business_rules: 业务规则列表\n"
        "   - acceptance_criteria: 验收标准列表\n"
        "   - risk_level: low / medium / high / critical\n"
        "   - confidence: 0.0-1.0 的置信度\n"
        '   - citation_ids: 引用的 E handle 列表（格式 ["E1","E3"]）\n'
        "\n"
        "4. 证据充分但未发现需求时，输出空 candidates 并设置 evidence_sufficient=true。\n"
        "5. 证据不足以形成正式需求时，设置 evidence_sufficient=false、candidates=[]，\n"
        "   并提供 insufficient_evidence_reason。\n"
        "6. 输出前自查：每条需求的 citation_ids 是否引用了合法的 E handle；\n"
        "   风险级别是否与内容匹配；置信度是否合理。\n"
        "7. 不得生成 UUID、项目 ID 或数据库标识。\n"
        "8. 只能输出一个 JSON 对象，不要输出 Markdown、代码块或额外文本。"
    )

    prompt_items = []
    evidence_lines: list[str] = []
    for item in filtered_evidence:
        prompt_items.append(
            PromptCitation(
                handle=CitationHandle(item.evidence_id),
                text_snapshot=item.text,
                reference_snapshot=item.reference,
            )
        )
        evidence_lines.append(f"[{item.evidence_id}] {item.text}")
        evidence_lines.append(f"  来源: {item.reference}")
        evidence_lines.append("")

    user_content = (
        f"分析任务：{case.task}\n\n"
        "分类指南：\n"
        "- functional: 用户可直接操作的功能\n"
        "- business_rule: 业务规则和约束\n"
        "- permission: 权限和访问控制\n"
        "- non_functional: 性能、可靠性、安全性\n"
        "- data: 数据结构和存储\n"
        "- integration: 系统间集成和接口\n\n"
        "--- 证据 ---\n\n" + "\n".join(evidence_lines)
    )

    return (
        ModelMessage(role=ModelMessageRole.SYSTEM, content=_SYSTEM_V2),
        ModelMessage(role=ModelMessageRole.USER, content=user_content),
    )


_BUILDERS: dict[str, Any] = {"v1": _build_messages_v1, "v2": _build_messages_v2}


def _get_builder(prompt_version: str):
    key = "v2" if prompt_version == "requirement_extraction_v2" else "v1"
    return _BUILDERS[key]


# ------------------------------------------------------------------ #
# Runner
# ------------------------------------------------------------------ #


def _now_utc() -> str:
    return datetime.now(UTC).isoformat()


@dataclass
class Phase7RunResult:
    configuration: EvalConfiguration
    results: list[Phase7EvalResult]
    aggregate: dict[str, float]
    call_records: list[PerCaseCallRecords]
    failed_cases: list[dict[str, str]]
    latency_ms_total: float


def validate_predictions_for_dataset(
    dataset: Phase7EvalDataset,
    predictions: dict[str, PredictionRecord],
) -> None:
    """校验 predictions 与 dataset 的对齐。

    - predictions 包含 Dataset 中不存在的 case_id：抛 ValueError
    - Dataset 缺少 prediction：不在此处报错，由 runner 记录 failure
    """
    case_ids = {c.case_id for c in dataset.cases}
    unknown = set(predictions.keys()) - case_ids
    if unknown:
        raise ValueError(f"Predictions contain unknown case_ids: {sorted(unknown)}")


def run_deterministic_evaluation(
    dataset: Phase7EvalDataset,
    config: EvalConfiguration | None = None,
    *,
    predictions: dict[str, PredictionRecord] | None = None,
) -> Phase7RunResult:
    """确定性评估——加载 predictions 文件，不调用模型。

    Args:
        dataset: 评估数据集
        config: 评估配置
        predictions: {case_id: PredictionRecord}。若为 None，所有 case 失败。

    Raises:
        ValueError: predictions 包含 Dataset 中不存在的 case_id
    """
    if predictions is not None:
        validate_predictions_for_dataset(dataset, predictions)

    if config is None:
        config = EvalConfiguration(
            model_role="standard",
            prompt_version="requirement_extraction_v1",
            evidence_max_items=10,
            evidence_max_chars=4000,
        )

    results: list[Phase7EvalResult] = []
    failed: list[dict[str, str]] = []
    call_records: list[PerCaseCallRecords] = []

    for case in dataset.cases:
        case_records = PerCaseCallRecords(case_id=case.case_id)
        call_records.append(case_records)

        try:
            pred = (predictions or {}).get(case.case_id)
            if pred is None:
                failed.append(
                    {
                        "case_id": case.case_id,
                        "error": "missing prediction for case_id",
                    }
                )
                continue

            # 根据 prediction 的 citation_ids 与 case evidence 计算有效性
            valid_eids = {e.evidence_id for e in case.evidence}
            citation_count = len(pred.citation_ids)
            valid_citations = sum(1 for cid in pred.citation_ids if cid in valid_eids)

            metrics = build_phase7_metrics_for_case(
                output_valid=pred.output_valid,
                citation_count=citation_count,
                valid_citations=valid_citations,
                detected_types=set(pred.predicted_requirement_types),
                expected_types=case.expected_requirement_types,
                detected_categories=set(pred.predicted_issue_categories),
                expected_categories=case.expected_issue_categories,
                total_required_fields=pred.required_fields_total,
                filled_fields=pred.required_fields_valid,
                case_expects_human_review=case.expected_human_review,
                actual_human_review=pred.actual_human_review,
            )

            results.append(
                Phase7EvalResult(
                    case_id=case.case_id,
                    metrics=metrics,
                    details={"prediction_source": "deterministic"},
                )
            )
        except Exception as e:
            failed.append({"case_id": case.case_id, "error": str(e)})

    aggregate = aggregate_metrics(results) if results else {}
    return Phase7RunResult(
        configuration=config,
        results=results,
        aggregate=aggregate,
        call_records=call_records,
        failed_cases=failed,
        latency_ms_total=0.0,
    )


def run_real_model_evaluation(
    dataset: Phase7EvalDataset,
    model_gateway: Any,
    config: EvalConfiguration,
    *,
    continue_on_failure: bool = True,
) -> Phase7RunResult:
    """真实模型评估——逐 Case 构造 messages，按 evidence config 截断。

    每个 Case 使用自己的 task + evidence，不共享。
    """
    results: list[Phase7EvalResult] = []
    failed: list[dict[str, str]] = []
    call_records: list[PerCaseCallRecords] = []

    t0 = time.monotonic()
    role = ModelRole.STANDARD if config.model_role == "standard" else ModelRole.REASONING
    builder = _get_builder(config.prompt_version)

    from reqpilot.application.ai.schemas import RequirementExtractionOutput

    for case in dataset.cases:
        case_records = PerCaseCallRecords(case_id=case.case_id)
        call_records.append(case_records)

        try:
            # 按配置筛选 evidence
            filtered, actual_count, actual_chars = _filter_evidence(
                case.evidence,
                config.evidence_max_items,
                config.evidence_max_chars,
            )

            # 逐 Case 构造 messages
            sys_msg, user_msg = builder(case, filtered)

            trace_id = uuid4()
            context = ModelCallContext(
                trace_id=trace_id,
                operation="phase7_evaluation",
                prompt_version=config.prompt_version,
            )

            call_t0 = time.monotonic()
            try:
                output = model_gateway.generate_structured(
                    role=role,
                    messages=[sys_msg, user_msg],
                    output_schema=RequirementExtractionOutput,
                    context=context,
                )
                latency_ms = (time.monotonic() - call_t0) * 1000.0
                model = getattr(model_gateway, "_model", "glm-5.2")

                call_rec = ModelCallRecord(
                    trace_id=trace_id,
                    role=role.value,
                    model=model,
                    prompt_version=config.prompt_version,
                    latency_ms=round(latency_ms, 2),
                    status="success",
                    schema_valid=True,
                    timestamp_utc=_now_utc(),
                )
                case_records.calls.append(call_rec)

                # 计算指标
                candidates = output.candidates
                detected_types: set[str] = {c.requirement_type.value for c in candidates}
                detected_categories: set[str] = set()

                valid_eids = {e.evidence_id for e in filtered}
                total_citation_ids = sum(len(c.citation_ids) for c in candidates)
                valid_citation_count = sum(
                    1 for c in candidates for cid in c.citation_ids if cid in valid_eids
                )

                # required_fields：title + type 是核心必需字段
                total_required = len(candidates) * 2
                filled = sum(
                    (1 if bool(c.title.strip()) else 0) + (1 if c.requirement_type else 0)
                    for c in candidates
                )

                actual_human_review = any(
                    c.risk_level.value in ("high", "critical") for c in candidates
                )

                metrics = build_phase7_metrics_for_case(
                    output_valid=True,
                    citation_count=total_citation_ids if candidates else 0,
                    valid_citations=valid_citation_count,
                    detected_types=detected_types,
                    expected_types=case.expected_requirement_types,
                    detected_categories=detected_categories,
                    expected_categories=case.expected_issue_categories,
                    total_required_fields=total_required,
                    filled_fields=filled,
                    case_expects_human_review=case.expected_human_review,
                    actual_human_review=actual_human_review,
                )

                results.append(
                    Phase7EvalResult(
                        case_id=case.case_id,
                        metrics=metrics,
                        details={
                            "candidate_count": len(candidates),
                            "evidence_sufficient": output.evidence_sufficient,
                            "actual_evidence_items": actual_count,
                            "actual_evidence_chars": actual_chars,
                            "latency_ms": round(latency_ms, 2),
                        },
                    )
                )

            except Exception as e:
                latency_ms = (time.monotonic() - call_t0) * 1000.0
                call_rec = ModelCallRecord(
                    trace_id=trace_id,
                    role=role.value,
                    model="glm-5.2",
                    prompt_version=config.prompt_version,
                    latency_ms=round(latency_ms, 2),
                    status="failed",
                    schema_valid=False,
                    error_type=type(e).__name__,
                    timestamp_utc=_now_utc(),
                )
                case_records.calls.append(call_rec)
                failed.append({"case_id": case.case_id, "error": type(e).__name__})
                if not continue_on_failure:
                    raise

        except Exception as e:
            failed.append({"case_id": case.case_id, "error": str(e)})
            if not continue_on_failure:
                raise

    latency_ms_total = (time.monotonic() - t0) * 1000.0

    aggregate = aggregate_metrics(results) if results else {}
    return Phase7RunResult(
        configuration=config,
        results=results,
        aggregate=aggregate,
        call_records=call_records,
        failed_cases=failed,
        latency_ms_total=round(latency_ms_total, 2),
    )


# ------------------------------------------------------------------ #
# Baseline Report Builder
# ------------------------------------------------------------------ #


def _make_recommendation(aggregate: dict[str, float]) -> str:
    """基于聚合指标生成确定性 recommendation。"""
    rate = aggregate.get("all_correct_rate", 0)
    if rate >= 0.9:
        return "ready_for_demo"
    elif rate >= 0.7:
        return "review_failed_cases"
    else:
        return "not_ready"


def build_baseline_report(
    run_results: list[Phase7RunResult],
    dataset: Phase7EvalDataset,
    manual_scores: ManualScoreSet | None = None,
) -> dict[str, Any]:
    """构建 Phase 7 baseline JSON report。"""
    total_cases = len(dataset.cases)
    all_results: list[Phase7EvalResult] = []
    total_failed = 0

    for rr in run_results:
        all_results.extend(rr.results)
        total_failed += len(rr.failed_cases)

    aggregate = aggregate_metrics(all_results) if all_results else {}

    configs: list[dict[str, Any]] = []
    for rr in run_results:
        token_summary: dict[str, Any] = {"total_calls": 0}
        latency_values: list[float] = []
        for pcr in rr.call_records:
            for call in pcr.calls:
                token_summary["total_calls"] += 1
                latency_values.append(call.latency_ms)

        if latency_values:
            latency_values.sort()
            n = len(latency_values)
            token_summary["latency_p50_ms"] = latency_values[n // 2]
            token_summary["latency_p95_ms"] = latency_values[int(n * 0.95)]

        configs.append(
            {
                "model_role": rr.configuration.model_role,
                "prompt_version": rr.configuration.prompt_version,
                "evidence_max_items": rr.configuration.evidence_max_items,
                "evidence_max_chars": rr.configuration.evidence_max_chars,
                "successful_cases": len(rr.results),
                "failed_cases": len(rr.failed_cases),
                "latency_total_ms": rr.latency_ms_total,
                "aggregate_metrics": aggregate_metrics(rr.results) if rr.results else {},
                "token_summary": token_summary,
            }
        )

    per_case: list[dict[str, Any]] = []
    for result in all_results:
        per_case.append(
            {
                "case_id": result.case_id,
                "metrics": {
                    "schema_valid": result.metrics.schema_valid,
                    "citation_completeness": result.metrics.citation_completeness,
                    "category_match": result.metrics.category_match,
                    "required_field_completeness": result.metrics.required_field_completeness,
                    "human_decision_match": result.metrics.human_decision_match,
                    "all_correct": result.metrics.all_correct,
                },
                "details": result.details,
            }
        )

    report: dict[str, Any] = {
        "report_version": "1.0.0",
        "generated_at": _now_utc(),
        "dataset_version": "1.0.0",
        "total_cases": total_cases,
        "executed_cases": len(all_results),
        "failed_cases": total_failed,
        "configurations": configs,
        "aggregate_metrics": aggregate,
        "per_case_results": per_case,
        "errors": [
            {"case_id": f["case_id"], "error": f["error"]}
            for rr in run_results
            for f in rr.failed_cases
        ],
        "token_usage_available": False,
        "token_usage_note": "ModelGateway Protocol does not expose token usage metadata.",
        "real_model_used": any(
            cr.calls and any(c.status == "success" for c in cr.calls)
            for rr in run_results
            for cr in rr.call_records
        ),
        "recommendation": _make_recommendation(aggregate),
    }

    if manual_scores is not None:
        from evals.phase7.phase7_manual_score import merge_manual_scores_into_report

        report = merge_manual_scores_into_report(report, manual_scores)

    return report
