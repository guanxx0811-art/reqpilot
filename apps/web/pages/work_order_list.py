"""需求工作单列表——按版本族分组展示。"""

from __future__ import annotations

import streamlit as st

from apps.web.api_client import (
    ConnectionError,
    ReqPilotApiClient,
    WorkOrderFamilyGroup,
)
from apps.web.components.loading_states import (
    show_connection_error,
    show_empty,
)
from apps.web.layout import render_project_header_card
from apps.web.pages.project_workspace import safe_parse_uuid
from apps.web.theme import SECONDARY_TEXT, TITLE_COLOR
from apps.web.ui_components import render_page_header, render_status_badge

_API_CLIENT_KEY = "_reqpilot_api_client"
_CURRENT_PROJECT_ID_KEY = "current_project_id"

WO_LIST_CACHE = "_wo_family_groups"


def _get_client() -> ReqPilotApiClient:
    result = st.session_state.get(_API_CLIENT_KEY)
    if result is None or not hasattr(result, "list_work_orders"):
        result = ReqPilotApiClient()
        st.session_state[_API_CLIENT_KEY] = result
    return result


def _load_families(api: ReqPilotApiClient, project_id: str) -> list[WorkOrderFamilyGroup] | None:
    from uuid import UUID

    try:
        return api.list_work_orders(UUID(project_id))
    except ConnectionError:
        return None
    except Exception:
        return None


def _load_project_list(api: ReqPilotApiClient) -> list[object]:
    try:
        return list(api.list_project_overviews())
    except Exception:
        return []


def _fmt_ts(ts: str) -> str:
    if not ts:
        return "—"
    try:
        from datetime import datetime

        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return dt.strftime("%Y-%m-%d %H:%M")
    except (ValueError, TypeError):
        return ts[:16] if len(ts) >= 16 else ts


def _phase_label(phase: str) -> str:
    labels = {
        "document_preparation": "文档准备",
        "ai_review": "AI 需求评审",
        "human_review": "人工审核",
        "requirement_registration": "需求登记",
    }
    return labels.get(phase, phase)


def _status_label(status: str) -> str:
    labels = {
        "draft": "草稿",
        "ai_review_queued": "AI 评审排队中",
        "ai_review_running": "AI 评审执行中",
        "ai_review_pending_confirmation": "AI 评审结果待确认",
        "awaiting_human_review": "待人工审核",
        "human_review_in_progress": "人工审核中",
        "registration_in_progress": "需求登记中",
        "registration_failed": "需求登记失败",
        "completed": "已完成",
        "cancelling": "取消中",
        "cancelled": "已作废",
        "cancel_failed": "作废失败",
    }
    return labels.get(status, status)


def run(client: ReqPilotApiClient | None = None) -> None:
    api = client if client is not None else _get_client()

    render_page_header("需求工作单", "创建、处理和跟踪每一次需求输入或需求变更。")

    projects = _load_project_list(api)
    render_project_header_card(projects=projects)

    project_id_str = st.session_state.get(_CURRENT_PROJECT_ID_KEY)
    if not project_id_str:
        return
    project_id_parsed = safe_parse_uuid(project_id_str)
    if project_id_parsed is None:
        return

    # ── 新建按钮 ──
    col_new, _ = st.columns([2, 8])
    with col_new:
        if st.button("＋ 新建工作单", type="primary"):
            st.switch_page("pages/work_order_create.py")

    st.divider()

    # ── 加载数据 ──
    families = _load_families(api, str(project_id_parsed))

    if families is None:
        show_connection_error()
        return

    if not families:
        show_empty("暂无需求工作单，点击上方按钮创建。")
        return

    # ── 按版本族分组展示 ──
    for group in families:
        with st.container(border=True):
            col_main, col_act = st.columns([8, 2])

            with col_main:
                # 族名称
                st.markdown(
                    f"<span style='font-weight:600;font-size:16px;color:{TITLE_COLOR};'>"
                    f"{group.name}</span>",
                    unsafe_allow_html=True,
                )

                # 元信息行
                current_eff = (
                    f"当前有效版本：V{group.current_effective_version}"
                    if group.current_effective_version
                    else "当前有效版本：—"
                )
                meta_parts = [
                    f"最新工作流版本：V{group.latest_workflow_version}",
                    current_eff,
                    f"用户业务版本：{group.user_business_version or '未提供'}",
                    f"当前阶段：{_phase_label(group.phase)}",
                ]
                st.markdown(
                    f"<p style='color:{SECONDARY_TEXT};font-size:13px;margin:4px 0;'>"
                    f"{'　|　'.join(meta_parts)}</p>",
                    unsafe_allow_html=True,
                )

                # 状态 badge + 时间
                render_status_badge(group.status)
                st.caption(f"最后更新：{_fmt_ts(group.updated_at)}")

            with col_act:
                # 继续处理按钮（跳转到最新版本详情）
                latest_version = group.versions[0] if group.versions else None
                if latest_version:
                    st.session_state["_wo_detail_target"] = str(latest_version.id)
                    btn_key = f"cont_{group.family_id}"
                    if st.button("继续处理", key=btn_key, use_container_width=True):
                        st.switch_page("pages/work_order_detail.py")

                # 展开历史
                if len(group.versions) > 1:
                    with st.expander(f"查看历史版本（{len(group.versions) - 1}）"):
                        for v in group.versions[1:]:
                            st.markdown(
                                f"**V{v.workflow_version}** — {_status_label(v.status)} — "
                                f"{_fmt_ts(v.updated_at)}",
                            )
                            st.session_state["_wo_detail_target"] = str(v.id)
                            if st.button("查看", key=f"hist_{v.id}"):
                                st.switch_page("pages/work_order_detail.py")

        st.divider()


if __name__ == "__main__":
    run()
