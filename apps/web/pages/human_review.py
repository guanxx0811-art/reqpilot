"""Human Review — 人工审核决策页面。"""

from __future__ import annotations

from uuid import UUID, uuid4

import streamlit as st

from apps.web.api_client import (
    ApiError,
    ConnectionError,
    HumanDecisionInfo,
    ReqPilotApiClient,
    UnexpectedResponse,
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

    render_page_header("人工审核", "对 AI 评审结果进行人工复核与决策")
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

    # ── 加载当前状态 ──
    review_run_id_str = st.session_state.get("current_review_run_id", "")
    review_run_id = safe_parse_uuid(review_run_id_str)
    wf_id_str = st.session_state.get("current_workflow_execution_id", "")
    wf_id = sync_workflow_state(wf_id_str if isinstance(wf_id_str, str) else "")

    if not review_run_id or not wf_id:
        st.info("请先从「AI 需求评审」页面输入 ReviewRun ID 并入队执行。")
        return

    # ── 刷新状态 ──
    if st.button("刷新状态", key="refresh_hr"):
        st.rerun()

    info: WorkflowStatusInfo | None = None
    with show_loading("加载工作流状态…"):
        try:
            info = api.get_workflow_status(project_id, review_run_id, wf_id)
            workflow_status_badge(info)
        except ConnectionError as e:
            show_error_safe(e.http_status, e.safe_message)
            return
        except ApiError as e:
            show_error_safe(e.http_status, e.safe_message)
            return

    if info is None:
        return

    if info.workflow_status == "completed":
        st.success("此工作流已完成")
    elif info.workflow_status == "failed":
        ec = info.safe_error_code
        st.error(f"工作流执行失败（{ec}）" if ec else "工作流执行失败")

    # ── Evidence（在决策表单之前，避免 AppTest form 上下文冲突）──
    st.divider()
    st.subheader("证据检索")
    query = st.text_input("检索查询", key="hr_query", placeholder="输入关键词检索证据")
    if st.button("检索", disabled=not query.strip(), key="hr_search"):
        with show_loading("检索中…"):
            try:
                result = api.search_evidence(project_id, query.strip(), limit=5)
                if result.evidence:
                    evidence_list(list(result.evidence))
                else:
                    show_empty("未找到相关证据")
            except ConnectionError as e:
                show_error_safe(e.http_status, e.safe_message)
            except ApiError as e:
                show_error_safe(e.http_status, e.safe_message)

    # ── 提交审核决定（表单放在最后，避免 st.button 在 st.form 内）──
    if info.workflow_status == "awaiting_human":
        st.divider()
        st.subheader("提交审核决定")
        locked = bool(st.session_state.get("decision_submitted", False))
        with st.form("decision_form", clear_on_submit=True):
            decision = st.radio("决定", ["approve", "reject"], horizontal=True)
            comment = st.text_area("备注（可选）", placeholder="审核意见", max_chars=2000)
            submitted = st.form_submit_button("提交决定", disabled=locked)
            if submitted:
                _process_decision_submission(
                    api,
                    project_id,
                    review_run_id,
                    wf_id,
                    decision,
                    comment.strip() or None,
                    rerun=st.rerun,
                )


# ── Production handler ──


def _process_decision_submission(
    api: ReqPilotApiClient,
    project_id: UUID,
    review_run_id: UUID,
    wf_id: UUID,
    decision: str,
    comment: str | None,
    *,
    rerun: object,
) -> bool:
    """Production decision handler。使用持久化 submission_id 支持重试幂等。"""
    sub_id_key = "decision_submission_id"
    if sub_id_key not in st.session_state:
        st.session_state[sub_id_key] = str(uuid4())
    submission_id = UUID(st.session_state[sub_id_key])

    st.session_state["decision_submitted"] = True
    success = False
    try:
        result: HumanDecisionInfo = api.submit_decision(
            project_id,
            review_run_id,
            wf_id,
            submission_id,
            decision,
            comment,
        )
        _flash(f"审核决定已提交：{result.decision}")
        st.session_state.pop(sub_id_key, None)
        success = True
    except ConnectionError:
        show_error_safe(0, "无法连接到 API 服务，请确认服务已启动")
    except UnexpectedResponse:
        show_unexpected_error("API 返回了非预期响应，请稍后重试")
        # 不确定结果：保留 submission_id 以供重试复用
    except ApiError as e:
        if e.http_status == 409:
            st.warning("状态冲突：该审核项可能已被处理，请刷新。")
            st.session_state.pop(sub_id_key, None)
        elif e.http_status == 422:
            st.error("输入不合法，请检查后重试。")
            st.session_state.pop(sub_id_key, None)
        else:
            show_error_safe(e.http_status, e.safe_message)
    finally:
        st.session_state["decision_submitted"] = False
    if success:
        rerun()  # type: ignore[operator]
    return success


def sync_workflow_state(raw_value: object) -> UUID | None:
    """同步 Workflow ID，处理空值、非法、相同、切换。"""
    current = st.session_state.get("current_workflow_execution_id")
    value = str(raw_value).strip() if isinstance(raw_value, str) else ""
    if not value:
        st.session_state.pop("current_workflow_execution_id", None)
        st.session_state.pop("decision_submission_id", None)
        st.session_state.pop("human_review_evidence", None)
        return None
    new_id = safe_parse_uuid(value)
    if new_id is None:
        st.session_state.pop("current_workflow_execution_id", None)
        st.session_state.pop("decision_submission_id", None)
        st.session_state.pop("human_review_evidence", None)
        return None
    if current == str(new_id):
        return new_id
    st.session_state["current_workflow_execution_id"] = str(new_id)
    st.session_state.pop("decision_submission_id", None)
    st.session_state.pop("human_review_evidence", None)
    return new_id


if __name__ == "__main__":
    run()
