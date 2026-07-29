"""ReqPilot Streamlit 应用首页。

提供项目总览和页面导航入口。
使用显式 st.navigation 配置中文分组菜单。
"""

from pathlib import Path

import streamlit as st

from apps.web.layout import init_page, render_project_context, render_sidebar_header

_WEB_ROOT = Path(__file__).resolve().parent
_PAGES_ROOT = _WEB_ROOT / "pages"


def render_home() -> None:
    """首页渲染内容——项目总览与快速开始指引。"""

    # ── 首页内容 ──
    st.title("ReqPilot")
    st.caption("基于证据、由人主导决策的 AI 需求分析与评审 Copilot")
    st.divider()

    project_id = st.session_state.get("current_project_id")
    if project_id:
        info = st.session_state.get("_current_project_info", {})
        project_name = info.get("name", str(project_id)[:8] + "…")
        st.success(f"当前项目：{project_name}")
    else:
        st.info("尚未选择项目。请前往「项目中心」创建或选择一个项目开始使用。")

    col1, col2 = st.columns(2)
    with col1:
        st.subheader("快速开始")
        st.markdown(
            """
            1. 前往 **项目中心** 创建或选择一个项目
            2. 在 **文档管理** 中上传需求文档
            3. 文档解析索引完成后即可发起 AI 评审
            """
        )
    with col2:
        st.subheader("当前阶段")
        st.markdown(
            """
            **Phase 9.5**：Local UAT & UI 重构

            - ✅ 项目中心
            - ✅ 文档管理
            - ✅ AI 需求评审
            - ✅ 人工审核
            - ✅ 需求登记表
            - ✅ 评估看板
            """
        )

    st.divider()
    st.subheader("功能模块")
    st.markdown(
        """
        - **项目中心** — 管理项目和选择工作上下文
        - **文档管理** — 上传、查看和管理需求文档
        - **AI 需求评审** — 发起 AI 评审并查看证据
        - **人工审核** — 对 AI 结果进行人工复核
        - **需求登记表** — 查看已确认的需求
        - **评估看板** — AI 评审质量评估
        """
    )
    st.caption("注意：需求登记表和评估看板的 API 尚未实现，页面为预览状态。")


def main() -> None:
    # 页面配置与全局主题（必须在第一个 Streamlit 命令处调用）
    init_page()

    # 侧边栏品牌头部（渲染在导航菜单上方）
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
