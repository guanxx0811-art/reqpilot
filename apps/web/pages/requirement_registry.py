"""Requirement Registry — 需求登记表（只读）。"""

from __future__ import annotations

import streamlit as st

from apps.web.api_client import ReqPilotApiClient
from apps.web.components.loading_states import (
    show_empty,
    show_no_selection,
)
from apps.web.pages.project_workspace import safe_parse_uuid

_API_CLIENT_KEY = "_reqpilot_api_client"
_CURRENT_PROJECT_ID_KEY = "current_project_id"


def _get_client() -> ReqPilotApiClient:
    if _API_CLIENT_KEY not in st.session_state:
        st.session_state[_API_CLIENT_KEY] = ReqPilotApiClient()
    result = st.session_state[_API_CLIENT_KEY]
    assert isinstance(result, ReqPilotApiClient)
    return result


def run(client: ReqPilotApiClient | None = None) -> None:  # noqa: ARG001
    st.header("需求登记表")
    st.caption("查看和管理已确认的需求")

    project_id_str = st.session_state.get(_CURRENT_PROJECT_ID_KEY)
    if not project_id_str:
        show_no_selection("请先在「项目工作区」中选择一个项目")
        return
    project_id = safe_parse_uuid(project_id_str)
    if project_id is None:
        st.warning("项目 ID 无效")
        return

    st.info(
        "需求登记表 API 尚未实现。"
        "当前 Phase 5 后端已具备 Requirement、RequirementVersion、Evidence 的完整领域模型和持久化，"
        "但缺少 HTTP API route。需求数据可通过已完成的 ReviewRun 在 PostgreSQL 中查询。"
    )
    show_empty("暂无 API 可读取的需求数据")

    st.divider()
    st.subheader("可用数据预览")

    # 展示当前项目上下文
    st.caption(f"当前项目 ID：{project_id_str[:8]}…")
    review_run_id = st.session_state.get("current_review_run_id", "")
    if review_run_id:
        st.caption(f"当前 ReviewRun ID：{review_run_id[:8]}…")
    else:
        st.caption("未关联 ReviewRun")

    # ── 预计可用的过滤控件（仅展示 UI，不连接数据）──
    st.divider()
    st.subheader("过滤器（预览）")
    col1, col2 = st.columns(2)
    with col1:
        st.selectbox("状态", ["全部", "Draft", "Confirmed", "Rejected"], disabled=True)
    with col2:
        st.text_input("关键词搜索", placeholder="输入关键词", disabled=True)
    st.caption("过滤功能将在 API 可用后激活")


if __name__ == "__main__":
    run()
