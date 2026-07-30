"""工作单详情——四阶段骨架。"""

from __future__ import annotations

from uuid import UUID

import streamlit as st

from apps.web.api_client import (
    ConnectionError,
    ReqPilotApiClient,
)
from apps.web.components.loading_states import (
    show_connection_error,
    show_empty,
)
from apps.web.layout import render_project_header_card
from apps.web.pages.project_workspace import safe_parse_uuid
from apps.web.theme import TITLE_COLOR

_API_CLIENT_KEY = "_reqpilot_api_client"
_CURRENT_PROJECT_ID_KEY = "current_project_id"


def _get_client() -> ReqPilotApiClient:
    result = st.session_state.get(_API_CLIENT_KEY)
    if result is None or not hasattr(result, "get_work_order"):
        result = ReqPilotApiClient()
        st.session_state[_API_CLIENT_KEY] = result
    return result


def _load_project_list(api: ReqPilotApiClient) -> list[object]:
    try:
        return list(api.list_project_overviews())
    except Exception:
        return []


def _phase_label(phase: str) -> str:
    labels = {
        "document_preparation": "① 文档准备",
        "ai_review": "② AI 需求评审",
        "human_review": "③ 人工审核",
        "requirement_registration": "④ 需求登记",
    }
    return labels.get(phase, phase)


def _phase_order() -> list[str]:
    return [
        "document_preparation",
        "ai_review",
        "human_review",
        "requirement_registration",
    ]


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


def _fmt_ts(ts: str) -> str:
    if not ts:
        return "—"
    try:
        from datetime import datetime

        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    except (ValueError, TypeError):
        return ts[:19] if len(ts) >= 19 else ts


def run(client: ReqPilotApiClient | None = None) -> None:
    api = client if client is not None else _get_client()

    projects = _load_project_list(api)
    render_project_header_card(projects=projects)

    project_id_str = st.session_state.get(_CURRENT_PROJECT_ID_KEY)
    if not project_id_str:
        return
    project_id_parsed = safe_parse_uuid(project_id_str)
    if project_id_parsed is None:
        return

    # ── 获取目标 work_order_id ──
    target_str = st.session_state.get("_wo_detail_target")
    if not target_str:
        st.info("请从工作单列表选择一个工作单查看。")
        if st.button("← 前往工作单列表"):
            st.switch_page("pages/work_order_list.py")
        return

    target_id = safe_parse_uuid(target_str)
    if target_id is None:
        st.error("无效的工作单 ID。")
        return

    # ── 加载工作单 ──
    try:
        wo = api.get_work_order(UUID(project_id_str), target_id)
    except ConnectionError:
        show_connection_error()
        return
    except Exception:
        st.error("加载工作单失败，请稍后重试。")
        return

    if wo is None:
        show_empty(title="工作单不存在", description="该工作单可能已被删除或无权访问。")
        return

    # ── 标题与元数据 ──
    st.markdown(
        f"<span style='font-size:22px;font-weight:700;color:{TITLE_COLOR};'>{wo.name}</span>",
        unsafe_allow_html=True,
    )

    col_a, col_b, col_c, col_d, col_e = st.columns(5)
    with col_a:
        st.metric("工作流版本", f"V{wo.workflow_version}")
    with col_b:
        st.metric("用户业务版本", wo.user_business_version or "未提供")
    with col_c:
        st.caption("当前阶段")
        st.markdown(f"**{_phase_label(wo.phase)}**")
    with col_d:
        st.caption("状态")
        st.markdown(f"**{_status_label(wo.status)}**")
    with col_e:
        st.metric("创建时间", _fmt_ts(wo.created_at))

    st.divider()

    # ── 原始需求展示 ──
    with st.expander("📋 原始需求", expanded=False):
        st.text_area(
            "原始需求内容",
            value=wo.original_requirement,
            height=150,
            disabled=True,
            label_visibility="collapsed",
        )
        if wo.background:
            st.caption(f"需求背景：{wo.background}")
        if wo.ai_review_goal:
            st.caption(f"AI 评审目标：{wo.ai_review_goal}")

    # ── 四阶段骨架 ──
    current_phase = wo.phase
    phases = _phase_order()
    current_idx = phases.index(current_phase) if current_phase in phases else 0

    st.markdown("### 工作流阶段")

    for idx, phase_value in enumerate(phases):
        is_current = phase_value == current_phase
        is_unlocked = idx <= current_idx
        phase_title = _phase_label(phase_value)

        if is_current:
            expander_label = f"🟢 **{phase_title}** ← 当前阶段"
            expanded = True
        elif is_unlocked:
            expander_label = f"✅ **{phase_title}**（已完成）"
            expanded = False
        else:
            expander_label = f"🔒 **{phase_title}**（等待解锁）"
            expanded = False

        with st.expander(expander_label, expanded=expanded):
            if phase_value == "document_preparation":
                if is_current:
                    st.info(
                        "当前处于文档准备阶段。您可以在此填写原始需求、"
                        "上传文档和设置评审目标。（完整编辑功能将在 10A-2 实现）"
                    )
                else:
                    st.caption("文档准备已完成。")
            elif phase_value == "ai_review":
                if is_unlocked:
                    st.caption("AI 需求评审已完成。")
                else:
                    st.caption(
                        "提交文档准备阶段后，系统将自动创建 AI 评审任务。"
                        "AI 输出将在此展示，支持查看和修改。"
                    )
            elif phase_value == "human_review":
                if is_unlocked:
                    st.caption("人工审核已完成。")
                else:
                    st.caption(
                        "AI 评审完成后，所有结果将进入强制人工审核。"
                        "您需要逐条确认、修改、待澄清或驳回。"
                    )
            elif phase_value == "requirement_registration":
                if is_unlocked:
                    st.caption("需求登记已完成。")
                else:
                    st.caption("人工审核通过后，将自动生成需求登记结果并更新正式需求登记表。")

    st.divider()

    # ── 操作按钮 ──
    col1, col2 = st.columns(2)
    with col1:
        if st.button("← 返回工作单列表", type="secondary", use_container_width=True):
            st.switch_page("pages/work_order_list.py")
    with col2:
        st.button(
            "保存当前阶段", disabled=True, use_container_width=True, help="保存功能将在 10A-2 实现"
        )


if __name__ == "__main__":
    run()
