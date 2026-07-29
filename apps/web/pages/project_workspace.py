"""Project Workspace — 项目工作区页面。"""

from __future__ import annotations

from uuid import UUID

import streamlit as st

from apps.web.api_client import (
    ApiError,
    ConnectionError,
    ProjectInfo,
    ReqPilotApiClient,
    UnexpectedResponse,
)
from apps.web.components.loading_states import (
    show_empty,
    show_error_safe,
    show_loading,
    show_unexpected_error,
)
from apps.web.ui_components import render_page_header

_API_CLIENT_KEY = "_reqpilot_api_client"
_CURRENT_PROJECT_ID_KEY = "current_project_id"
_CURRENT_PROJECT_INFO_KEY = "_current_project_info"
_PROJECT_LIST_KEY = "_project_list"
_FLASH_KEY = "_flash_message"

_PROJECT_SCOPED_KEYS = (
    "current_document_id",
    "current_version_id",
    "current_review_run_id",
    "current_workflow_execution_id",
    "current_requirement_id",
    "_document_list",
    "_version_list",
    "upload_target_doc",
    "paste_target_doc",
    "upload_submitted",
    "enqueue_submitted",
    "decision_submitted",
    "enqueue_request_id",
    "decision_submission_id",
    "ai_review_evidence",
    "human_review_evidence",
)


def _get_client() -> ReqPilotApiClient:
    if _API_CLIENT_KEY not in st.session_state:
        st.session_state[_API_CLIENT_KEY] = ReqPilotApiClient()
    result = st.session_state[_API_CLIENT_KEY]
    assert isinstance(result, ReqPilotApiClient)
    return result


def _flash(message: str, kind: str = "success") -> None:
    st.session_state[_FLASH_KEY] = (kind, message)


def _consume_flash() -> None:
    """读取并清除 flash 消息。"""
    msg = st.session_state.pop(_FLASH_KEY, None)
    if msg is None:
        return
    kind, text = msg
    if kind == "success":
        st.success(text)
    elif kind == "warning":
        st.warning(text)
    elif kind == "error":
        st.error(text)


def clear_project_scoped_state() -> None:
    """清理所有 Project-scoped 状态。由 Project 切换和非法 Project ID 处理调用。"""
    st.session_state.pop(_CURRENT_PROJECT_ID_KEY, None)
    st.session_state.pop(_CURRENT_PROJECT_INFO_KEY, None)
    for key in _PROJECT_SCOPED_KEYS:
        st.session_state.pop(key, None)


def _clear_downstream_state() -> None:
    for key in _PROJECT_SCOPED_KEYS:
        st.session_state.pop(key, None)


def _clear_project_selection() -> None:
    st.session_state.pop(_CURRENT_PROJECT_ID_KEY, None)
    st.session_state.pop(_CURRENT_PROJECT_INFO_KEY, None)
    _clear_downstream_state()


def safe_parse_uuid(value: object) -> UUID | None:
    if not isinstance(value, str):
        return None
    try:
        return UUID(value)
    except (ValueError, AttributeError):
        return None


def select_project(project_info: dict[str, object]) -> None:
    """纯状态函数：选择 Project 并清理下游。"""
    pid = project_info["id"]
    st.session_state[_CURRENT_PROJECT_ID_KEY] = pid
    st.session_state[_CURRENT_PROJECT_INFO_KEY] = {
        "id": pid,
        "name": project_info["name"],
        "description": project_info.get("description"),
        "status": project_info.get("status", "active"),
    }
    _clear_downstream_state()


# ── 页面入口 ──


def run(client: ReqPilotApiClient | None = None) -> None:
    api = client if client is not None else _get_client()

    render_page_header("项目中心", "管理您的需求分析项目")

    _consume_flash()

    # 校验当前 project_id
    current_id_raw = st.session_state.get(_CURRENT_PROJECT_ID_KEY)
    if current_id_raw is not None and safe_parse_uuid(current_id_raw) is None:
        _clear_project_selection()
        st.warning("项目 ID 无效，已重置选择。请重新选择项目。")

    # 加载列表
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

    if not projects:
        show_empty("暂无项目，请创建一个新项目")
        _clear_project_selection()
        with st.expander("＋ 创建新项目", expanded=True):
            _create_project_form(api)
        return

    # 验证当前 project 仍在列表中（在渲染表单之前）
    current_id = st.session_state.get(_CURRENT_PROJECT_ID_KEY)
    if current_id is not None:
        pid = safe_parse_uuid(current_id)
        if pid is not None and not any(p.id == pid for p in projects):
            _clear_project_selection()
            st.warning("当前选择的项目已不存在，请重新选择。")

    with st.expander("＋ 创建新项目", expanded=False):
        _create_project_form(api)

    st.divider()
    st.subheader("项目列表")

    current_id = st.session_state.get(_CURRENT_PROJECT_ID_KEY)
    for project in projects:
        pid_str = str(project.id)
        is_selected = current_id == pid_str

        with st.container(border=True):
            col_main, col_btn = st.columns([8, 2])
            with col_main:
                tag = "🟢" if project.status == "active" else "📦"
                st.markdown(f"{tag} **{project.name}**")
                if project.description:
                    st.caption(project.description)
                st.caption(f"创建于 {project.created_at[:10]}")
            with col_btn:
                if is_selected:
                    st.success("已选择", icon="✅")
                else:
                    if st.button("选择", key=f"select_{pid_str}"):
                        select_project(
                            {
                                "id": pid_str,
                                "name": project.name,
                                "description": project.description,
                                "status": project.status,
                            }
                        )
                        st.rerun()

    current_id = st.session_state.get(_CURRENT_PROJECT_ID_KEY)
    if current_id:
        st.divider()
        info = st.session_state.get(_CURRENT_PROJECT_INFO_KEY, {})
        st.subheader(f"当前项目：{info.get('name', current_id[:8])}")
        if info.get("description"):
            st.caption(str(info["description"]))
        st.caption(f"状态：{info.get('status', '—')}　|　ID：{current_id[:8]}…")


def perform_create_project(
    api: ReqPilotApiClient, name: str, description: str | None
) -> ProjectInfo:
    """调用 API 创建 Project，异常原样传播。"""
    return api.create_project(name, description)


def _create_project_form(api: ReqPilotApiClient) -> None:
    with st.form("create_project_form", clear_on_submit=True):
        name = st.text_input("项目名称", placeholder="输入项目名称")
        description = st.text_area("项目描述（可选）", placeholder="输入项目描述")
        submitted = st.form_submit_button("创建项目", disabled=not name.strip())
        if submitted and name.strip():
            with show_loading("创建项目中…"):
                try:
                    new_project = perform_create_project(
                        api, name=name.strip(), description=description.strip() or None
                    )
                except ConnectionError as e:
                    show_error_safe(e.http_status, e.safe_message)
                    return
                except UnexpectedResponse as e:
                    show_unexpected_error(e.safe_message)
                    return
                except ApiError as e:
                    show_error_safe(e.http_status, e.safe_message)
                    return
            _flash(f"项目「{new_project.name}」创建成功")
            st.rerun()


if __name__ == "__main__":
    run()
