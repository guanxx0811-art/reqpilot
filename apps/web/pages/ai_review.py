"""AI Requirement Review — ReviewRun 列表、启动 Workflow、查看状态与证据。"""

from __future__ import annotations

from uuid import UUID, uuid4

import streamlit as st

from apps.web.api_client import (
    ApiError,
    ConnectionError,
    ReqPilotApiClient,
    ReviewRunSummaryInfo,
    UnexpectedResponse,
    WorkflowEnqueueInfo,
    WorkflowStatusInfo,
)
from apps.web.components.loading_states import (
    show_empty,
    show_error_safe,
    show_loading,
    show_no_selection,
    show_unexpected_error,
)
from apps.web.layout import render_project_header_card
from apps.web.pages.project_workspace import clear_project_scoped_state, safe_parse_uuid
from apps.web.ui_components import render_page_header, render_status_badge

_API_CLIENT_KEY = "_reqpilot_api_client"
_CURRENT_PROJECT_ID_KEY = "current_project_id"
_FLASH_KEY = "_flash_message"
_REVIEW_RUNS_CACHE = "_review_runs_list"


def _load_project_list(api: ReqPilotApiClient) -> list[object]:
    try:
        return list(api.list_project_overviews())
    except Exception:
        return []


def _get_client() -> ReqPilotApiClient:
    result = st.session_state.get(_API_CLIENT_KEY)
    if result is None or not hasattr(result, "enqueue_workflow"):
        result = ReqPilotApiClient()
        st.session_state[_API_CLIENT_KEY] = result
    return result


def _flash(message: str, kind: str = "success") -> None:
    st.session_state[_FLASH_KEY] = (kind, message)


def _consume_flash() -> None:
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


def run(client: ReqPilotApiClient | None = None) -> None:
    api = client if client is not None else _get_client()

    render_page_header("AI 需求评审", "查看 ReviewRun 并启动 AI 分析工作流")
    _consume_flash()

    project_id_str = st.session_state.get(_CURRENT_PROJECT_ID_KEY)
    if not project_id_str:
        show_no_selection("请先在「项目中心」选择一个项目")
        return
    project_id = safe_parse_uuid(project_id_str)
    if project_id is None:
        clear_project_scoped_state()
        st.warning("项目 ID 无效，已重置。请返回项目中心重新选择。")
        return

    render_project_header_card(projects=_load_project_list(api))

    # ── ReviewRun 列表 ──
    with show_loading("加载 ReviewRun 列表…"):
        try:
            review_runs = api.list_review_runs(project_id)
        except ConnectionError as e:
            show_error_safe(e.http_status, e.safe_message)
            return
        except UnexpectedResponse as e:
            show_unexpected_error(e.safe_message)
            return
        except ApiError as e:
            show_error_safe(e.http_status, e.safe_message)
            return

    st.session_state[_REVIEW_RUNS_CACHE] = review_runs

    if not review_runs:
        show_empty("暂无 ReviewRun，请先创建 ReviewRun 再启动 AI 评审")
        return

    # ── ReviewRun 表格 ──
    st.subheader(f"ReviewRun 列表（{len(review_runs)}）")
    _render_review_run_table(api, project_id, review_runs)

    # ── 选中 ReviewRun 的操作 ──
    review_run_id = _sync_selected_review_run(review_runs)

    if review_run_id:
        st.divider()
        st.subheader("工作流操作")

        col_enqueue, col_refresh = st.columns(2)
        with col_enqueue:
            submitted = st.session_state.get("enqueue_submitted", False)
            if st.button("入队执行", disabled=submitted, key="enqueue_btn"):
                _process_enqueue_submission(api, project_id, review_run_id, rerun=st.rerun)
        with col_refresh:
            if st.button("刷新状态", key="refresh_status"):
                st.rerun()

        # 工作流状态
        _display_workflow_status(api, project_id, review_run_id)


def _render_review_run_table(
    api: ReqPilotApiClient,
    project_id: UUID,
    review_runs: list[ReviewRunSummaryInfo],
) -> None:
    """渲染 ReviewRun 选择表格。"""
    current_rr = st.session_state.get("current_review_run_id")
    for rr in review_runs:
        rid = str(rr.id)
        is_selected = current_rr == rid
        with st.container(border=True):
            col1, col2, col3 = st.columns([5, 3, 2])
            with col1:
                prefix = "▶ " if is_selected else ""
                goal_text = rr.review_goal or "（无目标描述）"
                st.markdown(f"**{prefix}{goal_text}**")
                st.caption(f"ID: {rid[:8]}…")
            with col2:
                render_status_badge(rr.status)
                if rr.created_at:
                    st.caption(f"创建：{rr.created_at[:10]}")
            with col3:
                if not is_selected:
                    if st.button("选择", key=f"sel_rr_{rid}"):
                        st.session_state["current_review_run_id"] = rid
                        st.session_state.pop("current_workflow_execution_id", None)
                        st.session_state.pop("enqueue_request_id", None)
                        st.rerun()


def _sync_selected_review_run(
    review_runs: list[ReviewRunSummaryInfo],
) -> UUID | None:
    """同步选中的 ReviewRun ID，验证其仍在列表中。"""
    current = st.session_state.get("current_review_run_id")
    if not current:
        return None
    pid = safe_parse_uuid(current)
    if pid is None or not any(rr.id == pid for rr in review_runs):
        st.session_state.pop("current_review_run_id", None)
        st.session_state.pop("current_workflow_execution_id", None)
        st.warning("选中的 ReviewRun 已不存在，请重新选择。")
        return None
    return pid


def _display_workflow_status(
    api: ReqPilotApiClient,
    project_id: UUID,
    review_run_id: UUID,
) -> None:
    """显示当前 Workflow 执行状态。"""
    wf_id_str = st.session_state.get("current_workflow_execution_id")
    if not wf_id_str:
        st.info("尚未入队执行。请点击「入队执行」启动 AI 分析。")
        return
    wf_id = safe_parse_uuid(wf_id_str)
    if wf_id is None:
        st.session_state.pop("current_workflow_execution_id", None)
        return
    try:
        info: WorkflowStatusInfo = api.get_workflow_status(project_id, review_run_id, wf_id)
        from apps.web.components.workflow_status import workflow_status_badge

        workflow_status_badge(info)
        if info.requires_human_review:
            st.info("👤 需要人工审核 — 请前往「人工审核」页面处理")
    except ConnectionError as e:
        show_error_safe(e.http_status, e.safe_message)
    except ApiError as e:
        show_error_safe(e.http_status, e.safe_message)


# ── Enqueue handler ──


def _process_enqueue_submission(
    api: ReqPilotApiClient,
    project_id: UUID,
    review_run_id: UUID,
    *,
    rerun: object,
) -> bool:
    req_id_key = "enqueue_request_id"
    if req_id_key not in st.session_state:
        st.session_state[req_id_key] = str(uuid4())
    request_id = UUID(st.session_state[req_id_key])

    st.session_state["enqueue_submitted"] = True
    success = False
    try:
        result: WorkflowEnqueueInfo = api.enqueue_workflow(project_id, review_run_id, request_id)
        st.session_state["current_workflow_execution_id"] = str(result.workflow_execution_id)
        _flash(f"工作流入队成功（ID: {str(result.workflow_execution_id)[:8]}…）")
        st.session_state.pop(req_id_key, None)
        success = True
    except ConnectionError:
        show_error_safe(0, "无法连接到 API 服务")
    except UnexpectedResponse:
        show_unexpected_error("API 返回了非预期响应")
    except ApiError as e:
        show_error_safe(e.http_status, e.safe_message)
        if e.http_status in (404, 422):
            st.session_state.pop(req_id_key, None)
    finally:
        st.session_state["enqueue_submitted"] = False
    if success:
        rerun()  # type: ignore[operator]
    return success


if __name__ == "__main__":
    run()
