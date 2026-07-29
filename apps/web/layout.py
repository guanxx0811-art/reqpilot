"""ReqPilot 页面布局初始化。

提供统一的页面初始化、当前项目上下文展示和侧边栏布局。
"""

from __future__ import annotations

import html

import streamlit as st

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
    layout: str = "wide",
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
    page_groups: dict[str, list[object]], current_page: object
) -> None:
    """使用原生 Streamlit 组件渲染自定义侧边栏。

    page_groups 必须与传给 st.navigation() 的 dict 一致。
    current_page 为 st.navigation() 的返回值。
    """
    render_sidebar_brand()

    current_url = getattr(current_page, "url_path", "")

    for group_name, pages in page_groups.items():
        # 一级分组标题：左侧紫色短竖线
        st.markdown(
            f"<div style='border-left:3px solid {BRAND_PURPLE}; "
            f"padding:4px 0 4px 10px; margin:14px 0 5px 0;'>"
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


def render_project_header_card() -> None:
    """在页面顶部渲染当前项目上下文卡片。

    用于文档管理、AI 需求评审、人工审核、需求登记表。
    从 session_state 读取当前项目信息，不调用 API。

    未选择项目时不渲染任何内容（由调用方处理空状态提示）。
    """
    project_id = st.session_state.get("current_project_id")
    info = st.session_state.get("_current_project_info", {})
    if not project_id or not info:
        return

    project_name = html.escape(info.get("name", str(project_id)[:8] + "…"))
    project_status = str(info.get("status", "active"))
    desc = info.get("description")
    goal = info.get("goal")
    tags = list(info.get("tags", []) or [])

    with st.container(border=True):
        col1, col2 = st.columns([8, 2])
        with col1:
            st.markdown(
                f"<span style='font-size:11px;color:{SECONDARY_TEXT};'>当前项目</span>",
                unsafe_allow_html=True,
            )
            name_badge = (
                f"<span style='font-weight:600;font-size:16px;color:{TITLE_COLOR};'>"
                f"{project_name}</span> "
                f"<span style='display:inline-block;background:#F4EBFF;color:#7F56D9;"
                f"padding:1px 8px;border-radius:10px;font-size:11px;font-weight:500;'>"
                f"{project_status}</span>"
            )
            st.markdown(name_badge, unsafe_allow_html=True)
        with col2:
            if st.button("切换项目", key="switch_project_ctx", type="secondary"):
                st.switch_page("pages/project_workspace.py")

        # 字段信息
        parts = []
        if desc:
            truncated = desc[:120] + "…" if len(str(desc)) > 120 else desc
            parts.append(f"项目简介：{html.escape(str(truncated))}")
        if goal:
            truncated = str(goal)[:120] + "…" if len(str(goal)) > 120 else goal
            parts.append(f"项目目标：{html.escape(str(truncated))}")
        if parts:
            joined = "<br>".join(parts)
            st.markdown(
                f"<p style='color:{SECONDARY_TEXT};font-size:13px;margin:4px 0;'>{joined}</p>",
                unsafe_allow_html=True,
            )
        if tags:
            tag_parts = []
            for t in tags[:8]:
                tag_parts.append(
                    f"<span style='display:inline-block;background:#F9F5FF;"
                    f"color:#7F56D9;padding:1px 6px;border-radius:6px;"
                    f"font-size:11px;margin-right:3px;'>{html.escape(str(t))}</span>"
                )
            tag_html = " ".join(tag_parts)
            st.markdown(tag_html, unsafe_allow_html=True)
