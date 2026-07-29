"""ReqPilot 页面布局初始化。

提供统一的页面初始化、当前项目上下文展示和侧边栏布局。
"""

from __future__ import annotations

import streamlit as st

from apps.web.theme import (
    BODY_COLOR,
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
        initial_sidebar_state="expanded",
    )
    apply_theme()


def render_project_context() -> None:
    """在侧边栏渲染当前项目上下文信息。

    显示：
    - 当前项目名称；无项目时显示"尚未选择项目"
    - 当前项目状态（如果现有数据支持）
    - 项目切换入口

    不新增项目字段，不复用现有 session_state 的数据。
    """
    project_id = st.session_state.get("current_project_id")
    info = st.session_state.get("_current_project_info", {})

    if project_id and info:
        project_name = info.get("name", str(project_id)[:8] + "…")
        project_status = info.get("status", "active")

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


def render_sidebar_header() -> None:
    """渲染侧边栏顶部品牌区域。"""
    st.sidebar.markdown(
        f"<div style='padding:8px 0 12px 0;'>"
        f"<span style='color:{TITLE_COLOR}; font-size:22px; font-weight:700;'>ReqPilot</span>"
        f"</div>",
        unsafe_allow_html=True,
    )
    st.sidebar.caption("AI 需求分析与评审 Copilot")

    project_id = st.session_state.get("current_project_id")
    if not project_id:
        st.sidebar.markdown(
            f"<p style='color:{BODY_COLOR}; font-size:14px; margin-top:12px;'>"
            f"👈 请前往<a href='/项目中心' style='color:#7F56D9;'>项目中心</a>选择项目</p>",
            unsafe_allow_html=True,
        )


def render_sidebar_footer() -> None:
    """渲染侧边栏底部的项目切换入口。"""
    st.sidebar.divider()
    render_project_context()
