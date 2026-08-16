"""ReqPilot Streamlit 应用首页。"""

from __future__ import annotations

from pathlib import Path

import streamlit as st
from streamlit.navigation.page import StreamlitPage

from apps.web.api_client import ReqPilotApiClient
from apps.web.layout import (
    init_page,
    render_custom_sidebar,
    render_project_context,
)
from apps.web.theme import SECONDARY_TEXT, TITLE_COLOR
from apps.web.ui_components import (
    render_empty_state,
    render_inline_notice,
    render_status_badge,
)

_WEB_ROOT = Path(__file__).resolve().parent
_PAGES_ROOT = _WEB_ROOT / "pages"
_API_CLIENT_KEY = "_reqpilot_api_client"


def _get_client() -> ReqPilotApiClient:
    result = st.session_state.get(_API_CLIENT_KEY)
    if result is None or not hasattr(result, "list_project_overviews"):
        result = ReqPilotApiClient()
        st.session_state[_API_CLIENT_KEY] = result
    return result


def _fmt_ts(ts: str) -> str:
    if not ts:
        return "—"
    try:
        from datetime import datetime

        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return dt.strftime("%Y-%m-%d %H:%M")
    except (ValueError, TypeError):
        return ts[:16] if len(ts) >= 16 else ts


def _load_overview(client: ReqPilotApiClient) -> list[object] | None:
    try:
        return list(client.list_project_overviews())
    except Exception:
        return None


def build_pages() -> dict[str, list[StreamlitPage]]:
    return {
        "工作台": [
            st.Page(str(_PAGES_ROOT / "project_workspace.py"), title="项目中心", default=True),
        ],
        "需求处理": [
            st.Page(str(_PAGES_ROOT / "work_order_list.py"), title="需求工作单"),
            st.Page(str(_PAGES_ROOT / "document_manager.py"), title="文档管理"),
            st.Page(str(_PAGES_ROOT / "ai_review.py"), title="AI 评审记录"),
            st.Page(str(_PAGES_ROOT / "human_review.py"), title="人工审核任务"),
            st.Page(str(_PAGES_ROOT / "requirement_registry.py"), title="需求登记表"),
        ],
        "质量评估": [
            st.Page(str(_PAGES_ROOT / "evaluation_dashboard.py"), title="评估看板"),
        ],
        "_hidden": [
            st.Page(str(_PAGES_ROOT / "work_order_create.py"), title="新建工作单"),
            st.Page(str(_PAGES_ROOT / "work_order_detail.py"), title="工作单详情"),
        ],
    }


def render_home_no_project(client: ReqPilotApiClient) -> None:
    st.title("ReqPilot")
    st.caption("基于证据、由人主导决策的 AI 需求分析与评审 Copilot")
    st.divider()

    overviews = _load_overview(client)
    if overviews is None:
        render_inline_notice("无法连接到 API 服务，请确认服务已启动", kind="warning")
        return

    if not overviews:
        render_empty_state(title="暂无项目", description="创建您的第一个项目，开始需求分析与评审。")
        if st.button("＋ 新建项目", type="primary"):
            st.switch_page("pages/project_workspace.py")
        return

    render_inline_notice("选择一个项目开始使用，或前往「项目中心」创建新项目。", kind="info")
    col_btn, _ = st.columns([2, 8])
    with col_btn:
        if st.button("＋ 新建项目", type="primary"):
            st.switch_page("pages/project_workspace.py")

    st.markdown(
        f"<p style='color:{SECONDARY_TEXT}; font-size:14px; margin-top:16px;'>最近更新的项目</p>",
        unsafe_allow_html=True,
    )
    shown = overviews[:3]
    cols = st.columns(len(shown))
    for idx, o in enumerate(shown):
        with cols[idx]:
            name = getattr(o, "name", "")
            status = getattr(o, "status", "active")
            desc = getattr(o, "description", None)
            with st.container(border=True):
                st.markdown(
                    f"<span style='font-weight:600; color:{TITLE_COLOR};'>{name}</span>",
                    unsafe_allow_html=True,
                )
                render_status_badge(status)
                if desc:
                    st.caption(desc[:80] + "…" if len(desc) > 80 else desc)
                if st.button("选择", key=f"home_select_{idx}"):
                    from apps.web.pages.project_workspace import select_project

                    pid = getattr(o, "id", None)
                    select_project(
                        {
                            "id": str(pid) if pid else "",
                            "name": name,
                            "description": desc,
                            "goal": getattr(o, "goal", None),
                            "status": status,
                            "tags": list(getattr(o, "tags", [])),
                        }
                    )
                    st.rerun()


def render_home_project_overview(client: ReqPilotApiClient) -> None:
    project_id = st.session_state.get("current_project_id")
    info = st.session_state.get("_current_project_info", {})

    overviews = _load_overview(client)
    current_overview = None
    if overviews:
        for o in overviews:
            if str(getattr(o, "id", "")) == str(project_id):
                current_overview = o
                break

    project_name = info.get("name", str(project_id)[:8] + "…")
    st.title(project_name)

    col_status, col_tags = st.columns([2, 8])
    with col_status:
        render_status_badge(info.get("status", "active"))
    with col_tags:
        tags = info.get("tags", [])
        if tags:
            tag_html = " ".join(
                f"<span style='display:inline-block;background:#F9F5FF;color:#7F56D9;"
                f"padding:2px 8px;border-radius:8px;font-size:12px;margin-right:4px;'>{t}</span>"
                for t in tags[:10]
            )
            st.markdown(tag_html, unsafe_allow_html=True)

    desc = info.get("description")
    goal = info.get("goal")
    lines: list[str] = []
    if desc:
        lines.append(f"项目简介：{desc}")
    if goal:
        lines.append(f"项目目标：{goal}")
    if not lines:
        lines.append("暂无详细描述")
    for line in lines:
        st.markdown(
            f"<p style='color:{SECONDARY_TEXT}; font-size:14px; margin:4px 0;'>{line}</p>",
            unsafe_allow_html=True,
        )

    created = _fmt_ts(info.get("created_at", ""))
    updated = _fmt_ts(info.get("updated_at", ""))
    st.markdown(
        f"<p style='color:{SECONDARY_TEXT}; font-size:13px; margin-top:4px;'>"
        f"创建时间：{created}　|　最近更新：{updated}</p>",
        unsafe_allow_html=True,
    )

    st.divider()

    if current_overview:
        doc_count = getattr(current_overview, "document_count", 0)
        req_count = getattr(current_overview, "requirement_count", 0)
        pending = getattr(current_overview, "pending_review_count", 0)
        confirmed = getattr(current_overview, "confirmed_requirement_count", 0)
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("📄 文档数量", doc_count)
        c2.metric("📋 需求数量", req_count)
        c3.metric("⏳ 待人工审核", pending)
        c4.metric("✅ 已确认需求", confirmed)
    else:
        render_inline_notice("无法获取项目统计数据，请确认 API 服务已启动", kind="warning")

    st.divider()
    st.markdown(
        f"<p style='color:{SECONDARY_TEXT}; font-size:14px; font-weight:500;'>快捷操作</p>",
        unsafe_allow_html=True,
    )
    ca, cb, cc = st.columns(3)
    with ca:
        if st.button("📄 前往文档管理", use_container_width=True):
            st.switch_page("pages/document_manager.py")
    with cb:
        if st.button("🤖 前往 AI 需求评审", use_container_width=True):
            st.switch_page("pages/ai_review.py")
    with cc:
        if st.button("📋 前往需求登记表", use_container_width=True):
            st.switch_page("pages/requirement_registry.py")

    st.divider()
    if st.button("✏️ 编辑项目信息", type="secondary"):
        st.switch_page("pages/project_workspace.py")


def render_home() -> None:
    api = _get_client()
    project_id = st.session_state.get("current_project_id")
    if project_id:
        render_home_project_overview(api)
    else:
        render_home_no_project(api)


def main() -> None:
    init_page()

    page_groups = build_pages()
    current_page = st.navigation(page_groups, position="hidden")

    # 自定义侧边栏
    with st.sidebar:
        render_custom_sidebar(page_groups, current_page)

    # 执行当前页面
    current_page.run()

    # 侧边栏底部：当前项目上下文
    with st.sidebar:
        st.divider()
        render_project_context()


if __name__ == "__main__":
    main()
