"""Workflow Status — 纯展示型 Workflow 状态组件。

状态以 API 返回值为输入，不在 UI 中复制状态转换规则。
只展示安全状态和 safe_error_code，不展示 processing_token、lease、
generation、worker_id、checkpoint 或 decision_id 原始 UUID。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import streamlit as st

if TYPE_CHECKING:
    from apps.web.api_client import WorkflowStatusInfo

_STATUS_ICONS: dict[str, str] = {
    "queued": "⏳",
    "running": "🔄",
    "awaiting_human": "👤",
    "completed": "✅",
    "failed": "❌",
}


def _safe_status_label(status: str) -> str:
    return _STATUS_ICONS.get(status, "❓") + " " + status


def workflow_status_badge(info: WorkflowStatusInfo) -> None:
    """渲染 Workflow 状态徽章——只展示安全字段。"""
    with st.container(border=True):
        # 状态行
        col_status, col_review = st.columns(2)
        with col_status:
            st.metric("Workflow 状态", _safe_status_label(info.workflow_status))
        with col_review:
            st.metric("ReviewRun 状态", info.review_run_status)

        # 是否需要人工审核
        if info.requires_human_review:
            st.info("👤 此工作流需要人工审核")

        # 安全错误码——只展示 safe_error_code，不展示内部 detail
        if info.safe_error_code:
            st.warning(f"错误码：{info.safe_error_code}")

        # 手动刷新提示
        st.caption("状态不会自动刷新，请手动重新加载页面查看最新状态。")
