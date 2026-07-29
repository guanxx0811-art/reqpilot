"""Human Review — 人工审核决策页面。"""

from __future__ import annotations

from uuid import UUID, uuid4

import streamlit as st

from apps.web.api_client import (
    ApiError,
    ConnectionError,
    HumanDecisionInfo,
    ReqPilotApiClient,
    ReviewRunSummaryInfo,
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
from apps.web.layout import render_project_header_card
from apps.web.pages.project_workspace import clear_project_scoped_state, safe_parse_uuid
from apps.web.ui_components import render_page_header, render_status_badge

_API_CLIENT_KEY = "_reqpilot_api_client"
_CURRENT_PROJECT_ID_KEY = "current_project_id"
_FLASH_KEY = "_flash_message"


def _load_project_list(api: ReqPilotApiClient) -> list[object]:
    try:
        return list(api.list_project_overviews())
    except Exception:
        return []


def _get_client() -> ReqPilotApiClient:
    result = st.session_state.get(_API_CLIENT_KEY)
    if result is None or not hasattr(result, "submit_decision"):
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

    render_page_header("人工审核", "对 AI 评审结果进行人工复核与决策")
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

    if not review_runs:
        show_empty("暂无 ReviewRun。请先在 AI 需求评审页面创建并启动分析。")
        return

    # ── 选择 ReviewRun ──
    current_rr = st.session_state.get("current_review_run_id")
    st.subheader(f"ReviewRun 列表（{len(review_runs)}）")
    for rr in review_runs:
        rid = str(rr.id)
        is_selected = current_rr == rid
        with st.container(border=True):
            c1, c2, c3 = st.columns([5, 3, 2])
            with c1:
                prefix = "▶ " if is_selected else ""
                goal_text = rr.review_goal or "（无目标描述）"
                st.markdown(f"**{prefix}{goal_text}**")
                st.caption(f"ID: {rid[:8]}…")
            with c2:
                render_status_badge(rr.status)
            with c3:
                if not is_selected:
                    if st.button("选择", key=f"hr_sel_{rid}"):
                        st.session_state["current_review_run_id"] = rid
                        st.session_state.pop("current_workflow_execution_id", None)
                        st.rerun()

    selected_rr = _sync_selected_review_run(review_runs)
    if not selected_rr:
        return

    st.divider()

    # ── Workflow 状态与操作 ──
    wf_id_str = st.session_state.get("current_workflow_execution_id")
    wf_id = safe_parse_uuid(wf_id_str) if isinstance(wf_id_str, str) else None

    if not wf_id:
        st.info("请先从 AI 需求评审页面启动工作流执行。")
        return

    if st.button("刷新状态", key="refresh_hr"):
        st.rerun()

    info: WorkflowStatusInfo | None = None
    with show_loading("加载工作流状态…"):
        try:
            info = api.get_workflow_status(project_id, selected_rr, wf_id)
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

    # ── Evidence 检索 ──
    st.divider()
    st.subheader("证据检索")
    query = st.text_input("检索查询", key="hr_query", placeholder="输入关键词检索证据")
    if st.button("检索", key="hr_search"):
        if not query.strip():
            st.warning("请输入检索关键词")
        else:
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

    # ── 提交审核决定 ──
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
                    selected_rr,
                    wf_id,
                    decision,
                    comment.strip() or None,
                    rerun=st.rerun,
                )


def _sync_selected_review_run(
    review_runs: list[ReviewRunSummaryInfo],
) -> UUID | None:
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
        show_error_safe(0, "无法连接到 API 服务")
    except UnexpectedResponse:
        show_unexpected_error("API 返回了非预期响应")
        # 保留 submission_id 以供重试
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


if __name__ == "__main__":
    run()
