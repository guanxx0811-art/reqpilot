"""Requirement Registry — 需求登记表（只读）。

通过 HTTP API 展示已持久化的 Requirements 及关联数据。
"""

from __future__ import annotations

from collections.abc import Callable

import streamlit as st

from apps.web.api_client import (
    ApiError,
    ConnectionError,
    ReqPilotApiClient,
    RequirementDetailInfo,
    RequirementSummaryInfo,
    UnexpectedResponse,
)
from apps.web.components.loading_states import (
    show_connection_error,
    show_empty,
    show_error_safe,
    show_no_selection,
    show_unexpected_error,
)
from apps.web.layout import render_project_header_card
from apps.web.pages.project_workspace import clear_project_scoped_state, safe_parse_uuid
from apps.web.ui_components import render_page_header

_API_CLIENT_KEY = "_reqpilot_api_client"
_CURRENT_PROJECT_ID_KEY = "current_project_id"


def _get_client() -> ReqPilotApiClient:
    result = st.session_state.get(_API_CLIENT_KEY)
    if result is None or not hasattr(result, "list_requirements"):
        result = ReqPilotApiClient()
        st.session_state[_API_CLIENT_KEY] = result
    return result


def _load_project_list(api: ReqPilotApiClient) -> list[object]:
    try:
        return list(api.list_project_overviews())
    except Exception:
        return []


def _render_requirement_list(
    items: list[RequirementSummaryInfo],
    on_select: Callable[[RequirementSummaryInfo], None],
) -> None:
    """渲染 Requirement 列表。"""
    type_icon: dict[str, str] = {
        "functional": "⚙️",
        "business_rule": "📋",
        "permission": "🔐",
        "non_functional": "⚡",
        "data": "🗄️",
        "integration": "🔗",
    }
    for item in items:
        req_type = item.requirement_type or "unknown"
        icon = type_icon.get(req_type, "📌")
        label = f"{icon} {item.title or item.origin_key}"
        risk_badge = ""
        if item.risk_level and item.risk_level in ("high", "critical"):
            risk_badge = f" `[{item.risk_level}]`"
        caption = f"类型: {req_type} | 状态: {item.status} | v{item.current_version}{risk_badge}"
        with st.container():
            if st.button(label, key=f"req_{item.id}", use_container_width=True):
                on_select(item)
            st.caption(caption)


def _render_requirement_detail(detail: RequirementDetailInfo) -> None:
    """渲染 Requirement 详情。"""
    st.subheader(f"📄 {detail.title or detail.origin_key}")

    # 基本信息
    with st.container():
        cols = st.columns(4)
        cols[0].metric("类型", detail.requirement_type or "-")
        cols[1].metric("风险等级", detail.risk_level or "-")
        cols[2].metric("状态", detail.status)
        cols[3].metric("版本", f"v{detail.current_version}")

    if detail.description:
        with st.expander("描述", expanded=False):
            st.text(detail.description)

    # 详细字段
    col_l, col_r = st.columns(2)
    with col_l:
        if detail.user_role:
            st.caption(f"**用户角色**: {detail.user_role}")
        if detail.scenario:
            st.caption(f"**场景**: {detail.scenario}")
    with col_r:
        if detail.expected_behavior:
            st.caption(f"**预期行为**: {detail.expected_behavior}")
        if detail.confidence is not None:
            st.caption(f"**置信度**: {detail.confidence:.0%}")

    if detail.business_rules:
        with st.expander("业务规则", expanded=False):
            for br in detail.business_rules:
                st.text(f"• {br}")

    if detail.acceptance_criteria:
        with st.expander("验收标准", expanded=False):
            for ac in detail.acceptance_criteria:
                st.text(f"• {ac}")

    # 关联数据
    st.divider()

    # Evidence
    ev_count = len(detail.evidence)
    if ev_count > 0:
        with st.expander(f"📎 Evidence（{ev_count} 条）", expanded=False):
            for ev in detail.evidence:
                st.caption(f"[{ev.relation}] {ev.reference}")
                st.text(ev.text_snippet[:300])
                if len(ev.text_snippet) > 300:
                    st.caption("…")
    else:
        st.caption("📎 Evidence: 无")

    # Issues
    iss_count = len(detail.issues)
    if iss_count > 0:
        with st.expander(f"⚠️ Issues（{iss_count} 条）", expanded=False):
            for iss in detail.issues:
                st.markdown(f"**[{iss.severity}] {iss.category}** — {iss.status}")
                st.text(iss.title)
                st.caption(f"origin_key: {iss.origin_key}")
    else:
        st.caption("⚠️ Issues: 无")

    # AnalysisDecisions
    dec_count = len(detail.analysis_decisions)
    if dec_count > 0:
        with st.expander(f"📊 Analysis Decisions（{dec_count} 条）", expanded=False):
            for dec in detail.analysis_decisions:
                st.markdown(f"**[{dec.risk_level}]** {dec.summary}")
                if dec.recommendation:
                    st.caption(f"建议: {dec.recommendation}")
    else:
        st.caption("📊 Analysis Decisions: 无")

    # ActionItems
    ai_count = len(detail.action_items)
    if ai_count > 0:
        with st.expander(f"✅ Action Items（{ai_count} 条）", expanded=False):
            for ai in detail.action_items:
                st.markdown(f"**[{ai.status}]** {ai.description}")
    else:
        st.caption("✅ Action Items: 无")


def run(client: ReqPilotApiClient | None = None) -> None:
    api = client if client is not None else _get_client()
    render_page_header("需求登记表", "已持久化的需求记录及关联分析数据（只读）")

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

    # 搜索 + 筛选
    search_text = st.text_input("搜索需求", placeholder="搜索标题或标识…", key="req_search")
    col_f1, col_f2 = st.columns(2)
    with col_f1:
        type_filter = st.selectbox(
            "需求类型",
            options=[
                "全部",
                "functional",
                "business_rule",
                "permission",
                "non_functional",
                "data",
                "integration",
            ],
            format_func=lambda x: {
                "全部": "全部",
                "functional": "功能需求",
                "business_rule": "业务规则",
                "permission": "权限",
                "non_functional": "非功能",
                "data": "数据",
                "integration": "集成",
            }.get(x, x),
            key="req_type_filter",
        )
    with col_f2:
        status_filter = st.selectbox(
            "状态",
            options=[
                "全部",
                "draft",
                "needs_clarification",
                "confirmed",
                "rejected",
                "superseded",
                "implemented",
            ],
            format_func=lambda x: {
                "全部": "全部",
                "draft": "草稿",
                "needs_clarification": "待澄清",
                "confirmed": "已确认",
                "rejected": "已拒绝",
                "superseded": "已取代",
                "implemented": "已实现",
            }.get(x, x),
            key="req_status_filter",
        )

    # 获取数据
    try:
        items = api.list_requirements(
            project_id=project_id,
            requirement_type=type_filter if type_filter != "全部" else None,
            status=status_filter if status_filter != "全部" else None,
        )
    except ConnectionError:
        show_connection_error()
        return
    except ApiError as e:
        show_error_safe(e.http_status, e.safe_message)
        return
    except UnexpectedResponse:
        show_unexpected_error()
        return

    # 本地搜索
    if search_text.strip():
        q = search_text.strip().lower()
        items = [
            r for r in items if q in (r.title or "").lower() or q in (r.origin_key or "").lower()
        ]

    if not items:
        show_empty("暂无匹配的需求记录。请先通过 AI 评审流程提取需求。")
        return

    # 选择模式
    current_req_id_str = st.session_state.get("current_requirement_id")
    current_req_id = safe_parse_uuid(current_req_id_str) if current_req_id_str else None

    # 非法 ID → 清除
    if current_req_id_str and current_req_id is None:
        st.session_state.pop("current_requirement_id", None)
        st.warning("需求 ID 无效，已返回列表。")
        st.rerun()

    if current_req_id is not None:
        if st.button("← 返回列表", key="back_to_list"):
            st.session_state.pop("current_requirement_id", None)
            st.rerun()

        try:
            detail = api.get_requirement(project_id, current_req_id)
        except ConnectionError:
            show_connection_error()
            return
        except ApiError as e:
            st.session_state.pop("current_requirement_id", None)
            if e.http_status == 404:
                show_error_safe(404, "需求不存在，可能已被删除。")
            else:
                show_error_safe(e.http_status, e.safe_message)
            st.rerun()
            return
        except UnexpectedResponse:
            show_unexpected_error()
            return
        _render_requirement_detail(detail)
        return

    # 列表视图
    st.caption(f"共 {len(items)} 条需求")
    _render_requirement_list(
        items,
        on_select=lambda item: _on_select_requirement(item),
    )


def _on_select_requirement(item: RequirementSummaryInfo) -> None:
    st.session_state["current_requirement_id"] = str(item.id)
    st.rerun()


if __name__ == "__main__":
    run()
