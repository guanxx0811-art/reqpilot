"""AI Requirement Review — 对已存在的 ReviewRun 启动 Workflow 并查看状态。"""

from __future__ import annotations

from uuid import UUID, uuid4

import streamlit as st

from apps.web.api_client import (
    ApiError,
    ConnectionError,
    ReqPilotApiClient,
    UnexpectedResponse,
    WorkflowEnqueueInfo,
    WorkflowStatusInfo,
)
from apps.web.components.evidence_card import evidence_list
from apps.web.components.loading_states import (
    show_empty,
    show_error_safe,
    show_loading,
    show_no_selection,
    show_unexpected_error,
)
from apps.web.components.workflow_status import workflow_status_badge
from apps.web.pages.project_workspace import clear_project_scoped_state, safe_parse_uuid
from apps.web.ui_components import render_page_header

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

    render_page_header("AI 需求评审", "对已存在的 ReviewRun 启动 Workflow 并查看状态")
    _consume_flash()

    project_id_str = st.session_state.get(_CURRENT_PROJECT_ID_KEY)
    if not project_id_str:
        show_no_selection("请先在「项目工作区」中选择一个项目")
        return
    project_id = safe_parse_uuid(project_id_str)
    if project_id is None:
        clear_project_scoped_state()
        st.warning("项目 ID 无效，已重置。请返回项目工作区重新选择。")
        return

    st.info(
        "当前后端没有创建 ReviewRun 的 API。请输入已存在的 ReviewRun ID，然后启动 Workflow 执行。"
    )

    # ── ReviewRun ID 输入 ──
    review_run_id_str = st.text_input(
        "ReviewRun ID",
        value=st.session_state.get("current_review_run_id", ""),
        placeholder="输入已有的 ReviewRun UUID",
    )
    review_run_id = sync_review_run_state(review_run_id_str)

    # ── 入队按钮 ──
    submitted = st.session_state.get("enqueue_submitted", False)
    if st.button("入队执行", disabled=not review_run_id or submitted, key="enqueue_btn"):
        if review_run_id:
            _process_enqueue_submission(api, project_id, review_run_id, rerun=st.rerun)

    # ── 刷新状态 ──
    if st.button("刷新状态", disabled=not review_run_id, key="refresh_status"):
        st.rerun()

    # ── 状态展示 ──
    wf_id_str = st.session_state.get("current_workflow_execution_id")
    if wf_id_str and review_run_id:
        wf_id = safe_parse_uuid(wf_id_str)
        if wf_id is None:
            st.session_state.pop("current_workflow_execution_id", None)
        else:
            st.divider()
            st.subheader("工作流状态")
            _display_status(api, project_id, review_run_id, wf_id)

    # ── 检索 Evidence ──
    if review_run_id:
        st.divider()
        st.subheader("检索证据")
        query = st.text_input("检索查询", placeholder="输入关键词检索相关证据")
        if st.button("检索", disabled=not query.strip(), key="search_btn"):
            with show_loading("检索中…"):
                try:
                    result = api.search_evidence(project_id, query.strip(), limit=5)
                    st.caption(f"查询：{result.effective_query}")
                    if result.evidence:
                        evidence_list(list(result.evidence))
                    else:
                        show_empty("未找到相关证据")
                except ConnectionError as e:
                    show_error_safe(e.http_status, e.safe_message)
                except UnexpectedResponse as e:
                    show_unexpected_error(e.safe_message)
                except ApiError as e:
                    show_error_safe(e.http_status, e.safe_message)


# ── Production handlers ──


def _process_enqueue_submission(
    api: ReqPilotApiClient,
    project_id: UUID,
    review_run_id: UUID,
    *,
    rerun: object,
) -> bool:
    """Production enqueue handler。使用持久化 request_id 支持重试幂等。"""
    req_id_key = "enqueue_request_id"
    if req_id_key not in st.session_state:
        st.session_state[req_id_key] = str(uuid4())
    request_id = UUID(st.session_state[req_id_key])

    st.session_state["enqueue_submitted"] = True
    success = False
    try:
        result: WorkflowEnqueueInfo = api.enqueue_workflow(
            project_id,
            review_run_id,
            request_id,
        )
        st.session_state["current_workflow_execution_id"] = str(result.workflow_execution_id)
        _flash(f"工作流入队成功（ID: {str(result.workflow_execution_id)[:8]}…）")
        st.session_state.pop(req_id_key, None)
        success = True
    except ConnectionError:
        show_error_safe(0, "无法连接到 API 服务，请确认服务已启动")
    except UnexpectedResponse:
        show_unexpected_error("API 返回了非预期响应，请稍后重试")
        # 不确定结果：保留 request_id 以供重试复用
    except ApiError as e:
        show_error_safe(e.http_status, e.safe_message)
        if e.http_status in (404, 422):
            st.session_state.pop(req_id_key, None)
    finally:
        st.session_state["enqueue_submitted"] = False
    if success:
        rerun()  # type: ignore[operator]
    return success


def _display_status(
    api: ReqPilotApiClient,
    project_id: UUID,
    review_run_id: UUID,
    wf_id: UUID,
) -> None:
    """单次状态读取。"""
    try:
        info: WorkflowStatusInfo = api.get_workflow_status(
            project_id,
            review_run_id,
            wf_id,
        )
        workflow_status_badge(info)
        if info.requires_human_review:
            st.info("👤 需要人工审核 — 请前往「人工审核」页面处理")
    except ConnectionError as e:
        show_error_safe(e.http_status, e.safe_message)
    except ApiError as e:
        show_error_safe(e.http_status, e.safe_message)


def sync_review_run_state(raw_value: str) -> UUID | None:
    """同步 ReviewRun ID 输入，处理空值、非法、相同、切换。"""
    current = st.session_state.get("current_review_run_id")
    if not raw_value:
        # 输入为空：清除全部 ReviewRun 下游
        st.session_state.pop("current_review_run_id", None)
        st.session_state.pop("current_workflow_execution_id", None)
        st.session_state.pop("enqueue_request_id", None)
        st.session_state.pop("decision_submission_id", None)
        st.session_state.pop("ai_review_evidence", None)
        st.session_state.pop("human_review_evidence", None)
        return None
    new_id = safe_parse_uuid(raw_value)
    if new_id is None:
        # 非法输入：同上
        st.session_state.pop("current_review_run_id", None)
        st.session_state.pop("current_workflow_execution_id", None)
        st.session_state.pop("enqueue_request_id", None)
        st.session_state.pop("decision_submission_id", None)
        st.session_state.pop("ai_review_evidence", None)
        st.session_state.pop("human_review_evidence", None)
        st.warning("ReviewRun ID 无效，已重置")
        return None
    if current == str(new_id):
        # 相同：保留下游
        return new_id
    # 切换到新 ReviewRun
    st.session_state["current_review_run_id"] = str(new_id)
    st.session_state.pop("current_workflow_execution_id", None)
    st.session_state.pop("enqueue_request_id", None)
    st.session_state.pop("decision_submission_id", None)
    st.session_state.pop("ai_review_evidence", None)
    st.session_state.pop("human_review_evidence", None)
    return new_id


if __name__ == "__main__":
    run()
