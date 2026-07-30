"""Evaluation Dashboard — 评估看板（只读，通过 HTTP API）。"""

from __future__ import annotations

from datetime import datetime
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


def _fmt_time(ts: str | None) -> str:
    """将 ISO 时间戳格式化为 YYYY-MM-DD HH:mm。"""
    if not ts:
        return "—"
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return dt.strftime("%Y-%m-%d %H:%M")
    except (ValueError, TypeError):
        return ts[:16] if len(ts) >= 16 else ts


def _status_label(key: str) -> str:
    """内部状态 key → 中文展示。"""
    return {
        "ready_for_demo": "可用于演示",
        "completed": "已完成",
        "failed": "执行失败",
        "not_configured": "未配置",
        "unavailable": "暂不可用",
        "succeeded": "成功",
    }.get(key, key)


def _render_metrics(metrics: EvalMetricSet, prefix: str = "") -> None:
    """渲染六项评估指标。"""
    labels = [
        ("结构有效性", metrics.schema_valid_rate),
        ("引用完整度", metrics.avg_citation_completeness),
        ("字段完整度", metrics.avg_field_completeness),
        ("分类准确率", metrics.category_match_rate),
        ("人工判定一致", metrics.human_decision_match_rate),
        ("全项正确率", metrics.all_correct_rate),
    ]
    cols = st.columns(3)
    for i, (label, val) in enumerate(labels[:3]):
        cols[i].metric(f"{prefix}{label}", f"{val:.0%}")
    cols2 = st.columns(3)
    for i, (label, val) in enumerate(labels[3:]):
        cols2[i].metric(f"{prefix}{label}", f"{val:.0%}")


def _render_model_status(baseline: EvaluationBaselineInfo) -> None:
    """渲染模型使用状态。"""
    if not baseline.real_model_used:
        st.info("⚠️ 当前评估基于离线预测数据，未实时调用模型。指标仅供参考。")
    # Token 不可用时不在普通页面展示，仅放入收起的技术详情


def _render_recommendation(recommendation: str | None) -> None:
    if recommendation:
        st.caption(f"**评估结论**: {_status_label(recommendation)}")


def _render_configurations(configs: tuple[EvalConfiguration, ...]) -> None:
    """渲染评估配置列表。"""
    st.subheader("评估配置")
    for i, cfg in enumerate(configs):
        total = cfg.successful_cases + cfg.failed_cases
        with st.expander(
            f"评估配置 {i + 1}（{cfg.successful_cases}/{total} 用例通过）",
            expanded=False,
        ):
            cols = st.columns(4)
            cols[0].metric("模型角色", _status_label(cfg.model_role))
            cols[1].metric("提示词版本", cfg.prompt_version)
            cols[2].metric("证据条目上限", cfg.evidence_max_items)
            cols[3].metric("证据字符上限", cfg.evidence_max_chars)
            if cfg.latency_total_ms > 0:
                st.caption(f"总耗时: {cfg.latency_total_ms:.0f}ms")
            else:
                st.caption("总耗时: 未提供")
            _render_metrics(cfg.metrics)
            with st.expander("技术详情", expanded=False):
                st.caption(f"model_role: {cfg.model_role}")
                st.caption(f"prompt_version: {cfg.prompt_version}")
                st.caption("Token 用量: 当前评估未提供该指标")


def _render_case_table(cases: tuple[EvalCaseResult, ...]) -> None:
    """渲染逐用例结果表。"""
    st.subheader(f"逐用例结果（{len(cases)} 例）")
    rows: list[dict[str, Any]] = []
    for c in cases:
        hm = c.human_decision_match
        hm_str = "✓" if hm is True else ("✗" if hm is False else "N/A")
        rows.append(
            {
                "用例 ID": c.case_id,
                "结构": "✓" if c.schema_valid else "✗",
                "引用": f"{c.citation_completeness:.0%}",
                "分类": "✓" if c.category_match else "✗",
                "字段": f"{c.required_field_completeness:.0%}",
                "人工": hm_str,
                "全项": "✓" if c.all_correct else "✗",
            }
        )
    st.dataframe(
        rows,
        use_container_width=True,
        hide_index=True,
        column_config={
            "用例 ID": st.column_config.TextColumn(width="small"),
            "结构": st.column_config.TextColumn(width="small"),
            "引用": st.column_config.TextColumn(width="small"),
            "分类": st.column_config.TextColumn(width="small"),
            "字段": st.column_config.TextColumn(width="small"),
            "人工": st.column_config.TextColumn(width="small"),
            "全项": st.column_config.TextColumn(width="small"),
        },
    )


def _render_errors(errors: tuple[EvaluationErrorInfo, ...]) -> None:
    if errors:
        st.subheader("错误")
        for err in errors:
            st.error(f"用例 `{err.case_id}`: {err.error}")


def run(client: ReqPilotApiClient | None = None) -> None:
    api = client if client is not None else _get_client()
    render_page_header("评估看板", "AI 评审质量与效果评估", show_divider=False)

    try:
        baseline = api.get_phase7_baseline()
    except ConnectionError:
        show_connection_error()
        return
    except ApiError as e:
        if e.http_status == 503:
            show_service_unavailable("评估报告不可用。请确认已运行评估生成报告。")
        else:
            show_error_safe(e.http_status, e.safe_message)
        return
    except UnexpectedResponse:
        show_unexpected_error()
        return

    # ── 概要 ──
    st.subheader("概要")
    cols = st.columns(4)
    cols[0].metric("数据集版本", baseline.dataset_version)
    cols[1].metric("总用例数", baseline.total_cases)
    cols[2].metric("已执行", baseline.executed_cases)
    cols[3].metric("失败数", baseline.failed_cases)
    st.caption(f"生成时间: {_fmt_time(baseline.generated_at)}")

    _render_model_status(baseline)
    _render_recommendation(baseline.recommendation)

    # ── 聚合指标 ──
    st.subheader("聚合指标")
    _render_metrics(baseline.aggregate_metrics)

    # ── 评估配置 ──
    _render_configurations(baseline.configurations)

    # ── 逐用例结果 ──
    _render_case_table(baseline.per_case_results)

    # ── 错误 ──
    _render_errors(baseline.errors)


if __name__ == "__main__":
    run()
