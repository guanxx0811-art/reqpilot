"""ReqPilot 通用 UI 组件。

Batch 1 建立最小集合：
- Page Header（统一页面头部）
- Surface Card（卡片容器）
- Status Badge（状态徽章）
- Empty State（空状态）
- Inline Notice（内联提示）

优先用简单 Python helper + 集中 CSS，不建立复杂组件框架。
"""

from __future__ import annotations

from collections.abc import Callable

import streamlit as st

from apps.web.theme import (
    BODY_COLOR,
    BRAND_PURPLE,
    CARD_BG,
    CARD_RADIUS,
    CARD_SHADOW,
    NORMAL_BORDER,
    SECONDARY_PURPLE_BG,
    SECONDARY_TEXT,
    TITLE_COLOR,
    get_status_style,
)

# ── Page Header ────────────────────────────────────────────


def render_page_header(
    title: str,
    description: str,
    breadcrumb: str | None = None,
    status: str | None = None,
    *,
    show_divider: bool = True,
) -> None:
    """渲染统一页面头部。

    Args:
        title: 页面标题。
        description: 简短说明（一行）。
        breadcrumb: 可选面包屑文本。
        status: 可选项目状态 key，用于渲染状态 Badge。
        show_divider: 是否在简介下方渲染分割线，默认 True。
    """
    if breadcrumb:
        st.caption(f"← {breadcrumb}")

    col_title, col_status = st.columns([6, 1])
    with col_title:
        st.markdown(
            f"<h2 style='color:{TITLE_COLOR}; font-weight:600; "
            f"margin-bottom:2px; padding:0;'>{title}</h2>",
            unsafe_allow_html=True,
        )
    with col_status:
        if status:
            render_status_badge(status)

    st.markdown(
        f"<p style='color:{SECONDARY_TEXT}; font-size:14px; "
        f"margin-top:0; margin-bottom:20px;'>{description}</p>",
        unsafe_allow_html=True,
    )
    if show_divider:
        st.divider()
        st.markdown(
            "<p style='margin:0;'>&nbsp;</p>",
            unsafe_allow_html=True,
        )


# ── Status Badge ───────────────────────────────────────────


def render_status_badge(status: str, label_override: str | None = None) -> None:
    """渲染一个状态 Badge。

    Args:
        status: 状态 key，用于查找颜色映射（如 "active"、"completed"）。
        label_override: 可选覆盖显示文本。
    """
    style = get_status_style(status)
    label = label_override or style["label"]
    st.markdown(
        f"<span style='"
        f"display:inline-block;"
        f"background-color:{style['bg']};"
        f"color:{style['color']};"
        f"padding:2px 10px;"
        f"border-radius:12px;"
        f"font-size:12px;"
        f"font-weight:500;"
        f"white-space:nowrap;"
        f"'>{label}</span>",
        unsafe_allow_html=True,
    )


# ── Surface Card ───────────────────────────────────────────


def render_card(content_fn: Callable[[], None]) -> None:
    """渲染一张白色 Surface Card。

    Args:
        content_fn: 卡片内容渲染的可调用对象。
    """
    with st.container(border=True):
        content_fn()


def render_card_css() -> None:
    """注入增强卡片样式（应在 apply_theme 之后调用）。"""
    st.markdown(
        f"""<style>
        [data-testid="stVerticalBlockBorderWrapper"] {{
            background-color: {CARD_BG} !important;
            border: 1px solid {NORMAL_BORDER} !important;
            border-radius: {CARD_RADIUS} !important;
            box-shadow: {CARD_SHADOW} !important;
            padding: 20px !important;
        }}
        </style>""",
        unsafe_allow_html=True,
    )


# ── Empty State ────────────────────────────────────────────


def render_empty_state(
    title: str,
    description: str = "",
    action_label: str | None = None,
    on_action: Callable[[], None] | None = None,
) -> None:
    """渲染统一空状态。

    必须包含：为什么没有内容、下一步应该做什么、对应操作按钮。

    Args:
        title: 空状态标题（说明为什么没有内容）。
        description: 补充说明下一步应该做什么。
        action_label: 操作按钮文本。不传则不显示按钮。
        on_action: 按钮回调。仅在 action_label 不为空时有效。
    """
    st.markdown(
        f"""<div style='
        text-align:center;
        padding:40px 20px;
        background-color:{SECONDARY_PURPLE_BG};
        border:1px dashed {BRAND_PURPLE}33;
        border-radius:{CARD_RADIUS};
        margin:16px 0;
        '>
        <p style='color:{TITLE_COLOR}; font-size:16px; font-weight:600;
        margin-bottom:8px;'>{title}</p>
        <p style='color:{SECONDARY_TEXT}; font-size:14px;
        margin-bottom:16px;'>{description}</p>
        </div>""",
        unsafe_allow_html=True,
    )
    if action_label and on_action:
        col1, col2, col3 = st.columns([2, 1, 2])
        with col2:
            st.button(action_label, on_click=on_action, use_container_width=True)


# ── Inline Notice ──────────────────────────────────────────


def render_inline_notice(
    message: str,
    kind: str = "info",
) -> None:
    """渲染内联提示。

    Args:
        message: 提示文本。
        kind: 提示类型："info"、"warning"、"success"、"error"。
    """
    kind_styles = {
        "info": (SECONDARY_PURPLE_BG, BRAND_PURPLE, "ℹ"),
        "warning": ("#FFFAEB", "#F79009", "⚠"),
        "success": ("#ECFDF3", "#17B26A", "✓"),
        "error": ("#FEF3F2", "#F04438", "✕"),
    }
    bg, color, icon = kind_styles.get(kind, kind_styles["info"])
    st.markdown(
        f"<div style='"
        f"background-color:{bg};"
        f"border-left:3px solid {color};"
        f"color:{BODY_COLOR};"
        f"padding:10px 14px;"
        f"border-radius:6px;"
        f"margin:12px 0;"
        f"font-size:14px;"
        f"'><strong>{icon}</strong> {message}</div>",
        unsafe_allow_html=True,
    )


# ── Metric Card ────────────────────────────────────────────


def render_metric_card(label: str, value: str | int, delta: str | None = None) -> None:
    """渲染单个 Metric 卡片的基础样式。

    Args:
        label: 指标名称。
        value: 指标值。
        delta: 可选变化量。
    """
    st.metric(label=label, value=str(value), delta=delta)
