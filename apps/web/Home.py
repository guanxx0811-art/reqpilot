"""ReqPilot Streamlit 首页。"""

import streamlit as st

st.set_page_config(page_title="ReqPilot", page_icon="📋")

st.title("ReqPilot")
st.caption("基于证据、由人主导决策的 AI 需求分析与评审 Copilot")

st.divider()

st.header("当前阶段")
st.write("Phase 0：项目初始化（最小工程骨架）")

st.header("后续页面")
st.markdown(
    """
- 项目工作区
- 文档管理
- AI 需求评审
- 人工审核
- 需求登记表
- 评估看板

后续阶段逐步开放。
"""
)
