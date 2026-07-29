"""Evaluation Dashboard — 评估看板。

展示 Phase 7 deterministic baseline report（只读，通过 HTTP API）。
"""

from __future__ import annotations

from typing import Any

import streamlit as st

from apps.web.api_client import (
    ApiError,
    ConnectionError,
    EvalCaseResult,
    EvalConfiguration,
    EvalMetricSet,
    EvaluationBaselineInfo,
    EvaluationErrorInfo,
    ReqPilotApiClient,
    UnexpectedResponse,
)
from apps.web.components.loading_states import (
    show_connection_error,
    show_error_safe,
    show_service_unavailable,
    show_unexpected_error,
)
from apps.web.ui_components import render_page_header

_API_CLIENT_KEY = "_reqpilot_api_client"


def _get_client() -> ReqPilotApiClient:
    result = st.session_state.get(_API_CLIENT_KEY)
    if result is None or not hasattr(result, "get_phase7_baseline"):
        result = ReqPilotApiClient()
        st.session_state[_API_CLIENT_KEY] = result
    return result


def _render_metrics(metrics: EvalMetricSet, prefix: str = "") -> None:
    """渲染六项指标。"""
    cols = st.columns(3)
    cols[0].metric(
        f"{prefix}Schema Valid",
        f"{metrics.schema_valid_rate:.0%}",
    )
    cols[1].metric(
        f"{prefix}Citation",
        f"{metrics.avg_citation_completeness:.0%}",
    )
    cols[2].metric(
        f"{prefix}Field Complete",
        f"{metrics.avg_field_completeness:.0%}",
    )
    cols2 = st.columns(3)
    cols2[0].metric(
        f"{prefix}Category Match",
        f"{metrics.category_match_rate:.0%}",
    )
    cols2[1].metric(
        f"{prefix}HITL Match",
        f"{metrics.human_decision_match_rate:.0%}",
    )
    cols2[2].metric(
        f"{prefix}All Correct",
        f"{metrics.all_correct_rate:.0%}",
    )


def _render_model_status(baseline: EvaluationBaselineInfo) -> None:
    """渲染模型使用状态。"""
    if not baseline.real_model_used:
        st.info(
            "⚠️ 当前为 **deterministic baseline**，未调用真实模型。"
            "所有指标基于版本化 predictions 计算，仅供参考评估框架。"
        )
    if not baseline.token_usage_available:
        token_note = baseline.token_usage_note or "Token usage 不可用"
        st.caption(f"🔸 Token 用量不可用：{token_note}")


def _render_recommendation(recommendation: str | None) -> None:
    """渲染 recommendation。"""
    if recommendation:
        st.caption(f"**Recommendation**: {recommendation}")


def _render_configurations(configs: tuple[EvalConfiguration, ...]) -> None:
    """渲染配置列表。"""
    st.subheader("Evaluation Configurations")
    for i, cfg in enumerate(configs):
        with st.expander(
            f"Config {i + 1}: {cfg.model_role} / {cfg.prompt_version} "
            f"({cfg.successful_cases}/{cfg.successful_cases + cfg.failed_cases} cases)",
            expanded=(i == 0),
        ):
            cols = st.columns(4)
            cols[0].metric("Model Role", cfg.model_role)
            cols[1].metric("Prompt", cfg.prompt_version)
            cols[2].metric("Evidence Items", cfg.evidence_max_items)
            cols[3].metric("Evidence Chars", cfg.evidence_max_chars)
            st.caption(f"Latency total: {cfg.latency_total_ms:.0f}ms")
            _render_metrics(cfg.metrics, prefix="")


def _render_case_table(cases: tuple[EvalCaseResult, ...]) -> None:
    """渲染 per-case 结果表。"""
    st.subheader(f"Per-Case Results（{len(cases)} cases）")

    rows: list[dict[str, Any]] = []
    for c in cases:
        hm = c.human_decision_match
        hm_str = "✓" if hm is True else ("✗" if hm is False else "N/A")
        rows.append(
            {
                "Case ID": c.case_id,
                "Schema": "✓" if c.schema_valid else "✗",
                "Citation": f"{c.citation_completeness:.0%}",
                "Category": "✓" if c.category_match else "✗",
                "Fields": f"{c.required_field_completeness:.0%}",
                "HITL": hm_str,
                "All ✓": "✓" if c.all_correct else "✗",
            }
        )
    st.dataframe(
        rows,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Case ID": st.column_config.TextColumn(width="small"),
            "Schema": st.column_config.TextColumn(width="small"),
            "Citation": st.column_config.TextColumn(width="small"),
            "Category": st.column_config.TextColumn(width="small"),
            "Fields": st.column_config.TextColumn(width="small"),
            "HITL": st.column_config.TextColumn(width="small"),
            "All ✓": st.column_config.TextColumn(width="small"),
        },
    )


def _render_errors(errors: tuple[EvaluationErrorInfo, ...]) -> None:
    """渲染错误列表。"""
    if errors:
        st.subheader("Errors")
        for err in errors:
            st.error(f"Case `{err.case_id}`: {err.error}")


def run(client: ReqPilotApiClient | None = None) -> None:
    api = client if client is not None else _get_client()
    render_page_header("评估看板", "AI 评审质量与效果评估")

    try:
        baseline = api.get_phase7_baseline()
    except ConnectionError:
        show_connection_error()
        return
    except ApiError as e:
        if e.http_status == 503:
            show_service_unavailable(
                "Phase 7 baseline report 不可用。请确认已运行 evaluation 生成报告文件。"
            )
        else:
            show_error_safe(e.http_status, e.safe_message)
        return
    except UnexpectedResponse:
        show_unexpected_error()
        return

    # 概要
    st.subheader("概要")
    cols = st.columns(4)
    cols[0].metric("Dataset Version", baseline.dataset_version)
    cols[1].metric("Total Cases", baseline.total_cases)
    cols[2].metric("Executed", baseline.executed_cases)
    cols[3].metric("Failed", baseline.failed_cases)
    st.caption(f"Generated: {baseline.generated_at}")

    _render_model_status(baseline)
    _render_recommendation(baseline.recommendation)

    # Aggregate Metrics
    st.subheader("Aggregate Metrics")
    _render_metrics(baseline.aggregate_metrics)

    # Configurations
    _render_configurations(baseline.configurations)

    # Per-Case Results
    _render_case_table(baseline.per_case_results)

    # Errors
    _render_errors(baseline.errors)


if __name__ == "__main__":
    run()
