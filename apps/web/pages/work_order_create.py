"""创建工作单页面。"""

from __future__ import annotations

import streamlit as st

from apps.web.api_client import ApiError, ConnectionError, ReqPilotApiClient
from apps.web.components.loading_states import (
    show_connection_error,
    show_error_safe,
)
from apps.web.layout import render_project_header_card
from apps.web.pages.project_workspace import safe_parse_uuid
from apps.web.ui_components import render_page_header

_API_CLIENT_KEY = "_reqpilot_api_client"
_CURRENT_PROJECT_ID_KEY = "current_project_id"


def _get_client() -> ReqPilotApiClient:
    result = st.session_state.get(_API_CLIENT_KEY)
    if result is None or not hasattr(result, "create_work_order"):
        result = ReqPilotApiClient()
        st.session_state[_API_CLIENT_KEY] = result
    return result


def _load_project_list(api: ReqPilotApiClient) -> list[object]:
    try:
        return list(api.list_project_overviews())
    except Exception:
        return []


def run(client: ReqPilotApiClient | None = None) -> None:
    api = client if client is not None else _get_client()

    render_page_header("新建需求工作单", "填写基本信息以创建工作单，创建后进入文档准备阶段。")

    projects = _load_project_list(api)
    render_project_header_card(projects=projects)

    project_id_str = st.session_state.get(_CURRENT_PROJECT_ID_KEY)
    if not project_id_str:
        st.info("请先在「项目中心」选择或创建一个项目。")
        return
    project_id_parsed = safe_parse_uuid(project_id_str)
    if project_id_parsed is None:
        return

    # ── 创建表单 ──
    with st.form("work_order_create_form", border=True):
        st.markdown("### 工作单信息")

        name = st.text_input("工作单名称 *", placeholder="例如：HCP 账号批量导入", key="wo_name")
        user_business_version = st.text_input(
            "用户业务版本", placeholder="例如：v1.3、Final、2026-07-30", key="wo_ubv"
        )

        st.markdown("### 需求内容")

        original_requirement = st.text_area(
            "原始需求 *",
            placeholder="请输入或粘贴原始需求描述……",
            height=200,
            key="wo_orig_req",
        )
        background = st.text_area(
            "需求背景",
            placeholder="可选：需求的业务背景和上下文……",
            height=100,
            key="wo_background",
        )
        ai_review_goal = st.text_area(
            "AI 评审目标",
            placeholder="可选：希望 AI 重点关注的内容，如检查冲突、遗漏、风险等……",
            height=100,
            key="wo_ai_goal",
        )

        st.markdown("*关联文档：将在后续阶段选择（10A-2）。*")

        submitted = st.form_submit_button("创建工作单", type="primary", use_container_width=True)

    if submitted:
        if not name or not name.strip():
            st.error("请填写工作单名称。")
            return
        if not original_requirement or not original_requirement.strip():
            st.error("请填写原始需求。")
            return

        try:
            from uuid import UUID

            wo = api.create_work_order(
                project_id=UUID(project_id_str),
                name=name.strip(),
                original_requirement=original_requirement.strip(),
                user_business_version=(
                    user_business_version.strip() if user_business_version else None
                ),
                background=background.strip() if background else None,
                ai_review_goal=ai_review_goal.strip() if ai_review_goal else None,
            )
            # 存储目标 ID 并跳转详情页
            st.session_state["_wo_detail_target"] = str(wo.id)
            st.success("工作单创建成功！")
            st.switch_page("pages/work_order_detail.py")
        except ConnectionError:
            show_connection_error()
        except ApiError as e:
            show_error_safe(e.http_status, e.safe_message)
        except Exception:
            st.error("创建失败，请稍后重试。")

    # ── 返回列表 ──
    st.divider()
    if st.button("← 返回工作单列表", type="secondary"):
        st.switch_page("pages/work_order_list.py")


if __name__ == "__main__":
    run()
