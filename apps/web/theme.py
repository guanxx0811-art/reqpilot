"""ReqPilot UI 设计 Token 与全局 CSS。

Batch 1：建立 Untitled UI 风格基础层。
集中管理颜色、字体、间距、圆角、阴影和 Streamlit 产品展示模式 CSS。
"""

from __future__ import annotations

import streamlit as st

# ── 设计 Token ────────────────────────────────────────────

# 背景色
PAGE_BG = "#FAFAFC"
CARD_BG = "#FFFFFF"
SIDEBAR_BG = "#FFFFFF"
SECONDARY_PURPLE_BG = "#F9F5FF"
SELECTED_MENU_BG = "#F4EBFF"

# 品牌紫色
BRAND_PURPLE = "#7F56D9"
BRAND_PURPLE_HOVER = "#6941C6"
BRAND_PURPLE_ACTIVE = "#53389E"

# 边框
PURPLE_BORDER = "#E9D7FE"
NORMAL_BORDER = "#EAECF0"

# 文字
TITLE_COLOR = "#101828"
BODY_COLOR = "#344054"
SECONDARY_TEXT = "#667085"
HINT_TEXT = "#98A2B3"

# 状态色
STATUS_SUCCESS = "#17B26A"
STATUS_PROCESSING = "#7F56D9"
STATUS_PENDING = "#F79009"
STATUS_FAILED = "#F04438"
STATUS_DRAFT = "#98A2B3"

# 字体
FONT_SANS = "'Inter', 'PingFang SC', 'Microsoft YaHei', system-ui, -apple-system, sans-serif"
FONT_MONO = "'SF Mono', 'Fira Code', 'Consolas', monospace"

# 字号
TITLE_SIZE = "28px"
MODULE_TITLE_SIZE = "18px"
BODY_SIZE = "15px"
CAPTION_SIZE = "13px"

# 间距
PAGE_PADDING_X = "28px"
CARD_PADDING = "22px"
CARD_GAP = "20px"

# 圆角
CARD_RADIUS = "10px"
BUTTON_RADIUS = "8px"

# 阴影
CARD_SHADOW = "0 1px 3px rgba(16, 24, 40, 0.06), 0 1px 2px rgba(16, 24, 40, 0.04)"

# 布局
PAGE_MAX_WIDTH = "1440px"
SIDEBAR_WIDTH = "240px"


# ── 全局 CSS ──────────────────────────────────────────────

_GLOBAL_CSS = f"""
/* ===== ReqPilot Untitled UI 基础层 ===== */

/* ── 根变量 ── */
:root {{
    --rp-page-bg: {PAGE_BG};
    --rp-card-bg: {CARD_BG};
    --rp-sidebar-bg: {SIDEBAR_BG};
    --rp-purple-bg: {SECONDARY_PURPLE_BG};
    --rp-selected-bg: {SELECTED_MENU_BG};
    --rp-brand: {BRAND_PURPLE};
    --rp-brand-hover: {BRAND_PURPLE_HOVER};
    --rp-brand-active: {BRAND_PURPLE_ACTIVE};
    --rp-purple-border: {PURPLE_BORDER};
    --rp-border: {NORMAL_BORDER};
    --rp-title: {TITLE_COLOR};
    --rp-body: {BODY_COLOR};
    --rp-secondary: {SECONDARY_TEXT};
    --rp-hint: {HINT_TEXT};
    --rp-success: {STATUS_SUCCESS};
    --rp-processing: {STATUS_PROCESSING};
    --rp-pending: {STATUS_PENDING};
    --rp-failed: {STATUS_FAILED};
    --rp-draft: {STATUS_DRAFT};
    --rp-font: {FONT_SANS};
    --rp-font-mono: {FONT_MONO};
    --rp-radius-card: {CARD_RADIUS};
    --rp-radius-btn: {BUTTON_RADIUS};
    --rp-shadow-card: {CARD_SHADOW};
    --rp-max-width: {PAGE_MAX_WIDTH};
}}

/* ── 全局字体 ── */
/* 注意：span 不在列表中——Streamlit Material Icons 使用 span.material-symbols-outlined。
   对 span 强制 !important 会覆盖图标字体，导致 ligature 原始文字（expand_more 等）暴露。 */
html, body, .stApp, .stMarkdown, .stText, p, div, button, input, textarea, select {{
    font-family: {FONT_SANS} !important;
}}

code, pre, .stCodeBlock, .stCode {{
    font-family: {FONT_MONO} !important;
}}

/* ── 页面背景 ── */
.stApp {{
    background-color: {PAGE_BG};
}}

.stMainBlockContainer {{
    max-width: {PAGE_MAX_WIDTH} !important;
    padding-left: {PAGE_PADDING_X} !important;
    padding-right: {PAGE_PADDING_X} !important;
}}

/* ── 侧边栏 ── */
[data-testid="stSidebar"] {{
    background-color: {SIDEBAR_BG};
}}

/* ── 侧边栏品牌区（CSS ::before 置于导航顶部）── */
/* Streamlit 1.60: 导航根节点为 div[data-testid="stSidebarNav"]，不使用标签限定。 */
[data-testid="stSidebarNav"]::before {{
    content: "ReqPilot\\A AI 需求分析与评审 Copilot";
    display: block;
    white-space: pre;
    font-family: {FONT_SANS};
    font-size: 22px;
    font-weight: 700;
    line-height: 1.2;
    color: {TITLE_COLOR};
    padding: 10px 8px 14px 8px;
    border-bottom: 1px solid {NORMAL_BORDER};
    margin-bottom: 8px;
}}

/* ── 一级菜单分组标题 ── */
/* Streamlit 1.60: 分组标题使用 data-testid="stNavSectionHeader" */
[data-testid="stNavSectionHeader"] {{
    background-color: {SECONDARY_PURPLE_BG} !important;
    font-size: 14px !important;
    font-weight: 600 !important;
    line-height: 20px !important;
    color: {TITLE_COLOR} !important;
    padding: 8px 10px !important;
    border-radius: 6px !important;
    margin-top: 10px !important;
    margin-bottom: 2px !important;
}}
[data-testid="stNavSectionHeader"]:first-of-type {{
    margin-top: 4px !important;
}}

/* ── 二级页面链接 ── */
a[data-testid="stSidebarNavLink"] {{
    font-size: 15px !important;
    min-height: 40px !important;
    padding-top: 9px !important;
    padding-bottom: 9px !important;
    margin-top: 2px !important;
    margin-bottom: 2px !important;
    margin-left: 6px !important;
    border-radius: 8px !important;
}}
a[data-testid="stSidebarNavLink"]:hover {{
    background-color: {SECONDARY_PURPLE_BG} !important;
}}
a[data-testid="stSidebarNavLink"][aria-current="page"] {{
    background-color: {SELECTED_MENU_BG} !important;
    color: {BRAND_PURPLE} !important;
    font-weight: 500 !important;
    border-radius: 8px !important;
}}

/* ── Streamlit 产品展示模式：隐藏品牌痕迹 ── */
/* 侧边栏固定展开（initial_sidebar_state="locked"），不通过 CSS 控制 toolbar。
   产品展示模式通过 .streamlit/config.toml 中 toolbarMode="minimal" 实现。 */

/* 顶部彩色装饰条 */
[data-testid="stDecoration"] {{
    display: none !important;
}}

/* Footer */
footer {{
    display: none !important;
}}

/* "Made with Streamlit" */
[data-testid="stFooter"] {{
    display: none !important;
}}

/* 三点菜单 */
#MainMenu {{
    visibility: hidden !important;
}}

/* 减少顶部多余空白 */
.stApp > header {{
    background-color: transparent;
}}

.appview-container .main > .block-container {{
    padding-top: 1.5rem;
}}

/* ── 按钮 ── */
.stButton > button {{
    border-radius: {BUTTON_RADIUS} !important;
    font-family: {FONT_SANS} !important;
    font-weight: 500 !important;
}}

.stButton > button[kind="primary"] {{
    background-color: {BRAND_PURPLE} !important;
    border-color: {BRAND_PURPLE} !important;
    color: #FFFFFF !important;
}}

.stButton > button[kind="primary"]:hover {{
    background-color: {BRAND_PURPLE_HOVER} !important;
    border-color: {BRAND_PURPLE_HOVER} !important;
}}

.stButton > button[kind="primary"]:active {{
    background-color: {BRAND_PURPLE_ACTIVE} !important;
    border-color: {BRAND_PURPLE_ACTIVE} !important;
}}

.stButton > button[kind="secondary"] {{
    background-color: #FFFFFF !important;
    border: 1px solid {NORMAL_BORDER} !important;
    color: {BODY_COLOR} !important;
}}

.stButton > button[kind="secondary"]:hover {{
    background-color: {SECONDARY_PURPLE_BG} !important;
    border-color: {PURPLE_BORDER} !important;
}}

/* ── 卡片容器 ── */
[data-testid="stExpander"] {{
    border: 1px solid {NORMAL_BORDER} !important;
    border-radius: {CARD_RADIUS} !important;
    box-shadow: {CARD_SHADOW} !important;
    background-color: {CARD_BG} !important;
}}

/* ── 输入控件 ── */
input, textarea, select, .stTextInput input, .stTextArea textarea, .stSelectbox select {{
    border-radius: {BUTTON_RADIUS} !important;
    border-color: {NORMAL_BORDER} !important;
    font-family: {FONT_SANS} !important;
}}

input:focus, textarea:focus, select:focus {{
    border-color: {BRAND_PURPLE} !important;
    box-shadow: 0 0 0 2px {PURPLE_BORDER} !important;
}}

/* ── 表格 ── */
.stDataFrame {{
    border: 1px solid {NORMAL_BORDER} !important;
    border-radius: {CARD_RADIUS} !important;
}}

.stDataFrame th {{
    background-color: {PAGE_BG} !important;
    color: {SECONDARY_TEXT} !important;
    font-weight: 600 !important;
}}

/* ── Metric ── */
[data-testid="stMetric"] {{
    background-color: {CARD_BG} !important;
    border: 1px solid {NORMAL_BORDER} !important;
    border-radius: {CARD_RADIUS} !important;
    padding: 16px !important;
}}

/* ── 项目卡片选中态 ── */
/* st.container(border=True, key="spc_...") → class ~= st-key-spc_ */
div[class*="st-key-spc_"] {{
    background: {SECONDARY_PURPLE_BG} !important;
    border-color: {BRAND_PURPLE} !important;
    box-shadow: 0 4px 12px rgba(127, 86, 217, 0.12) !important;
}}

/* ── Dialog 位置调整 ── */
/* 内部面板下移，遮罩保持全屏覆盖 */
[data-testid="stDialog"] > div:first-child {{
    margin-top: 6vh !important;
    max-height: 84vh !important;
    overflow-y: auto !important;
}}
@media (max-height: 700px) {{
    [data-testid="stDialog"] > div:first-child {{
        margin-top: 2vh !important;
        max-height: 92vh !important;
    }}
}}

/* ── 分割线 ── */
hr, .stDivider {{
    border-color: {NORMAL_BORDER} !important;
}}

/* ── 消息提示 ── */
.stAlert {{
    border-radius: {CARD_RADIUS} !important;
}}

/* 窄屏回退 */
@media (max-width: 768px) {{
    .stMainBlockContainer {{
        padding-left: 12px !important;
        padding-right: 12px !important;
    }}
}}
"""


def apply_theme() -> None:
    """注入全局 CSS 主题。

    应在 st.set_page_config 之后、任何页面内容渲染之前调用。
    可以在页面中多次调用（Streamlit CSS 注入是幂等的）。
    """
    st.markdown(f"<style>{_GLOBAL_CSS}</style>", unsafe_allow_html=True)


# ── 状态 Badge 映射 ──

STATUS_STYLE_MAP: dict[str, dict[str, str]] = {
    "planning": {"bg": "#F0F2F5", "color": SECONDARY_TEXT, "label": "规划中"},
    "completed": {"bg": "#ECFDF3", "color": STATUS_SUCCESS, "label": "已完成"},
    "archived": {"bg": "#F9FAFB", "color": HINT_TEXT, "label": "已归档"},
    "active": {"bg": "#F4EBFF", "color": BRAND_PURPLE, "label": "进行中"},
    "running": {"bg": "#F4EBFF", "color": BRAND_PURPLE, "label": "运行中"},
    "pending": {"bg": "#FFFAEB", "color": STATUS_PENDING, "label": "待处理"},
    "awaiting_human": {"bg": "#FFFAEB", "color": STATUS_PENDING, "label": "待审核"},
    "failed": {"bg": "#FEF3F2", "color": STATUS_FAILED, "label": "失败"},
    "draft": {"bg": "#F9FAFB", "color": STATUS_DRAFT, "label": "草稿"},
    "parsing": {"bg": "#F4EBFF", "color": BRAND_PURPLE, "label": "解析中"},
    "parsed": {"bg": "#ECFDF3", "color": STATUS_SUCCESS, "label": "已解析"},
    "ready": {"bg": "#ECFDF3", "color": STATUS_SUCCESS, "label": "就绪"},
    "indexing": {"bg": "#F4EBFF", "color": BRAND_PURPLE, "label": "索引中"},
    "indexed": {"bg": "#ECFDF3", "color": STATUS_SUCCESS, "label": "已索引"},
    "queued": {"bg": "#F9FAFB", "color": STATUS_DRAFT, "label": "排队中"},
    "needs_clarification": {"bg": "#FFFAEB", "color": STATUS_PENDING, "label": "待澄清"},
    "confirmed": {"bg": "#ECFDF3", "color": STATUS_SUCCESS, "label": "已确认"},
    "rejected": {"bg": "#FEF3F2", "color": STATUS_FAILED, "label": "已拒绝"},
    "superseded": {"bg": "#F9FAFB", "color": STATUS_DRAFT, "label": "已取代"},
    "implemented": {"bg": "#ECFDF3", "color": STATUS_SUCCESS, "label": "已实现"},
}


def get_status_style(status: str) -> dict[str, str]:
    """获取状态对应的颜色样式，未知状态返回灰色默认。"""
    return STATUS_STYLE_MAP.get(
        status,
        {"bg": "#F9FAFB", "color": STATUS_DRAFT, "label": status},
    )
