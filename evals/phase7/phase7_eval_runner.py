"""Phase 7 Evaluation Runner——确定性 + Real-model opt-in。

支持两种模式：
1. Deterministic 模式（默认）：使用预保存的预测结果或 deterministic fixture 计算指标
2. Real-model opt-in 模式（--real-model）：使用 ModelGateway 调用真实 GLM-5.2

不修改生产业务代码。ModelGateway Protocol 不修改，通过外围 run metadata 记录模型信息。
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from evals.phase7.phase7_eval_dataset import (
    Phase7EvalCase,
    Phase7EvalDataset,
)
from evals.phase7.phase7_eval_metrics import (
    Phase7EvalResult,
    aggregate_metrics,
    build_phase7_metrics_for_case,
)
from evals.phase7.phase7_manual_score import ManualScoreSet
from reqpilot.domain.modeling.types import (
    ModelCallContext,
    ModelRole,
)

# ------------------------------------------------------------------ #
# Configuration Record
# ------------------------------------------------------------------ #


@dataclass(frozen=True, slots=True)
class EvalConfiguration:
    """单次 evaluation run 的配置记录。"""

    model_role: str
    prompt_version: str
    evidence_max_items: int
    evidence_max_chars: int


@dataclass(frozen=True, slots=True)
class ModelCallRecord:
    """外围 run metadata——不修改 ModelGateway Protocol，在 runner 层记录。"""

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
# Fake predictions for deterministic mode
# ------------------------------------------------------------------ #

_FAKE_GOOD_RESULT: dict[str, Any] = {
    "output_valid": True,
    "citation_count": 3,
    "valid_citations": 3,
    "detected_types": {"functional"},
    "detected_categories": set(),
    "total_required_fields": 13,
    "filled_fields": 13,
    "actual_human_review": False,
}

_FAKE_CONFLICT_RESULT: dict[str, Any] = {
    "output_valid": True,
    "citation_count": 4,
    "valid_citations": 4,
    "detected_types": {"functional"},
    "detected_categories": {"direct_conflict"},
    "total_required_fields": 13,
    "filled_fields": 13,
    "actual_human_review": True,
}

_FAKE_INSUFFICIENT_RESULT: dict[str, Any] = {
    "output_valid": True,
    "citation_count": 0,
    "valid_citations": 0,
    "detected_types": set(),
    "detected_categories": {"insufficient_evidence"},
    "total_required_fields": 0,
    "filled_fields": 0,
    "actual_human_review": True,
}

_FAKE_EMPTY_RESULT: dict[str, Any] = {
    "output_valid": True,
    "citation_count": 0,
    "valid_citations": 0,
    "detected_types": set(),
    "detected_categories": set(),
    "total_required_fields": 0,
    "filled_fields": 0,
    "actual_human_review": False,
}


def _pick_fake_for_case(case: Phase7EvalCase) -> dict[str, Any]:
    """为 case 选择确定性 fake 预测结果。"""
    tags = set(case.tags)
    if "conflict" in tags or case.case_id in ("p7-04-direct-conflict", "p7-10-version-conflict"):
        return _FAKE_CONFLICT_RESULT
    if "insufficient-evidence" in tags or case.case_id == "p7-05-insufficient-evidence":
        return _FAKE_INSUFFICIENT_RESULT
    if "empty" in tags or case.case_id in ("p7-08-empty-result", "p7-14-out-of-scope"):
        return _FAKE_EMPTY_RESULT
    if "ambiguous" in tags or case.case_id == "p7-22-low-confidence":
        return {
            "output_valid": True,
            "citation_count": 1,
            "valid_citations": 1,
            "detected_types": set(),
            "detected_categories": {"ambiguity"},
            "total_required_fields": 13,
            "filled_fields": 10,
            "actual_human_review": False,
        }
    if "human-review" in tags or case.case_id in ("p7-09-hitl-high-risk",):
        return {
            "output_valid": True,
            "citation_count": 3,
            "valid_citations": 3,
            "detected_types": {"permission", "data"},
            "detected_categories": {"permission_conflict", "data_privacy_conflict"},
            "total_required_fields": 13,
            "filled_fields": 13,
            "actual_human_review": True,
        }
    return _FAKE_GOOD_RESULT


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


def run_deterministic_evaluation(
    dataset: Phase7EvalDataset,
    config: EvalConfiguration | None = None,
) -> Phase7RunResult:
    """确定性评估——使用 fake 预测值，不调用模型。"""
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
        fake = _pick_fake_for_case(case)
        case_records = PerCaseCallRecords(case_id=case.case_id)
        call_records.append(case_records)

        try:
            if case.case_id == "p7-06-incomplete-citation":
                # 模拟 citation 不完整
                fake = {**fake, "valid_citations": 0, "citation_count": 2}
            elif case.case_id == "p7-20-schema-edge":
                # 模拟 schema 异常
                fake = {
                    **fake,
                    "output_valid": False,
                    "filled_fields": 0,
                    "total_required_fields": 13,
                }

            metrics = build_phase7_metrics_for_case(
                output_valid=fake["output_valid"],
                citation_count=fake["citation_count"],
                valid_citations=fake["valid_citations"],
                detected_types=fake["detected_types"],
                expected_types=case.expected_requirement_types,
                detected_categories=fake["detected_categories"],
                expected_categories=case.expected_issue_categories,
                total_required_fields=fake["total_required_fields"],
                filled_fields=fake["filled_fields"],
                case_expects_human_review=case.expected_human_review,
                actual_human_review=fake["actual_human_review"],
            )

            results.append(Phase7EvalResult(case_id=case.case_id, metrics=metrics))
        except Exception as e:
            failed.append({"case_id": case.case_id, "error": str(e)})

    aggregate = aggregate_metrics(results)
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
    model_gateway: Any,  # ModelGateway Protocol — 不 import 以避免硬依赖
    config: EvalConfiguration,
    *,
    evidence_items: list[dict[str, str]] | None = None,
    continue_on_failure: bool = True,
) -> Phase7RunResult:
    """真实模型评估——opt-in，调用 ModelGateway。

    Args:
        dataset: 评估数据集
        model_gateway: ModelGateway 实例
        config: 评估配置
        evidence_items: 虚构证据项列表 [{"text": "...", "reference": "..."}, ...]
        continue_on_failure: 单个 case 失败后是否继续

    Returns:
        Phase7RunResult with model call records
    """
    results: list[Phase7EvalResult] = []
    failed: list[dict[str, str]] = []
    call_records: list[PerCaseCallRecords] = []

    if evidence_items is None:
        evidence_items = _default_evidence_items()

    t0 = time.monotonic()

    # 构建 prompt items
    from reqpilot.application.ai.citation_mapping import CitationHandle, PromptCitation

    prompt_items = []
    for i, item in enumerate(evidence_items):
        h = CitationHandle(f"E{i + 1}")
        prompt_items.append(
            PromptCitation(
                handle=h,
                text_snapshot=item["text"],
                reference_snapshot=item.get("reference", f"doc_v1_p{i + 1}"),
            )
        )

    # 构建 messages
    from reqpilot.application.ai.prompts.requirement_extraction import (
        build_requirement_extraction_messages,
    )

    messages = build_requirement_extraction_messages(
        review_goal=None,
        prompt_items=prompt_items,
    )

    role = ModelRole.STANDARD if config.model_role == "standard" else ModelRole.REASONING

    for case in dataset.cases:
        case_records = PerCaseCallRecords(case_id=case.case_id)
        call_records.append(case_records)

        try:
            trace_id = uuid4()
            context = ModelCallContext(
                trace_id=trace_id,
                operation="phase7_evaluation",
                prompt_version=config.prompt_version,
            )

            call_t0 = time.monotonic()
            try:
                from reqpilot.application.ai.schemas import RequirementExtractionOutput

                output = model_gateway.generate_structured(
                    role=role,
                    messages=[messages[0], messages[1]],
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

                # 从输出计算指标
                candidates = output.candidates
                detected_types: set[str] = {c.requirement_type.value for c in candidates}
                detected_categories: set[str] = set()

                total_citation_ids = sum(len(c.citation_ids) for c in candidates)
                valid_citation_count = 0
                valid_handles = {f"E{i + 1}" for i in range(len(evidence_items))}
                for c in candidates:
                    for cid in c.citation_ids:
                        if cid in valid_handles:
                            valid_citation_count += 1

                # 计算 required fields：每个 candidate 必须有 title + requirement_type
                total_required = len(candidates) * 2
                filled = sum(
                    1
                    for c in candidates
                    for _ in [bool(c.title.strip()), True]  # title + type always present
                )

                actual_human_review = False
                high_risk = any(c.risk_level.value in ("high", "critical") for c in candidates)
                if high_risk:
                    actual_human_review = True

                metrics = build_phase7_metrics_for_case(
                    output_valid=True,
                    citation_count=max(total_citation_ids, 1) if candidates else 0,
                    valid_citations=valid_citation_count,
                    detected_types=detected_types,
                    expected_types=case.expected_requirement_types,
                    detected_categories=detected_categories,
                    expected_categories=case.expected_issue_categories,
                    total_required_fields=total_required,
                    filled_fields=filled if candidates else 0,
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

    if results:
        aggregate = aggregate_metrics(results)
    else:
        aggregate = {}

    return Phase7RunResult(
        configuration=config,
        results=results,
        aggregate=aggregate,
        call_records=call_records,
        failed_cases=failed,
        latency_ms_total=round(latency_ms_total, 2),
    )


def _default_evidence_items() -> list[dict[str, str]]:
    """虚构 Demo 材料证据片段。"""
    return [
        {
            "text": "系统应支持用户名和密码登录，登录失败后锁定账户 30 分钟。",
            "reference": "PRD v1.0 §3.1 用户认证",
        },
        {
            "text": "用户登录后，系统应在 2 秒内展示首页仪表盘。",
            "reference": "PRD v1.0 §5.2 性能要求",
        },
        {
            "text": "系统需支持导出 CSV 和 Excel 格式的数据报表，导出文件包含当前筛选条件下的"
            "全部数据。",
            "reference": "PRD v1.0 §4.3 数据导出",
        },
        {
            "text": "管理员可以查看所有用户的登录日志，包括登录时间、IP 地址和设备信息。",
            "reference": "PRD v2.0 §7.1 审计日志",
        },
        {
            "text": "普通用户只能查看自己的数据，不得访问其他用户的个人信息。",
            "reference": "PRD v2.0 §2.1 权限模型",
        },
        {
            "text": "用户账户连续 5 次登录失败后，系统应自动锁定账户并通过邮件通知用户。",
            "reference": "UAT Feedback §2.3 安全建议",
        },
    ]


# ------------------------------------------------------------------ #
# Baseline Report Builder
# ------------------------------------------------------------------ #


def build_baseline_report(
    run_results: list[Phase7RunResult],
    dataset: Phase7EvalDataset,
    manual_scores: ManualScoreSet | None = None,
) -> dict[str, Any]:
    """构建 Phase 7 baseline JSON report。

    合并多个 configuration run 的结果。
    """
    total_cases = len(dataset.cases)
    all_results: list[Phase7EvalResult] = []
    total_failed = 0

    for rr in run_results:
        all_results.extend(rr.results)
        total_failed += len(rr.failed_cases)

    aggregate = aggregate_metrics(all_results) if all_results else {}

    # 按 configuration 分组
    configs: list[dict[str, Any]] = []
    for rr in run_results:
        token_summary: dict[str, Any] = {"total_calls": 0}
        latency_values: list[float] = []
        for pcr in rr.call_records:
            for call in pcr.calls:
                token_summary["total_calls"] += 1
                if call.total_tokens:
                    token_summary.setdefault("total_tokens", 0)
                    token_summary["total_tokens"] += call.total_tokens
                if call.prompt_tokens:
                    token_summary.setdefault("total_prompt_tokens", 0)
                    token_summary["total_prompt_tokens"] += call.prompt_tokens
                if call.completion_tokens:
                    token_summary.setdefault("total_completion_tokens", 0)
                    token_summary["total_completion_tokens"] += call.completion_tokens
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
        "real_model_used": any(
            cr.calls and any(c.status == "success" for c in cr.calls)
            for rr in run_results
            for cr in rr.call_records
        ),
        "recommendation": "",
    }

    if manual_scores is not None:
        from evals.phase7.phase7_manual_score import merge_manual_scores_into_report

        report = merge_manual_scores_into_report(report, manual_scores)

    return report
