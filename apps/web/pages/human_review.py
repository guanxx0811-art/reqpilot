"""Human Review — 人工审核决策页面。"""

from __future__ import annotations

from uuid import uuid4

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

    st.header("人工审核")
    st.caption("对 AI 评审结果进行人工复核与决策")
    _consume_flash()

    project_id_str = st.session_state.get(_CURRENT_PROJECT_ID_KEY)
    if not project_id_str:
        show_no_selection("请先在「项目工作区」中选择一个项目")
        return
    project_id = safe_parse_uuid(project_id_str)
    if project_id is None:
        st.warning("项目 ID 无效，已重置。")
        return

    # ── 加载当前状态 ──
    review_run_id_str = st.session_state.get("current_review_run_id", "")
    review_run_id = safe_parse_uuid(review_run_id_str)
    wf_id_str = st.session_state.get("current_workflow_execution_id", "")
    wf_id = safe_parse_uuid(wf_id_str)

    if not review_run_id or not wf_id:
        st.info("请先从「AI 需求评审」页面发起评审并记下 Workflow ID。")
        st.caption(
            "路径：项目工作区 → AI 需求评审 → 入队执行 → 等待状态变为 awaiting_human → 进入本页面"
        )
        return

    # ── 刷新状态 ──
    if st.button("刷新状态", key="refresh_hr"):
        st.rerun()

    with show_loading("加载工作流状态…"):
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
        except ConnectionError as e:
            show_error_safe(e.http_status, e.safe_message)
            return
        except ApiError as e:
            show_error_safe(e.http_status, e.safe_message)
            return

    # ── 提交审核决定 ──
    if wf_status == "awaiting_human":
        st.divider()
        st.subheader("提交审核决定")

        with st.form("decision_form", clear_on_submit=True):
            decision = st.radio("决定", ["approve", "reject"], horizontal=True)
            comment = st.text_area("备注（可选）", placeholder="审核意见", max_chars=2000)
            submitted = st.form_submit_button("提交决定")

            if submitted:
                submission_id = uuid4()
                st.session_state["decision_submitted"] = True
                try:
                    result = api.submit_decision(
                        project_id,
                        review_run_id,
                        wf_id,
                        submission_id,
                        decision,
                        comment.strip() or None,
                    )
                    dec = str(result.get("decision", decision))
                    _flash(f"审核决定已提交：{dec}")
                except ConnectionError as e:
                    show_error_safe(e.http_status, e.safe_message)
                except UnexpectedResponse as e:
                    show_unexpected_error(e.safe_message)
                except ApiError as e:
                    if e.http_status == 409:
                        st.warning("状态冲突：该审核项可能已被处理，请刷新。")
                    elif e.http_status == 422:
                        st.error("输入不合法，请检查后重试。")
                    else:
                        show_error_safe(e.http_status, e.safe_message)
                finally:
                    st.session_state["decision_submitted"] = False
                st.rerun()
    elif wf_status == "completed":
        st.success("此工作流已完成")
    elif wf_status == "failed":
        error_code = data.get("safe_error_code", "")
        st.error(f"工作流执行失败（{error_code}）" if error_code else "工作流执行失败")

    # ── Evidence ──
    st.divider()
    st.subheader("证据检索")
    query = st.text_input("检索查询", key="hr_query", placeholder="输入关键词检索证据")
    if st.button("检索", disabled=not query.strip(), key="hr_search"):
        with show_loading("检索中…"):
            try:
                sr_result = api.search_evidence(project_id, query.strip(), limit=5)
                evidence_list(list(sr_result.evidence))
            except ConnectionError as e:
                show_error_safe(e.http_status, e.safe_message)
            except ApiError as e:
                show_error_safe(e.http_status, e.safe_message)

    st.divider()
    st.caption("提示：当前 API 不支持列出所有待审核项。请通过 AI 需求评审页面进入。")


if __name__ == "__main__":
    run()
