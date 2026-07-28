"""Evidence Card — 可复用的证据展示组件。

只展示安全字段：citation handle、来源文档、版本、引用片段、位置和关系类型。
不展示 embedding、chunk payload、模型 Prompt、数据库 record dump、
processing token、lease、generation、worker_id 或 checkpoint。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import streamlit as st

if TYPE_CHECKING:
    from apps.web.api_client import EvidenceInfo


def evidence_card(evidence: EvidenceInfo) -> None:
    """渲染单条 Evidence 卡片。"""
    with st.container(border=True):
        # 第一行：reference + rank
        col1, col2 = st.columns([6, 1])
        with col1:
            st.caption(f"📎 证据 #{evidence.rank}")
        with col2:
            score_label = evidence.score_type.upper()
            st.caption(f"{evidence.score:+.4f} ({score_label})")

        # 引用原文片段
        st.markdown(f"> {evidence.text}")

        # 来源信息行
        col_src, col_pos = st.columns(2)
        with col_src:
            st.caption(f"来源：{evidence.reference}")
        with col_pos:
            location_parts: list[str] = []
            if evidence.page_number:
                location_parts.append(f"第 {evidence.page_number} 页")
            if evidence.slide_number:
                location_parts.append(f"第 {evidence.slide_number} 张")
            if evidence.sheet_name:
                location_parts.append(evidence.sheet_name)
                if evidence.cell_range:
                    location_parts.append(f" {evidence.cell_range}")
            if evidence.heading_path:
                location_parts.append(" > ".join(evidence.heading_path))
            if location_parts:
                st.caption("；".join(location_parts))
            else:
                st.caption(f"chunk #{evidence.chunk_index}")


def evidence_list(evidence_items: list[EvidenceInfo]) -> None:
    """渲染 Evidence 列表。"""
    if not evidence_items:
        from apps.web.components.loading_states import show_empty

        show_empty("暂无证据")
        return
    for ev in evidence_items:
        evidence_card(ev)
