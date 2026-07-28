"""AI Requirement Review — 发起评审并查看状态。"""

from __future__ import annotations

from uuid import UUID, uuid4

import streamlit as st

from apps.web.api_client import ApiError, ConnectionError, ReqPilotApiClient, UnexpectedResponse
from apps.web.components.evidence_card import evidence_list
from apps.web.components.loading_states import (
    show_error_safe,
    show_loading,
    show_no_selection,
    show_unexpected_error,
)
from apps.web.components.workflow_status import workflow_status_badge
from apps.web.pages.project_workspace import safe_parse_uuid

_API_CLIENT_KEY = "_reqpilot_api_client"
_CURRENT_PROJECT_ID_KEY = "current_project_id"
_FLASH_KEY = "_flash_message"


def _get_client() -> ReqPilotApiClient:
    if _API_CLIENT_KEY not in st.session_state:
        st.session_state[_API_CLIENT_KEY] = ReqPilotApiClient()
    result = st.session_state[_API_CLIENT_KEY]
    assert isinstance(result, ReqPilotApiClient)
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

    st.header("AI 需求评审")
    st.caption("发起 AI 驱动的需求分析，查看评审状态和证据")
    _consume_flash()

    project_id_str = st.session_state.get(_CURRENT_PROJECT_ID_KEY)
    if not project_id_str:
        show_no_selection("请先在「项目工作区」中选择一个项目")
        return
    project_id = safe_parse_uuid(project_id_str)
    if project_id is None:
        st.warning("项目 ID 无效，已重置。请返回项目工作区重新选择。")
        return

    # ── 加载文档列表（用于选择 ReviewRun source）──
    with show_loading("加载文档列表…"):
        try:
            documents = api.list_documents(project_id)
        except ConnectionError as e:
            show_error_safe(e.http_status, e.safe_message)
            return
        except ApiError as e:
            show_error_safe(e.http_status, e.safe_message)
            return

    # ── 发起评审 ──
    st.subheader("发起评审")

    review_run_id_str = st.text_input(
        "ReviewRun ID",
        value=st.session_state.get("current_review_run_id", ""),
        placeholder="输入 ReviewRun 的 UUID",
        help="当前无创建 ReviewRun 的 API；请输入已知的 ReviewRun ID",
    )
    review_run_id = safe_parse_uuid(review_run_id_str)

    if review_run_id:
        st.session_state["current_review_run_id"] = str(review_run_id)

    col1, col2 = st.columns(2)
    with col1:
        if st.button("入队执行", disabled=not review_run_id, key="enqueue_btn"):
            if review_run_id:
                _enqueue_workflow(api, project_id, review_run_id)
    with col2:
        current_wf = st.session_state.get("current_workflow_execution_id")
        if st.button("刷新状态", disabled=not (review_run_id and current_wf), key="refresh_status"):
            if review_run_id and current_wf:
                _fetch_status(api, project_id, review_run_id, UUID(current_wf))

    # ── 工作流状态 ──
    wf_id_str = st.session_state.get("current_workflow_execution_id")
    if wf_id_str and review_run_id:
        st.divider()
        st.subheader("工作流状态")
        with show_loading("加载状态…"):
            _fetch_status(api, project_id, review_run_id, UUID(wf_id_str))

    # ── 检索 Evidence ──
    if review_run_id and documents:
        st.divider()
        st.subheader("检索证据")
        query = st.text_input("检索查询", placeholder="输入关键词检索相关证据")
        if st.button("检索", disabled=not query.strip(), key="search_btn"):
            with show_loading("检索中…"):
                try:
                    result = api.search_evidence(project_id, query.strip(), limit=5)
                    st.caption(f"查询：{result.effective_query}")
                    evidence_list(list(result.evidence))
                except ConnectionError as e:
                    show_error_safe(e.http_status, e.safe_message)
                except ApiError as e:
                    show_error_safe(e.http_status, e.safe_message)

    st.divider()
    st.caption(
        "提示：当前 API 不支持创建 ReviewRun、列出 ReviewRun 或列出 Requirement。"
        "请使用已知 ID 操作。工作流状态不会自动刷新。"
    )


def _enqueue_workflow(api: ReqPilotApiClient, project_id: UUID, review_run_id: UUID) -> None:
    submission_id = uuid4()
    try:
        data = api.enqueue_workflow(project_id, review_run_id, submission_id)
        wf_id = data.get("workflow_execution_id")
        if isinstance(wf_id, str):
            st.session_state["current_workflow_execution_id"] = wf_id
        _flash(f"工作流入队成功（ID: {str(wf_id)[:8]}…）")
        st.rerun()
    except ConnectionError as e:
        show_error_safe(e.http_status, e.safe_message)
    except UnexpectedResponse as e:
        show_unexpected_error(e.safe_message)
    except ApiError as e:
        show_error_safe(e.http_status, e.safe_message)


def _fetch_status(
    api: ReqPilotApiClient,
    project_id: UUID,
    review_run_id: UUID,
    wf_id: UUID,
) -> None:
    try:
        data = api.get_workflow_status(project_id, review_run_id, wf_id)
        wf_status = str(data.get("workflow_status", ""))
        rr_status = str(data.get("review_run_status", ""))
        requires = bool(data.get("requires_human_review", False))
        error_code = data.get("safe_error_code")

        from apps.web.api_client import WorkflowStatusInfo

        info = WorkflowStatusInfo(
            workflow_execution_id=wf_id,
            workflow_status=wf_status,
            review_run_status=rr_status,
            requires_human_review=requires,
            safe_error_code=str(error_code) if error_code else None,
        )
        workflow_status_badge(info)

        if requires:
            st.info("👤 需要人工审核 — 请前往「人工审核」页面处理")
    except ConnectionError as e:
        show_error_safe(e.http_status, e.safe_message)
    except ApiError as e:
        show_error_safe(e.http_status, e.safe_message)


if __name__ == "__main__":
    run()
