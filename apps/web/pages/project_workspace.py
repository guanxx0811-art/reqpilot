"""Project Workspace — 项目工作区页面。"""

from __future__ import annotations

from uuid import UUID

import streamlit as st

from apps.web.api_client import ApiError, ConnectionError, ReqPilotApiClient, UnexpectedResponse
from apps.web.components.loading_states import (
    show_empty,
    show_error_safe,
    show_loading,
    show_unexpected_error,
)

_API_CLIENT_KEY = "_reqpilot_api_client"
_CURRENT_PROJECT_ID_KEY = "current_project_id"
_CURRENT_PROJECT_INFO_KEY = "_current_project_info"
_PROJECT_LIST_KEY = "_project_list"

# 切换 Project 时必须清理的全部 key
_PROJECT_SCOPED_KEYS = (
    "current_document_id",
    "current_version_id",
    "current_review_run_id",
    "current_workflow_execution_id",
    "_document_list",
    "_version_list",
    "upload_target_doc",
    "paste_target_doc",
    "upload_submitted",
)


def _get_client() -> ReqPilotApiClient:
    if _API_CLIENT_KEY not in st.session_state:
        st.session_state[_API_CLIENT_KEY] = ReqPilotApiClient()
    return st.session_state[_API_CLIENT_KEY]  # type: ignore[no-any-return]


def _clear_downstream_state() -> None:
    for key in _PROJECT_SCOPED_KEYS:
        st.session_state.pop(key, None)


def _clear_project_selection() -> None:
    st.session_state.pop(_CURRENT_PROJECT_ID_KEY, None)
    st.session_state.pop(_CURRENT_PROJECT_INFO_KEY, None)
    _clear_downstream_state()


def safe_parse_uuid(value: object) -> UUID | None:
    """安全解析 UUID 字符串，非字符串或非法值返回 None。"""
    if not isinstance(value, str):
        return None
    try:
        return UUID(value)
    except (ValueError, AttributeError):
        return None


# ── 页面入口 ──


def run(client: ReqPilotApiClient | None = None) -> None:
    api = client if client is not None else _get_client()

    st.header("项目工作区")
    st.caption("管理您的需求分析项目")

    # ── 校验当前 project_id ──
    current_id_raw = st.session_state.get(_CURRENT_PROJECT_ID_KEY)
    if current_id_raw is not None and safe_parse_uuid(current_id_raw) is None:
        _clear_project_selection()
        st.warning("项目 ID 无效，已重置选择。请重新选择项目。")

    # ── 加载 Project 列表 ──
    with show_loading("加载项目列表…"):
        try:
            projects = api.list_projects()
        except ConnectionError as e:
            show_error_safe(e.http_status, e.safe_message)
            return
        except UnexpectedResponse as e:
            show_unexpected_error(e.safe_message)
            return
        except ApiError as e:
            show_error_safe(e.http_status, e.safe_message)
            return

    st.session_state[_PROJECT_LIST_KEY] = projects

    # ── 列表为空时清理 ──
    if not projects:
        show_empty("暂无项目，请创建一个新项目")
        _clear_project_selection()
        with st.expander("＋ 创建新项目", expanded=True):
            _create_project_form(api)
        return

    # ── 创建 Project ──
    with st.expander("＋ 创建新项目", expanded=False):
        _create_project_form(api)

    # ── 验证当前选择的 project 仍在列表中 ──
    current_id = st.session_state.get(_CURRENT_PROJECT_ID_KEY)
    if current_id is not None:
        pid = safe_parse_uuid(current_id)
        if pid is not None and not any(p.id == pid for p in projects):
            _clear_project_selection()
            st.warning("当前选择的项目已不存在，请重新选择。")

    # ── Project 列表 ──
    st.divider()
    st.subheader("项目列表")

    current_id = st.session_state.get(_CURRENT_PROJECT_ID_KEY)
    for project in projects:
        pid_str = str(project.id)
        is_selected = current_id == pid_str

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
        info = st.session_state.get(_CURRENT_PROJECT_INFO_KEY, {})
        st.subheader(f"当前项目：{info.get('name', current_id[:8])}")
        if info.get("description"):
            st.caption(info["description"])
        st.caption(f"状态：{info.get('status', '—')}　|　ID：{current_id[:8]}…")


def _create_project_form(api: ReqPilotApiClient) -> None:
    with st.form("create_project_form", clear_on_submit=True):
        name = st.text_input("项目名称", placeholder="输入项目名称")
        description = st.text_area("项目描述（可选）", placeholder="输入项目描述")
        submitted = st.form_submit_button("创建项目", disabled=not name.strip())
        if submitted and name.strip():
            with show_loading("创建项目中…"):
                try:
                    new_project = api.create_project(
                        name=name.strip(), description=description.strip() or None
                    )
                    st.success(f"项目「{new_project.name}」创建成功")
                    st.session_state[_PROJECT_LIST_KEY] = api.list_projects()
                    st.rerun()
                except ConnectionError as e:
                    show_error_safe(e.http_status, e.safe_message)
                except UnexpectedResponse as e:
                    show_unexpected_error(e.safe_message)
                except ApiError as e:
                    show_error_safe(e.http_status, e.safe_message)


if __name__ == "__main__":
    run()
