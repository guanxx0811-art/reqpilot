"""Evaluation Dashboard — 评估看板。"""

from __future__ import annotations

import streamlit as st

from apps.web.api_client import ReqPilotApiClient
from apps.web.components.loading_states import show_empty, show_no_selection
from apps.web.pages.project_workspace import safe_parse_uuid

_API_CLIENT_KEY = "_reqpilot_api_client"
_CURRENT_PROJECT_ID_KEY = "current_project_id"


def _get_client() -> ReqPilotApiClient:
    if _API_CLIENT_KEY not in st.session_state:
        st.session_state[_API_CLIENT_KEY] = ReqPilotApiClient()
    result = st.session_state[_API_CLIENT_KEY]
    assert isinstance(result, ReqPilotApiClient)
    return result


def run(client: ReqPilotApiClient | None = None) -> None:
    st.header("评估看板")
    st.caption("AI 评审质量与效果评估")

    project_id_str = st.session_state.get(_CURRENT_PROJECT_ID_KEY)
    if not project_id_str:
        show_no_selection("请先在「项目工作区」中选择一个项目")
        return
    project_id = safe_parse_uuid(project_id_str)
    if project_id is None:
        st.warning("项目 ID 无效")
        return

    # ── API 缺口说明 ──
    st.info(
        "Evaluation Dashboard API 尚未实现。"
        "当前 Phase 5 已完成最小 Evaluation dataset（`evals/phase5/`，3 Case JSONL）"
        "和确定性指标框架（6 项指标），但均为 CLI runner，未暴露 HTTP API。"
    )

    # ── 演示性指标展示 ──
    st.divider()
    st.subheader("指标概览（演示）")

    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("ReviewRun 总数", "—")
    with col2:
        st.metric("已完成", "—")
    with col3:
        st.metric("待审核", "—")

    col4, col5 = st.columns(2)
    with col4:
        st.metric("需求总数", "—")
    with col5:
        st.metric("确认需求", "—")

    st.caption("以上指标需 Evaluation HTTP API 可用后才能填充真实数据。")

    # ── 状态分布（演示）──
    st.subheader("状态分布（演示）")
    show_empty("暂无数据")

    st.divider()
    st.caption("提示：Phase 7 将实现正式 Evaluation API、至少 20 Case 测试集和模型质量指标对比。")


if __name__ == "__main__":
    run()
