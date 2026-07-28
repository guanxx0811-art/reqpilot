"""Project Workspace — 项目工作区页面。

显示 Project 列表、创建 Project、选择当前 Project。
将 project_id 保存到 st.session_state，切换 Project 时清理失效的下游选择。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import streamlit as st

from apps.web.api_client import (
    ApiError,
    ConnectionError,
    ReqPilotApiClient,
    UnexpectedResponse,
)
from apps.web.components.loading_states import (
    show_connection_error,
    show_empty,
    show_error_safe,
    show_unexpected_error,
)

if TYPE_CHECKING:
    pass

_API_CLIENT_KEY = "_reqpilot_api_client"
_CURRENT_PROJECT_ID_KEY = "current_project_id"
_CURRENT_PROJECT_INFO_KEY = "_current_project_info"
_PROJECT_LIST_KEY = "_project_list"


def _get_client() -> ReqPilotApiClient:
    """获取或创建共享 API client。"""
    if _API_CLIENT_KEY not in st.session_state:
        st.session_state[_API_CLIENT_KEY] = ReqPilotApiClient()
    return st.session_state[_API_CLIENT_KEY]  # type: ignore[no-any-return]


def _clear_downstream_state() -> None:
    """清理 Project 下游的选择状态。"""
    keys_to_clear = [
        "current_document_id",
        "current_version_id",
        "current_review_run_id",
        "current_workflow_execution_id",
        "_document_list",
        "_version_list",
    ]
    for key in keys_to_clear:
        if key in st.session_state:
            del st.session_state[key]


# ── 页面入口 ──


def run() -> None:
    st.header("项目工作区")
    st.caption("管理您的需求分析项目")

    client = _get_client()

    # 加载 Project 列表
    try:
        projects = client.list_projects()
    except ConnectionError:
        show_connection_error()
        return
    except UnexpectedResponse as e:
        show_unexpected_error(e.safe_message)
        return
    except ApiError as e:
        show_error_safe(e.http_status, e.safe_error_code, e.safe_message)
        return

    st.session_state[_PROJECT_LIST_KEY] = projects

    # ── 创建 Project ──
    with st.expander("＋ 创建新项目", expanded=(len(projects) == 0)):
        name = st.text_input("项目名称", key="new_project_name", placeholder="输入项目名称")
        description = st.text_area(
            "项目描述（可选）", key="new_project_desc", placeholder="输入项目描述"
        )
        submitted = st.button(
            "创建项目",
            key="create_project_btn",
            disabled=not name.strip(),
        )
        if submitted and name.strip():
            try:
                new_project = client.create_project(
                    name=name.strip(),
                    description=description.strip() or None,
                )
                st.success(f"项目「{new_project.name}」创建成功")
                st.session_state[_PROJECT_LIST_KEY] = client.list_projects()
                st.rerun()
            except ConnectionError:
                show_connection_error()
            except ApiError as e:
                show_error_safe(e.http_status, e.safe_error_code, e.safe_message)

    # ── Project 列表 ──
    st.divider()

    current_projects = st.session_state.get(_PROJECT_LIST_KEY, [])
    if not current_projects:
        show_empty("暂无项目，请创建一个新项目")
        if _CURRENT_PROJECT_ID_KEY in st.session_state:
            del st.session_state[_CURRENT_PROJECT_ID_KEY]
        return

    st.subheader("项目列表")

    for project in current_projects:
        pid_str = str(project.id)
        is_selected = st.session_state.get(_CURRENT_PROJECT_ID_KEY) == pid_str

        with st.container(border=True):
            col_main, col_btn = st.columns([8, 2])
            with col_main:
                status_tag = "🟢" if project.status == "active" else "📦"
                st.markdown(f"{status_tag} **{project.name}**")
                if project.description:
                    st.caption(project.description)
                st.caption(f"创建于 {project.created_at[:10]}")
            with col_btn:
                if is_selected:
                    st.success("已选择", icon="✅")
                else:
                    if st.button("选择", key=f"select_{pid_str}"):
                        st.session_state[_CURRENT_PROJECT_ID_KEY] = pid_str
                        st.session_state[_CURRENT_PROJECT_INFO_KEY] = {
                            "id": pid_str,
                            "name": project.name,
                            "description": project.description,
                            "status": project.status,
                        }
                        _clear_downstream_state()
                        st.rerun()

    # ── 当前选中 Project 信息 ──
    current_id = st.session_state.get(_CURRENT_PROJECT_ID_KEY)
    if current_id:
        st.divider()
        current_info = st.session_state.get(_CURRENT_PROJECT_INFO_KEY, {})
        st.subheader(f"当前项目：{current_info.get('name', current_id[:8])}")
        if current_info.get("description"):
            st.caption(current_info["description"])
        st.caption(f"状态：{current_info.get('status', '—')}　|　ID：{current_id[:8]}…")


# Streamlit page entry
if __name__ == "__main__":
    run()
else:
    run()
