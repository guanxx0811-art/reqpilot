"""ReqPilot Streamlit 应用首页。

提供双状态首页：未选择项目时显示引导和项目中心入口，
已选择项目时显示项目概览与快捷操作。
"""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from apps.web.api_client import ReqPilotApiClient
from apps.web.layout import init_page, render_project_context, render_sidebar_header
from apps.web.theme import SECONDARY_TEXT, TITLE_COLOR
from apps.web.ui_components import (
    render_empty_state,
    render_inline_notice,
    render_status_badge,
)

_WEB_ROOT = Path(__file__).resolve().parent
_PAGES_ROOT = _WEB_ROOT / "pages"
_API_CLIENT_KEY = "_reqpilot_api_client"


def _fmt_ts(ts: str) -> str:
    """将 ISO 时间戳格式化为 YYYY-MM-DD HH:mm，空值返回 '—'。"""
    if not ts:
        return "—"
    try:
        from datetime import datetime

        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return dt.strftime("%Y-%m-%d %H:%M")
    except (ValueError, TypeError):
        return ts[:16] if len(ts) >= 16 else ts


def _get_client() -> ReqPilotApiClient:
    """获取或创建 API Client，对 Streamlit 模块重载导致类标识变化做防御。

    Streamlit 检测到文件修改或页面切换时会重新导入模块，此时
    isinstance(result, ReqPilotApiClient) 对旧实例返回 False（新旧类
    是不同 Python 对象）。因此用属性探测代替 isinstance 断言。
    """
    result = st.session_state.get(_API_CLIENT_KEY)
    if result is None or not hasattr(result, "list_project_overviews"):
        result = ReqPilotApiClient()
        st.session_state[_API_CLIENT_KEY] = result
    return result


def _load_overview(client: ReqPilotApiClient) -> list[object] | None:
    """加载项目概览列表，失败返回 None。"""
    try:
        return list(client.list_project_overviews())
    except Exception:
        return None


def render_home_no_project(client: ReqPilotApiClient) -> None:
    """未选择项目：展示产品简介和项目入口。"""
    st.title("ReqPilot")
    st.caption("基于证据、由人主导决策的 AI 需求分析与评审 Copilot")
    st.divider()

    overviews = _load_overview(client)
    if overviews is None:
        render_inline_notice("无法连接到 API 服务，请确认服务已启动", kind="warning")
        return

    if not overviews:
        render_empty_state(
            title="暂无项目",
            description="创建您的第一个项目，开始需求分析与评审。",
        )
        if st.button("＋ 新建项目", type="primary"):
            st.switch_page("pages/project_workspace.py")
        return

    # 有项目：展示引导和最近更新的 3 个项目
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
            # Use safe attribute access for the DTO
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
    """已选择项目：显示项目概览与指标。"""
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

    # 状态 + 标签
    col_status, col_tags = st.columns([2, 8])
    with col_status:
        status = info.get("status", "active")
        render_status_badge(status)
    with col_tags:
        tags = info.get("tags", [])
        if tags:
            tag_html = " ".join(
                f"<span style='display:inline-block;background:#F9F5FF;color:#7F56D9;"
                f"padding:2px 8px;border-radius:8px;font-size:12px;margin-right:4px;'>{t}</span>"
                for t in tags[:10]
            )
            st.markdown(tag_html, unsafe_allow_html=True)

    # 字段信息（始终有标签）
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

    # 四项指标
    if current_overview:
        doc_count = getattr(current_overview, "document_count", 0)
        req_count = getattr(current_overview, "requirement_count", 0)
        pending = getattr(current_overview, "pending_review_count", 0)
        confirmed = getattr(current_overview, "confirmed_requirement_count", 0)

        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("📄 文档数量", doc_count)
        with col2:
            st.metric("📋 需求数量", req_count)
        with col3:
            st.metric("⏳ 待人工审核", pending)
        with col4:
            st.metric("✅ 已确认需求", confirmed)
    else:
        render_inline_notice("无法获取项目统计数据，请确认 API 服务已启动", kind="warning")

    st.divider()

    # 快捷操作
    st.markdown(
        f"<p style='color:{SECONDARY_TEXT}; font-size:14px; font-weight:500;'>快捷操作</p>",
        unsafe_allow_html=True,
    )
    col_a, col_b, col_c = st.columns(3)
    with col_a:
        if st.button("📄 前往文档管理", use_container_width=True):
            st.switch_page("pages/document_manager.py")
    with col_b:
        if st.button("🤖 前往 AI 需求评审", use_container_width=True):
            st.switch_page("pages/ai_review.py")
    with col_c:
        if st.button("📋 前往需求登记表", use_container_width=True):
            st.switch_page("pages/requirement_registry.py")

    # 编辑项目
    st.divider()
    if st.button("✏️ 编辑项目信息", type="secondary"):
        st.switch_page("pages/project_workspace.py")


def render_home() -> None:
    """首页渲染入口：根据项目选择状态渲染不同内容。"""
    api = _get_client()
    project_id = st.session_state.get("current_project_id")

    if project_id:
        render_home_project_overview(api)
    else:
        render_home_no_project(api)


def main() -> None:
    # 页面配置与全局主题（必须在第一个 Streamlit 命令处调用）
    init_page()

    # 侧边栏品牌区
    with st.sidebar:
        render_sidebar_header()

    # 分组导航
    pages = {
        "工作台": [
            st.Page(render_home, title="首页", default=True),
            st.Page(str(_PAGES_ROOT / "project_workspace.py"), title="项目中心"),
        ],
        "需求流程": [
            st.Page(str(_PAGES_ROOT / "document_manager.py"), title="文档管理"),
            st.Page(str(_PAGES_ROOT / "ai_review.py"), title="AI 需求评审"),
            st.Page(str(_PAGES_ROOT / "human_review.py"), title="人工审核"),
            st.Page(str(_PAGES_ROOT / "requirement_registry.py"), title="需求登记表"),
        ],
        "分析": [
            st.Page(str(_PAGES_ROOT / "evaluation_dashboard.py"), title="评估看板"),
        ],
    }

    navigation = st.navigation(pages, position="sidebar", expanded=True)
    navigation.run()

    # 侧边栏底部：当前项目上下文（所有页面共享）
    with st.sidebar:
        st.divider()
        render_project_context()


if __name__ == "__main__":
    main()
