"""ReqPilot Streamlit 应用首页。

提供项目总览和页面导航入口。
使用显式 st.navigation 配置中文菜单。
"""

from pathlib import Path

import streamlit as st

_WEB_ROOT = Path(__file__).resolve().parent
_PAGES_ROOT = _WEB_ROOT / "pages"


def render_home() -> None:
    """首页渲染内容——项目总览与快速开始指引。"""

    # ── 侧边栏 ──
    with st.sidebar:
        st.title("ReqPilot")
        st.caption("AI 需求分析与评审 Copilot")
        st.divider()

        project_id = st.session_state.get("current_project_id")
        if project_id:
            info = st.session_state.get("_current_project_info", {})
            st.success(f"项目：{info.get('name', project_id[:8] + '…')}")
        else:
            st.info("未选择项目")

        st.divider()
        st.caption("API 地址：`REQPILOT_API_BASE_URL`")

    # ── 首页内容 ──
    st.title("ReqPilot")
    st.caption("基于证据、由人主导决策的 AI 需求分析与评审 Copilot")
    st.divider()

    col1, col2 = st.columns(2)
    with col1:
        st.subheader("快速开始")
        st.markdown(
            """
            1. 前往 **项目工作区** 创建或选择一个项目
            2. 在 **文档管理** 中上传需求文档
            3. 文档解析索引完成后即可发起 AI 评审
            """
        )
    with col2:
        st.subheader("当前阶段")
        st.markdown(
            """
            **Phase 6**：Streamlit 产品界面

            - ✅ 项目工作区
            - ✅ 文档管理
            - ✅ AI 需求评审
            - ✅ 人工审核
            - ✅ 需求登记表
            - ✅ 评估看板
            """
        )

    st.divider()
    st.subheader("页面")
    st.markdown(
        """
        - 📁 **项目工作区** — 管理项目和选择工作上下文
        - 📄 **文档管理** — 上传、查看和管理需求文档
        - 🤖 **AI 需求评审** — 发起 AI 评审并查看证据
        - 👤 **人工审核** — 对 AI 结果进行人工复核
        - 📋 **需求登记表** — 查看已确认的需求
        - 📊 **评估看板** — AI 评审质量评估
        """
    )
    st.caption("注意：需求登记表和评估看板的 API 尚未实现，页面为预览状态。")


def main() -> None:
    st.set_page_config(page_title="ReqPilot", page_icon="📋", layout="wide")

    pages = [
        st.Page(render_home, title="首页", default=True),
        st.Page(str(_PAGES_ROOT / "ai_review.py"), title="AI 需求评审"),
        st.Page(str(_PAGES_ROOT / "document_manager.py"), title="文档管理"),
        st.Page(str(_PAGES_ROOT / "evaluation_dashboard.py"), title="评估看板"),
        st.Page(str(_PAGES_ROOT / "human_review.py"), title="人工审核"),
        st.Page(str(_PAGES_ROOT / "project_workspace.py"), title="项目工作区"),
        st.Page(str(_PAGES_ROOT / "requirement_registry.py"), title="需求登记表"),
    ]

    navigation = st.navigation(pages)
    navigation.run()


if __name__ == "__main__":
    main()
