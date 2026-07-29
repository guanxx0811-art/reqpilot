"""Project Workspace — 项目中心页面（Batch 2 卡片宫格 + dialog 新建/编辑）。"""

from __future__ import annotations

from uuid import UUID

import streamlit as st

from apps.web.api_client import (
    ApiError,
    ConnectionError,
    ReqPilotApiClient,
    UnexpectedResponse,
)
from apps.web.components.loading_states import (
    show_error_safe,
    show_loading,
    show_unexpected_error,
)
from apps.web.theme import SECONDARY_TEXT
from apps.web.ui_components import (
    render_empty_state,
    render_page_header,
    render_status_badge,
)

_API_CLIENT_KEY = "_reqpilot_api_client"
_CURRENT_PROJECT_ID_KEY = "current_project_id"
_CURRENT_PROJECT_INFO_KEY = "_current_project_info"
_OVERVIEW_CACHE_KEY = "_project_overviews"
_FLASH_KEY = "_flash_message"
_EDIT_TARGET_KEY = "_edit_project_dialog_id"

_PROJECT_SCOPED_KEYS = (
    "current_document_id",
    "current_version_id",
    "current_review_run_id",
    "current_workflow_execution_id",
    "current_requirement_id",
    "_document_list",
    "_version_list",
    "upload_target_doc",
    "paste_target_doc",
    "upload_submitted",
    "enqueue_submitted",
    "decision_submitted",
    "enqueue_request_id",
    "decision_submission_id",
    "ai_review_evidence",
    "human_review_evidence",
)

# ── 本地筛选状态 ──
_STATUS_FILTER_OPTIONS = ["全部", "规划中", "进行中", "已完成", "已归档"]
_STATUS_VALUE_MAP = {
    "全部": None,
    "规划中": "planning",
    "进行中": "active",
    "已完成": "completed",
    "已归档": "archived",
}


def _get_client() -> ReqPilotApiClient:
    """获取或创建 API Client，对 Streamlit 模块重载导致类标识变化做防御。"""
    result = st.session_state.get(_API_CLIENT_KEY)
    if result is None or not hasattr(result, "list_project_overviews"):
        result = ReqPilotApiClient()
        st.session_state[_API_CLIENT_KEY] = result
    return result


def _flash(message: str, kind: str = "success") -> None:
    st.session_state[_FLASH_KEY] = (kind, message)


def _consume_flash() -> None:
    msg = st.session_state.pop(_FLASH_KEY, None)
    if msg is None:
        return
    kind, text = msg
    if kind == "success":
        st.success(text)
    elif kind == "warning":
        st.warning(text)
    elif kind == "error":
        st.error(text)


def clear_project_scoped_state() -> None:
    for key in _PROJECT_SCOPED_KEYS:
        st.session_state.pop(key, None)
    st.session_state.pop(_CURRENT_PROJECT_ID_KEY, None)
    st.session_state.pop(_CURRENT_PROJECT_INFO_KEY, None)


def _clear_downstream_state() -> None:
    for key in _PROJECT_SCOPED_KEYS:
        st.session_state.pop(key, None)


def safe_parse_uuid(value: object) -> UUID | None:
    if not isinstance(value, str):
        return None
    try:
        return UUID(value)
    except (ValueError, AttributeError):
        return None


def select_project(project_info: dict[str, object]) -> None:
    """纯状态函数：选择 Project 并清理下游。"""
    pid = project_info["id"]
    st.session_state[_CURRENT_PROJECT_ID_KEY] = pid
    st.session_state[_CURRENT_PROJECT_INFO_KEY] = {
        "id": pid,
        "name": project_info["name"],
        "description": project_info.get("description"),
        "goal": project_info.get("goal"),
        "status": project_info.get("status", "active"),
        "tags": list(project_info.get("tags", []) or []),  # type: ignore[call-overload]
        "created_at": str(project_info.get("created_at", "")),
        "updated_at": str(project_info.get("updated_at", "")),
    }
    _clear_downstream_state()


def perform_create_project(api: ReqPilotApiClient, name: str, description: str | None) -> object:
    """调用 API 创建 Project，异常原样传播。（保留用于测试兼容）"""
    return api.create_project(name, description)


def _refresh_overviews(api: ReqPilotApiClient) -> list:  # type: ignore[type-arg]
    """加载项目概览并缓存到 session_state，失败返回 []。"""
    try:
        overviews = list(api.list_project_overviews())
    except (ConnectionError, UnexpectedResponse, ApiError):
        overviews = []
    st.session_state[_OVERVIEW_CACHE_KEY] = overviews
    return overviews


# ═══════════════════════════════════════════════════════════════════
# Dialog：新建项目
# ═══════════════════════════════════════════════════════════════════


@st.dialog("创建新项目")
def _create_project_dialog(api: ReqPilotApiClient) -> None:
    """新建项目 dialog。"""
    with st.form("create_project_form", clear_on_submit=True, border=False):
        name = st.text_input("项目名称 *", placeholder="输入项目名称")
        description = st.text_area("项目简介 *", placeholder="一两句话描述项目")
        goal = st.text_area("项目目标 *", placeholder="这个项目要达成什么目标？")
        status = st.selectbox(
            "项目状态",
            options=["planning", "active", "completed"],
            format_func=lambda v: {
                "planning": "规划中",
                "active": "进行中",
                "completed": "已完成",
            }.get(v, v),
            index=0,
        )
        tags_raw = st.text_input("标签（逗号分隔）", placeholder="例如：核心, V1, 后端")

        submitted = st.form_submit_button(
            "创建项目",
            type="primary",
        )
        if submitted:
            # 提交后校验必填字段
            name_val = name.strip()
            desc_val = description.strip() or None
            goal_val = goal.strip() or None
            errors: list[str] = []
            if not name_val:
                errors.append("项目名称")
            if not desc_val:
                errors.append("项目简介")
            if not goal_val:
                errors.append("项目目标")
            if errors:
                st.error(f"请填写：{'、'.join(errors)}")
                st.stop()
            tags = (
                list(dict.fromkeys(t.strip() for t in tags_raw.split(",") if t.strip()))
                if tags_raw.strip()
                else []
            )
            with show_loading("创建项目中…"):
                try:
                    new_project = api.create_project(
                        name=name_val,
                        description=desc_val,
                        goal=goal_val,
                        tags=tags,
                        status=status,
                    )
                except ConnectionError as e:
                    show_error_safe(e.http_status, e.safe_message)
                    return
                except UnexpectedResponse as e:
                    show_unexpected_error(e.safe_message)
                    return
                except ApiError as e:
                    show_error_safe(e.http_status, e.safe_message)
                    return
            select_project(
                {
                    "id": str(new_project.id),
                    "name": new_project.name,
                    "description": new_project.description,
                    "goal": new_project.goal,
                    "status": new_project.status,
                    "tags": list(new_project.tags),
                    "created_at": new_project.created_at,
                    "updated_at": new_project.updated_at,
                }
            )
            _refresh_overviews(api)
            _flash(f"项目「{new_project.name}」创建成功")
            st.rerun()


# ═══════════════════════════════════════════════════════════════════
# Dialog：编辑项目
# ═══════════════════════════════════════════════════════════════════


@st.dialog("编辑项目")
def _edit_project_dialog(api: ReqPilotApiClient, project: object) -> None:
    """编辑项目 dialog，回填当前数据。"""
    pid = getattr(project, "id", None)
    cur_name = getattr(project, "name", "")
    cur_desc = getattr(project, "description", None) or ""
    cur_goal = getattr(project, "goal", None) or ""
    cur_status = getattr(project, "status", "active")
    cur_tags = ", ".join(getattr(project, "tags", []) or [])

    with st.form("edit_project_form", clear_on_submit=False, border=False):
        name = st.text_input("项目名称 *", value=cur_name, placeholder="输入项目名称")
        description = st.text_area("项目简介 *", value=cur_desc, placeholder="一两句话描述项目")
        goal = st.text_area("项目目标 *", value=cur_goal, placeholder="这个项目要达成什么目标？")
        status_options = ["planning", "active", "completed", "archived"]
        try:
            status_idx = status_options.index(cur_status)
        except ValueError:
            status_idx = 1  # default active
        status = st.selectbox(
            "项目状态",
            options=status_options,
            format_func=lambda v: {
                "planning": "规划中",
                "active": "进行中",
                "completed": "已完成",
                "archived": "已归档",
            }.get(v, v),
            index=status_idx,
        )
        tags_raw = st.text_input(
            "标签（逗号分隔）", value=cur_tags, placeholder="例如：核心, V1, 后端"
        )

        submitted = st.form_submit_button(
            "保存修改",
            type="primary",
        )
        if submitted and pid:
            # 提交后校验必填字段
            name_val = name.strip()
            desc_val = description.strip() or None
            goal_val = goal.strip() or None
            errors: list[str] = []
            if not name_val:
                errors.append("项目名称")
            if not desc_val:
                errors.append("项目简介")
            if not goal_val:
                errors.append("项目目标")
            if errors:
                st.error(f"请填写：{'、'.join(errors)}")
                st.stop()
            tags = (
                list(dict.fromkeys(t.strip() for t in tags_raw.split(",") if t.strip()))
                if tags_raw.strip()
                else []
            )
            with show_loading("保存中…"):
                try:
                    updated = api.update_project(
                        UUID(str(pid)),
                        name=name_val,
                        description=desc_val,
                        goal=goal_val,
                        tags=tags,
                        status=status,
                    )
                except ConnectionError as e:
                    show_error_safe(e.http_status, e.safe_message)
                    return
                except UnexpectedResponse as e:
                    show_unexpected_error(e.safe_message)
                    return
                except ApiError as e:
                    show_error_safe(e.http_status, e.safe_message)
                    return
            # 如果是当前选中项目，刷新 session_state
            current_id = st.session_state.get(_CURRENT_PROJECT_ID_KEY)
            if current_id and str(current_id) == str(pid):
                st.session_state[_CURRENT_PROJECT_INFO_KEY] = {
                    "id": str(updated.id),
                    "name": updated.name,
                    "description": updated.description,
                    "goal": updated.goal,
                    "status": updated.status,
                    "tags": list(updated.tags),
                    "created_at": updated.created_at,
                    "updated_at": updated.updated_at,
                }
            _refresh_overviews(api)
            _flash(f"项目「{updated.name}」已更新")
            st.rerun()


# ═══════════════════════════════════════════════════════════════════
# 页面入口
# ═══════════════════════════════════════════════════════════════════


def run(client: ReqPilotApiClient | None = None) -> None:
    api = client if client is not None else _get_client()

    render_page_header("项目中心", "管理您的需求分析项目")

    _consume_flash()

    # 校验当前 project_id
    current_id_raw = st.session_state.get(_CURRENT_PROJECT_ID_KEY)
    if current_id_raw is not None and safe_parse_uuid(current_id_raw) is None:
        st.session_state.pop(_CURRENT_PROJECT_ID_KEY, None)
        st.session_state.pop(_CURRENT_PROJECT_INFO_KEY, None)
        _clear_downstream_state()
        st.warning("项目 ID 无效，已重置选择。请重新选择项目。")

    # 加载 overview
    with show_loading("加载项目列表…"):
        overviews = _refresh_overviews(api)
        # 如果缓存失败且客户端参数说明问题
        if not overviews:
            # 尝试通过 list_projects 判断是否只是空数据
            try:
                raw_projects = api.list_projects()
            except ConnectionError as e:
                show_error_safe(e.http_status, e.safe_message)
                return
            except UnexpectedResponse as e:
                show_unexpected_error(e.safe_message)
                return
            except ApiError as e:
                show_error_safe(e.http_status, e.safe_message)
                return
            if not raw_projects:
                # 真的没有项目
                render_empty_state(
                    title="暂无项目",
                    description="创建您的第一个项目，开始需求分析与评审。",
                )
                if st.button("＋ 新建项目", type="primary"):
                    _create_project_dialog(api)
                return
            else:
                # 有项目但 overview 失败——异常展示
                show_unexpected_error("无法获取项目概览数据，请刷新重试")
                return

    # 验证当前 project 仍在列表中
    current_id = st.session_state.get(_CURRENT_PROJECT_ID_KEY)
    if current_id is not None:
        pid = safe_parse_uuid(current_id)
        if pid is not None and not any(str(getattr(o, "id", "")) == str(pid) for o in overviews):
            st.session_state.pop(_CURRENT_PROJECT_ID_KEY, None)
            st.session_state.pop(_CURRENT_PROJECT_INFO_KEY, None)
            _clear_downstream_state()
            st.warning("当前选择的项目已不存在，请重新选择。")

    # ── 搜索与筛选 ──
    st.divider()
    col_search, col_status, col_new = st.columns([5, 3, 2])
    with col_search:
        search_text = st.text_input(
            "搜索项目",
            placeholder="搜索名称、简介、目标或标签…",
            label_visibility="collapsed",
        )
    with col_status:
        status_filter_label = st.selectbox(
            "状态筛选",
            options=_STATUS_FILTER_OPTIONS,
            label_visibility="collapsed",
        )
        status_filter_value = _STATUS_VALUE_MAP[status_filter_label]
    with col_new:
        st.button(
            "＋ 新建项目",
            type="primary",
            use_container_width=True,
            on_click=lambda: _create_project_dialog(api),
        )

    # ── 本地过滤 ──
    filtered = list(overviews)
    if status_filter_value:
        filtered = [o for o in filtered if getattr(o, "status", "") == status_filter_value]
    if search_text.strip():
        q = search_text.strip().lower()
        filtered = [
            o
            for o in filtered
            if q in getattr(o, "name", "").lower()
            or q in (getattr(o, "description", None) or "").lower()
            or q in (getattr(o, "goal", None) or "").lower()
            or any(q in (t or "").lower() for t in (getattr(o, "tags", []) or []))
        ]

    if not filtered:
        render_empty_state(
            title="没有匹配的项目",
            description="尝试调整搜索条件或状态筛选。",
        )
        if st.button("清除筛选"):
            st.rerun()
        return

    st.caption(f"共 {len(filtered)} 个项目")

    # ── 卡片宫格 ──
    cols = st.columns(3)
    current_id = st.session_state.get(_CURRENT_PROJECT_ID_KEY)

    for idx, o in enumerate(filtered):
        col = cols[idx % 3]
        proj_id = str(getattr(o, "id", ""))
        name = getattr(o, "name", "")
        desc = getattr(o, "description", None)
        status = getattr(o, "status", "active")
        tags = list(getattr(o, "tags", []) or [])
        doc_count = getattr(o, "document_count", 0)
        req_count = getattr(o, "requirement_count", 0)
        pending = getattr(o, "pending_review_count", 0)
        updated = str(getattr(o, "updated_at", ""))[:10]
        is_selected = current_id and str(current_id) == proj_id

        with col:
            card_class = "reqpilot-card-selected" if is_selected else "reqpilot-card"
            # 打开自定义卡片容器（CSS 定义见 theme.py）
            st.markdown(
                f'<div class="{card_class}">',
                unsafe_allow_html=True,
            )

            with st.container():
                # 名称行 + 当前项目标签
                name_html = (
                    f"<span style='font-weight:600; font-size:15px; color:#101828;'>{name}</span>"
                )
                if is_selected:
                    name_html += (
                        " <span style='display:inline-block;background:#7F56D9;"
                        "color:#FFFFFF;padding:1px 8px;border-radius:10px;"
                        "font-size:11px;font-weight:500;margin-left:6px;'>当前项目</span>"
                    )
                st.markdown(name_html, unsafe_allow_html=True)

                # 状态
                render_status_badge(status)

                # 简介区（始终占两行高度）
                if desc:
                    truncated = desc[:100] + "…" if len(desc) > 100 else desc
                    desc_content = truncated
                else:
                    desc_content = "&nbsp;"
                st.markdown(
                    f"<p style='color:{SECONDARY_TEXT}; font-size:13px; "
                    f"line-height:1.4; margin:6px 0; min-height:2.8em; "
                    f"display:-webkit-box; -webkit-line-clamp:2; "
                    f"-webkit-box-orient:vertical; overflow:hidden;'>{desc_content}</p>",
                    unsafe_allow_html=True,
                )

                # 标签区（始终保留一行高度）
                if tags:
                    shown_tags = tags[:3]
                    tag_parts = []
                    for t in shown_tags:
                        tag_parts.append(
                            f"<span style='display:inline-block;background:#F9F5FF;"
                            f"color:#7F56D9;padding:1px 6px;border-radius:6px;"
                            f"font-size:11px;margin-right:3px;'>{t}</span>"
                        )
                    tag_html = " ".join(tag_parts)
                    if len(tags) > 3:
                        tag_html += (
                            f"<span style='color:{SECONDARY_TEXT};font-size:11px;'>"
                            f"+{len(tags) - 3}</span>"
                        )
                else:
                    tag_html = "&nbsp;"
                st.markdown(
                    f"<div style='margin:4px 0; min-height:1.4em;'>{tag_html}</div>",
                    unsafe_allow_html=True,
                )

                # 统计
                st.markdown(
                    f"<span style='color:{SECONDARY_TEXT}; font-size:12px;'>"
                    f"📄{doc_count}　📋{req_count}　⏳{pending}</span>",
                    unsafe_allow_html=True,
                )
                # 更新时间
                st.caption(f"更新于 {updated}")

                # 操作按钮：始终两列等高
                col_enter, col_edit = st.columns(2)
                with col_enter:
                    if is_selected:
                        st.button(
                            "已进入",
                            key=f"enter_{proj_id}",
                            disabled=True,
                            use_container_width=True,
                        )
                    else:
                        if st.button("进入", key=f"enter_{proj_id}", use_container_width=True):
                            select_project(
                                {
                                    "id": proj_id,
                                    "name": name,
                                    "description": desc,
                                    "goal": getattr(o, "goal", None),
                                    "status": status,
                                    "tags": tags,
                                    "created_at": str(getattr(o, "created_at", "")),
                                    "updated_at": str(getattr(o, "updated_at", "")),
                                }
                            )
                            st.rerun()
                with col_edit:
                    if st.button("编辑", key=f"edit_{proj_id}", use_container_width=True):
                        _edit_project_dialog(api, o)

            # 关闭自定义卡片容器
            st.markdown("</div>", unsafe_allow_html=True)


if __name__ == "__main__":
    run()
