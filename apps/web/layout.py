"""ReqPilot 页面布局初始化。

提供统一的页面初始化、当前项目上下文展示和侧边栏布局。
"""

from __future__ import annotations

import html
from typing import Literal, cast

import streamlit as st
from streamlit.navigation.page import StreamlitPage

from apps.web.theme import (
    BODY_COLOR,
    BRAND_PURPLE,
    SECONDARY_TEXT,
    TITLE_COLOR,
    apply_theme,
)


def init_page(
    page_title: str = "ReqPilot",
    page_icon: str = "📋",
    layout: Literal["centered", "wide"] = "wide",
) -> None:
    """初始化 Streamlit 页面配置和全局主题。

    必须在每个页面的第一个 Streamlit 命令处调用。
    对于 Home.py，应在 main() 入口调用。
    """
    st.set_page_config(
        page_title=page_title,
        page_icon=page_icon,
        layout=layout,
        initial_sidebar_state="locked",
    )
    apply_theme()


def render_project_context() -> None:
    """在侧边栏渲染当前项目上下文信息。

    显示：
    - 当前项目名称；无项目时显示"尚未选择项目"
    - 当前项目状态（如果现有数据支持）

    复用现有 session_state（current_project_id、_current_project_info），
    不新增项目字段。
    """
    project_id = st.session_state.get("current_project_id")
    info = st.session_state.get("_current_project_info", {})

    if project_id and info:
        project_name = html.escape(info.get("name", str(project_id)[:8] + "…"))
        project_status = html.escape(info.get("status", "active"))

        st.sidebar.markdown(
            f"<p style='color:{SECONDARY_TEXT}; font-size:11px; "
            f"text-transform:uppercase; letter-spacing:0.5px; "
            f"margin-bottom:4px;'>当前项目</p>",
            unsafe_allow_html=True,
        )
        st.sidebar.markdown(
            f"<p style='color:{TITLE_COLOR}; font-size:15px; font-weight:600; "
            f"margin:0 0 4px 0;'>{project_name}</p>",
            unsafe_allow_html=True,
        )
        st.sidebar.markdown(
            f"<span style='display:inline-block;"
            f"background-color:#F4EBFF;"
            f"color:#7F56D9;"
            f"padding:1px 8px;"
            f"border-radius:10px;"
            f"font-size:11px;"
            f"font-weight:500;'>{project_status}</span>",
            unsafe_allow_html=True,
        )
    else:
        st.sidebar.markdown(
            f"<p style='color:{SECONDARY_TEXT}; font-size:14px; "
            f"text-align:center; padding:24px 0;'>尚未选择项目</p>",
            unsafe_allow_html=True,
        )

    st.sidebar.divider()


def render_sidebar_brand() -> None:
    """侧边栏品牌区——使用 Streamlit 原生组件。"""
    st.markdown(
        f"<p style='color:{TITLE_COLOR}; font-size:20px; font-weight:700; "
        f"margin:0 0 2px 0; padding-top:4px;'>ReqPilot</p>",
        unsafe_allow_html=True,
    )
    st.markdown(
        f"<p style='color:{SECONDARY_TEXT}; font-size:12px; font-weight:400; "
        f"margin:0 0 12px 0;'>AI 需求分析与评审 Copilot</p>",
        unsafe_allow_html=True,
    )


def render_custom_sidebar(
    page_groups: dict[str, list[StreamlitPage]], current_page: StreamlitPage
) -> None:
    """使用原生 Streamlit 组件渲染自定义侧边栏。

    page_groups 必须与传给 st.navigation() 的 dict 一致。
    current_page 为 st.navigation() 的返回值。
    """
    render_sidebar_brand()

    current_url = getattr(current_page, "url_path", "")

    for group_name, pages in page_groups.items():
        # 跳过以 _ 开头的隐藏页面组
        if group_name.startswith("_"):
            continue
        # 一级分组标题：左侧短紫色细线（inline-flex 使边框仅延展文字高度）
        st.markdown(
            f"<div style='display:inline-flex; align-items:center; "
            f"border-left:2px solid {BRAND_PURPLE}; "
            f"padding:2px 0 2px 8px; margin:14px 0 5px 0;'>"
            f"<span style='color:{BODY_COLOR}; font-size:15px; font-weight:600;'>"
            f"{group_name}</span></div>",
            unsafe_allow_html=True,
        )

        for page in pages:
            page_url = getattr(page, "url_path", "")
            is_current = current_url and page_url and current_url == page_url

            label = getattr(page, "title", "") or ""
            if is_current:
                label = f"● {label}"

            st.page_link(
                page,
                label=label,
                use_container_width=True,
            )

    # 侧边栏底部不需要额外的 divider——调用方负责渲染项目上下文


def render_project_header_card(
    projects: list[object] | None = None,
) -> None:
    """页面顶部项目选择器。

    未选择项目：展示精简项目卡片供选择。
    已选择项目：展示紧凑切换栏（下拉 + 字段信息）。
    """
    from apps.web.pages.project_workspace import select_project

    project_id = st.session_state.get("current_project_id")
    info = st.session_state.get("_current_project_info", {})
    selected_pid = str(project_id) if project_id else None
    project_list = projects or []

    # ═══ 已选择项目：紧凑下拉切换栏 ═══
    if selected_pid and info:
        _render_selected_project_bar(project_list, selected_pid, info)
        return

    # ═══ 未选择项目：精简卡片选择区 ═══
    if not project_list:
        st.info("暂无项目，请先创建项目。")
        return

    cols = st.columns(3)
    for idx, p in enumerate(project_list):
        pid = str(getattr(p, "id", ""))
        name = getattr(p, "name", "")
        status = getattr(p, "status", "active")
        desc = getattr(p, "description", None)
        goal = getattr(p, "goal", None)
        tags = list(getattr(p, "tags", []) or [])

        with cols[idx % 3]:
            with st.container(border=True):
                st.markdown(
                    f"<span style='font-weight:600;font-size:15px;"
                    f"color:{TITLE_COLOR};'>{name}</span>",
                    unsafe_allow_html=True,
                )
                # 状态 badge
                from apps.web.ui_components import render_status_badge

                render_status_badge(status)
                # 简介或目标（一行）
                line = desc or goal or ""
                if line:
                    line = str(line)[:80] + "…" if len(str(line)) > 80 else str(line)
                st.markdown(
                    f"<p style='color:{SECONDARY_TEXT};font-size:13px;"
                    f"min-height:1.4em;margin:4px 0;'>{line or '&nbsp;'}</p>",
                    unsafe_allow_html=True,
                )
                # 标签（最多 3 个）
                if tags:
                    shown = tags[:3]
                    t_html = " ".join(
                        f"<span style='display:inline-block;background:#F9F5FF;"
                        f"color:#7F56D9;padding:1px 6px;border-radius:6px;"
                        f"font-size:11px;margin-right:3px;'>{html.escape(str(t))}</span>"
                        for t in shown
                    )
                    st.markdown(t_html, unsafe_allow_html=True)
                else:
                    st.markdown("&nbsp;", unsafe_allow_html=True)
                # 进入按钮
                if st.button(
                    "进入",
                    key=f"pick_proj_{pid}",
                    type="primary",
                    use_container_width=True,
                ):
                    select_project(
                        {
                            "id": pid,
                            "name": name,
                            "description": desc,
                            "goal": goal,
                            "status": status,
                            "tags": tags,
                            "created_at": str(getattr(p, "created_at", "")),
                            "updated_at": str(getattr(p, "updated_at", "")),
                        }
                    )
                    st.rerun()


def _render_selected_project_bar(
    project_list: list[object],
    selected_pid: str,
    info: dict[str, object],
) -> None:
    """已选择项目：紧凑切换栏。"""
    from apps.web.pages.project_workspace import select_project

    options = [str(getattr(p, "id", "")) for p in project_list]
    labels = {str(getattr(p, "id", "")): getattr(p, "name", "") for p in project_list}

    project_name = html.escape(str(info.get("name", selected_pid[:8] + "…")))
    project_status = str(info.get("status", "active"))

    with st.container(border=True):
        col1, col2, col3 = st.columns([5, 3, 2])
        with col1:
            st.markdown(
                f"<span style='font-size:11px;color:{SECONDARY_TEXT};'>当前项目</span>",
                unsafe_allow_html=True,
            )
            st.markdown(
                f"<span style='font-weight:600;font-size:16px;color:{TITLE_COLOR};'>"
                f"{project_name}</span> "
                f"<span style='display:inline-block;background:#F4EBFF;color:#7F56D9;"
                f"padding:1px 8px;border-radius:10px;font-size:11px;font-weight:500;'>"
                f"{project_status}</span>",
                unsafe_allow_html=True,
            )
        with col2:
            if options:
                idx = options.index(selected_pid) if selected_pid in options else 0
                new_pid = st.selectbox(
                    "切换项目",
                    options=options,
                    format_func=lambda x: labels.get(x, x),
                    index=idx,
                    label_visibility="collapsed",
                    key="project_switcher",
                )
                if new_pid != selected_pid:
                    for p in project_list:
                        if str(getattr(p, "id", "")) == new_pid:
                            select_project(
                                {
                                    "id": new_pid,
                                    "name": getattr(p, "name", ""),
                                    "description": getattr(p, "description", None),
                                    "goal": getattr(p, "goal", None),
                                    "status": getattr(p, "status", "active"),
                                    "tags": list(getattr(p, "tags", []) or []),
                                    "created_at": str(getattr(p, "created_at", "")),
                                    "updated_at": str(getattr(p, "updated_at", "")),
                                }
                            )
                            st.rerun()
        with col3:
            if st.button("管理项目", key="to_project_center", type="secondary"):
                st.switch_page("pages/project_workspace.py")

        # 字段信息
        desc = info.get("description")
        goal = info.get("goal")
        tags_list = cast(list[str], info.get("tags", []) or [])
        parts = []
        if desc:
            parts.append(f"项目简介：{html.escape(str(desc)[:120])}")
        if goal:
            parts.append(f"项目目标：{html.escape(str(goal)[:120])}")
        if parts:
            joined = "<br>".join(parts)
            st.markdown(
                f"<p style='color:{SECONDARY_TEXT};font-size:13px;margin:4px 0;'>{joined}</p>",
                unsafe_allow_html=True,
            )
        if tags_list:
            t_html = " ".join(
                f"<span style='display:inline-block;background:#F9F5FF;"
                f"color:#7F56D9;padding:1px 6px;border-radius:6px;"
                f"font-size:11px;margin-right:3px;'>{html.escape(str(t))}</span>"
                for t in tags_list[:8]
            )
            st.markdown(t_html, unsafe_allow_html=True)
