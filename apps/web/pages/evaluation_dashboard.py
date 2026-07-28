"""Evaluation Dashboard — 评估看板。

当前状态：backend-blocked。
Phase 5 有最小 Evaluation dataset（`evals/phase5/`，CLI runner），但无 HTTP API。
"""

from __future__ import annotations

import streamlit as st

from apps.web.api_client import ReqPilotApiClient
from apps.web.components.loading_states import show_no_selection
from apps.web.pages.project_workspace import clear_project_scoped_state, safe_parse_uuid

_CURRENT_PROJECT_ID_KEY = "current_project_id"


def run(client: ReqPilotApiClient | None = None) -> None:  # noqa: ARG001
    st.header("评估看板")
    st.caption("AI 评审质量与效果评估")

    project_id_str = st.session_state.get(_CURRENT_PROJECT_ID_KEY)
    if not project_id_str:
        show_no_selection("请先在「项目工作区」中选择一个项目")
        return
    project_id = safe_parse_uuid(project_id_str)
    if project_id is None:
        clear_project_scoped_state()
        st.warning("项目 ID 无效，已重置。请返回项目工作区重新选择。")
        return

    st.warning(
        "Evaluation Dashboard API 尚未实现。"
        "待后端提供 Evaluation HTTP API 后，本页面将支持指标展示。"
    )


if __name__ == "__main__":
    run()
