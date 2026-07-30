"""工作单详情——Phase 10A-2 文档准备 + AI 评审阶段。

布局：
- 紧凑 Header（名称、状态 Badge、版本、时间）
- 四阶段步骤条
- 已完成阶段：默认折叠、可展开、只读
- 当前阶段：默认展开
- AI 结果卡片：单层、字段标签加粗、Badge 化类型/风险/置信度
"""

from __future__ import annotations

from uuid import UUID

import streamlit as st

from apps.web.api_client import (
    AIReviewDetail,
    AIReviewInfo,
    ConnectionError,
    ReqPilotApiClient,
    WorkOrderInfo,
)
from apps.web.components.loading_states import show_connection_error, show_empty
from apps.web.layout import render_project_header_card
from apps.web.pages.project_workspace import safe_parse_uuid
from apps.web.theme import (
    BODY_COLOR,
    BRAND_PURPLE,
    HINT_TEXT,
    SECONDARY_TEXT,
    STATUS_FAILED,
    STATUS_PENDING,
    STATUS_SUCCESS,
    TITLE_COLOR,
)
from apps.web.ui_components import render_status_badge

_API_CLIENT_KEY = "_reqpilot_api_client"
_CURRENT_PROJECT_ID_KEY = "current_project_id"

# ── 阶段定义 ──

_PHASE_KEYS = [
    "document_preparation",
    "ai_review",
    "human_review",
    "requirement_registration",
]

_PHASE_LABELS = {
    "document_preparation": "文档准备",
    "ai_review": "AI 需求评审",
    "human_review": "人工审核",
    "requirement_registration": "记入需求登记表",
}

_UNLOCK_HINTS = {
    "ai_review": "请先完成文档准备并提交 AI 评审",
    "human_review": "请先完成 AI 评审并提交人工审核",
    "requirement_registration": "等待完成人工审核",
}


def _get_client() -> ReqPilotApiClient:
    result = st.session_state.get(_API_CLIENT_KEY)
    if result is None or not hasattr(result, "get_work_order"):
        result = ReqPilotApiClient()
        st.session_state[_API_CLIENT_KEY] = result
    return result


def _load_project_list(api: ReqPilotApiClient) -> list[object]:
    try:
        return list(api.list_project_overviews())
    except Exception:
        return []


def _phase_label(phase: str) -> str:
    return _PHASE_LABELS.get(phase, phase)


def _status_label(status: str) -> str:
    labels = {
        "draft": "草稿",
        "ai_review_queued": "AI 评审排队中",
        "ai_review_running": "AI 评审执行中",
        "ai_review_pending_confirmation": "AI 评审结果待确认",
        "awaiting_human_review": "待人工审核",
        "human_review_in_progress": "人工审核中",
        "registration_in_progress": "正在记入需求登记表",
        "registration_failed": "记入需求登记表失败",
        "completed": "已完成",
        "cancelling": "取消中",
        "cancelled": "已作废",
        "cancel_failed": "作废失败",
    }
    return labels.get(status, status)


def _fmt_ts(ts: str) -> str:
    if not ts:
        return "—"
    try:
        from datetime import datetime

        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    except (ValueError, TypeError):
        return ts[:19] if len(ts) >= 19 else ts


def _phase_order() -> list[str]:
    return _PHASE_KEYS


# ── Session helpers ──


def _ensure_edit_state(wo: WorkOrderInfo) -> None:
    key = f"_wo_edit_{wo.id}"
    if key not in st.session_state:
        st.session_state[key] = {
            "name": wo.name,
            "original_requirement": wo.original_requirement,
            "user_business_version": wo.user_business_version or "",
            "background": wo.background or "",
            "ai_review_goal": wo.ai_review_goal or "",
        }


def _get_edit_state(wo_id: str) -> dict[str, str]:
    return st.session_state.get(f"_wo_edit_{wo_id}", {})  # type: ignore[no-any-return]


def _clear_edit_state(wo_id: str) -> None:
    key = f"_wo_edit_{wo_id}"
    if key in st.session_state:
        del st.session_state[key]


# ── 页面主体 ──


def run(client: ReqPilotApiClient | None = None) -> None:
    api = client if client is not None else _get_client()

    projects = _load_project_list(api)
    render_project_header_card(projects=projects)

    project_id_str = st.session_state.get(_CURRENT_PROJECT_ID_KEY)
    if not project_id_str:
        return
    project_id_parsed = safe_parse_uuid(project_id_str)
    if project_id_parsed is None:
        return

    target_str = st.session_state.get("_wo_detail_target")
    if not target_str:
        st.info("请从工作单列表选择一个工作单查看。")
        if st.button("← 前往工作单列表"):
            st.switch_page("pages/work_order_list.py")
        return

    target_id = safe_parse_uuid(target_str)
    if target_id is None:
        st.error("无效的工作单 ID。")
        return

    try:
        wo = api.get_work_order(UUID(project_id_str), target_id)
    except ConnectionError:
        show_connection_error()
        return
    except Exception:
        st.error("加载工作单失败，请稍后重试。")
        return

    if wo is None:
        show_empty(title="工作单不存在", description="该工作单可能已被删除或无权访问。")
        return

    _ensure_edit_state(wo)

    # ═══════════════════════════════════════════
    # 紧凑 Header
    # ═══════════════════════════════════════════
    _render_compact_header(wo)

    st.divider()

    # ═══════════════════════════════════════════
    # 四阶段步骤条
    # ═══════════════════════════════════════════
    _render_phase_stepper(wo)

    st.divider()

    # ═══════════════════════════════════════════
    # 阶段内容
    # ═══════════════════════════════════════════
    current_phase = wo.phase
    phases = _phase_order()
    current_idx = phases.index(current_phase) if current_phase in phases else 0

    for idx, phase_value in enumerate(phases):
        is_current = phase_value == current_phase
        is_unlocked = idx <= current_idx
        phase_title = f"{idx + 1}. {_phase_label(phase_value)}"

        if is_current:
            expander_label = f"🟢 **{phase_title}** ← 当前阶段"
            expanded = True
        elif is_unlocked:
            expander_label = f"✅ **{phase_title}**（已完成）"
            expanded = False
        else:
            expander_label = f"🔒 **{phase_title}**（待解锁）"
            expanded = False

        with st.expander(expander_label, expanded=expanded):
            if phase_value == "document_preparation" and is_current:
                _render_document_preparation(api, wo)
            elif phase_value == "document_preparation" and is_unlocked:
                _render_document_preparation_readonly(api, wo)
            elif phase_value == "ai_review" and is_current:
                _render_ai_review(api, wo)
            elif phase_value == "ai_review" and is_unlocked:
                _render_ai_review_readonly(api, wo)
            elif phase_value == "human_review" and is_current:
                _render_human_review_placeholder()
            elif phase_value == "human_review" and is_unlocked:
                st.caption("人工审核已完成。")
            elif phase_value == "requirement_registration" and is_current:
                st.caption("记入需求登记表阶段。（10A-3 实现）")
            elif phase_value == "requirement_registration" and is_unlocked:
                st.caption("已记入需求登记表。")
            elif not is_unlocked:
                st.caption(_UNLOCK_HINTS.get(phase_value, "等待前一阶段完成。"))

    st.divider()
    col1, _ = st.columns([1, 3])
    with col1:
        if st.button("← 返回工作单列表", type="secondary", use_container_width=True):
            st.switch_page("pages/work_order_list.py")


# ═══════════════════════════════════════════════
# 紧凑 Header
# ═══════════════════════════════════════════════


def _render_compact_header(wo: WorkOrderInfo) -> None:
    """紧凑 Header：名称 + 状态 Badge / 版本信息 / 创建时间。"""
    col_title, col_status = st.columns([7, 3])
    with col_title:
        st.markdown(
            f"<span style='font-size:22px;font-weight:700;color:{TITLE_COLOR};'>{wo.name}</span>",
            unsafe_allow_html=True,
        )
    with col_status:
        render_status_badge(wo.status, label_override=_status_label(wo.status))

    st.markdown(
        f"<p style='color:{SECONDARY_TEXT};font-size:13px;margin:4px 0 0 0;'>"
        f"工作流版本 V{wo.workflow_version}"
        f"　·　用户业务版本 {wo.user_business_version or '未提供'}"
        f"　·　创建时间：{_fmt_ts(wo.created_at)}"
        f"</p>",
        unsafe_allow_html=True,
    )


# ═══════════════════════════════════════════════
# 四阶段步骤条
# ═══════════════════════════════════════════════


def _render_phase_stepper(wo: WorkOrderInfo) -> None:
    """四阶段步骤条：已完成 / 进行中 / 待解锁 / 失败。"""
    current_phase = wo.phase
    phases = _PHASE_KEYS
    current_idx = phases.index(current_phase) if current_phase in phases else 0

    cols = st.columns(len(phases))
    for idx, phase_value in enumerate(phases):
        phase_name = _PHASE_LABELS[phase_value]
        is_past = idx < current_idx
        is_current = idx == current_idx

        with cols[idx]:
            if is_past:
                _render_step_done(phase_name)
            elif is_current:
                _render_step_current(phase_name, idx + 1)
            else:
                _render_step_locked(phase_name, wo.status)


def _render_step_done(name: str) -> None:
    st.markdown(
        f"<div style='text-align:center;'>"
        f"<span style='display:inline-block;width:28px;height:28px;border-radius:50%;"
        f"background-color:{STATUS_SUCCESS};color:#fff;line-height:28px;font-size:14px;'>✓</span>"
        f"<p style='color:{STATUS_SUCCESS};font-size:12px;font-weight:500;margin:4px 0 0 0;'>"
        f"{name}</p>"
        f"<p style='color:{HINT_TEXT};font-size:11px;margin:0;'>已完成</p>"
        f"</div>",
        unsafe_allow_html=True,
    )


def _render_step_current(name: str, num: int) -> None:
    st.markdown(
        f"<div style='text-align:center;'>"
        f"<span style='display:inline-block;width:28px;height:28px;border-radius:50%;"
        f"background-color:{BRAND_PURPLE};color:#fff;line-height:28px;font-size:14px;"
        f"font-weight:600;'>{num}</span>"
        f"<p style='color:{BRAND_PURPLE};font-size:12px;font-weight:600;margin:4px 0 0 0;'>"
        f"{name}</p>"
        f"<p style='color:{BRAND_PURPLE};font-size:11px;margin:0;'>进行中</p>"
        f"</div>",
        unsafe_allow_html=True,
    )


def _render_step_locked(name: str, _status: str) -> None:
    st.markdown(
        f"<div style='text-align:center;'>"
        f"<span style='display:inline-block;width:28px;height:28px;border-radius:50%;"
        f"background-color:#E4E7EC;color:{HINT_TEXT};line-height:28px;font-size:14px;'>○</span>"
        f"<p style='color:{HINT_TEXT};font-size:12px;font-weight:400;margin:4px 0 0 0;'>"
        f"{name}</p>"
        f"<p style='color:{HINT_TEXT};font-size:11px;margin:0;'>待解锁</p>"
        f"</div>",
        unsafe_allow_html=True,
    )


# ═══════════════════════════════════════════════
# 阶段一：文档准备（可编辑）
# ═══════════════════════════════════════════════


def _render_document_preparation(api: ReqPilotApiClient, wo: WorkOrderInfo) -> None:
    pid = wo.project_id
    edit = _get_edit_state(str(wo.id))

    new_name = st.text_input("工作单名称", value=edit.get("name", wo.name), key=f"dp_name_{wo.id}")
    new_orig = st.text_area(
        "原始需求",
        value=edit.get("original_requirement", wo.original_requirement),
        height=150,
        key=f"dp_orig_{wo.id}",
    )
    new_ubv = st.text_input(
        "用户业务版本",
        value=edit.get("user_business_version", wo.user_business_version or ""),
        key=f"dp_ubv_{wo.id}",
        placeholder="可选，如 v1.3、Final",
    )
    new_bg = st.text_area(
        "需求背景",
        value=edit.get("background", wo.background or ""),
        height=100,
        key=f"dp_bg_{wo.id}",
        placeholder="可选",
    )
    new_goal = st.text_area(
        "AI 评审目标",
        value=edit.get("ai_review_goal", wo.ai_review_goal or ""),
        height=100,
        key=f"dp_goal_{wo.id}",
        placeholder="可选，描述本次 AI 评审需要关注的重点",
    )

    st.session_state[f"_wo_edit_{wo.id}"] = {
        "name": new_name,
        "original_requirement": new_orig,
        "user_business_version": new_ubv,
        "background": new_bg,
        "ai_review_goal": new_goal,
    }

    # 关联文档版本
    st.markdown("#### 关联文档")
    try:
        documents = api.list_documents(UUID(str(pid)))
    except Exception:
        documents = []

    if not documents:
        st.info("当前项目暂无文档。请先在文档管理页面上传文档。")
    else:
        try:
            current_linked = api.get_work_order_document_versions(UUID(str(pid)), UUID(str(wo.id)))
        except Exception:
            current_linked = []

        linked_ids = {v["document_version_id"] for v in current_linked}
        selected_entries: list[dict[str, object]] = list(current_linked)

        for doc in documents:
            with st.expander(f"📄 {doc.title}", expanded=False):
                try:
                    versions = api.list_versions(UUID(str(pid)), UUID(str(doc.id)))
                except Exception:
                    versions = []
                    st.caption("加载版本失败")

                if not versions:
                    st.caption("该文档暂无版本。")
                    continue

                for ver in versions:
                    dv_key = f"dv_{wo.id}_{ver.id}"
                    is_linked = str(ver.id) in linked_ids
                    label = (
                        f"v{ver.version_number} — "
                        f"{ver.filename or '（无文件名）'} "
                        f"({_parse_status_cn(ver.parse_status)})"
                    )
                    checked = st.checkbox(label, value=is_linked, key=dv_key)
                    if checked:
                        entry: dict[str, object] = {
                            "document_id": str(ver.document_id),
                            "document_version_id": str(ver.id),
                        }
                        if entry not in selected_entries:
                            selected_entries.append(entry)
                    else:
                        selected_entries = [
                            e for e in selected_entries if e["document_version_id"] != str(ver.id)
                        ]

        st.session_state[f"_wo_dv_selected_{wo.id}"] = selected_entries

    col_save, col_submit = st.columns(2)
    with col_save:
        do_save = st.button("💾 保存当前阶段", key=f"dp_save_{wo.id}", use_container_width=True)
    with col_submit:
        do_submit = st.button(
            "🚀 提交并开始 AI 评审",
            key=f"dp_submit_{wo.id}",
            use_container_width=True,
            type="primary",
        )

    if do_save:
        _handle_save_document_preparation(api, wo)
    if do_submit:
        _handle_submit_ai_review(api, wo)


# ═══════════════════════════════════════════════
# 阶段一：文档准备（只读）
# ═══════════════════════════════════════════════


def _render_document_preparation_readonly(api: ReqPilotApiClient, wo: WorkOrderInfo) -> None:
    """已完成阶段的只读展示——显示所有关键字段内容。"""
    st.markdown(f"**工作单名称**：{wo.name}")
    st.markdown("**原始需求**：")
    st.text(wo.original_requirement)
    if wo.user_business_version:
        st.markdown(f"**用户业务版本**：{wo.user_business_version}")
    if wo.background:
        st.markdown("**需求背景**：")
        st.text(wo.background)
    if wo.ai_review_goal:
        st.markdown("**AI 评审目标**：")
        st.text(wo.ai_review_goal)

    # 关联文档
    st.markdown("**关联文档**：")
    try:
        linked = api.get_work_order_document_versions(UUID(str(wo.project_id)), UUID(str(wo.id)))
    except Exception:
        linked = []
    if linked:
        for lv in linked:
            fn = lv.get("filename") or "未命名"
            vn = lv.get("version_number", "?")
            st.caption(f"📄 {fn} / v{vn}")
    else:
        st.caption("无关联文档")


# ═══════════════════════════════════════════════
# 阶段二：AI 需求评审（可编辑）
# ═══════════════════════════════════════════════


def _render_ai_review(api: ReqPilotApiClient, wo: WorkOrderInfo) -> None:
    pid = UUID(str(wo.project_id))
    wid = UUID(str(wo.id))

    # 加载 AI 评审列表
    try:
        reviews = api.list_ai_reviews(pid, wid)
    except Exception:
        st.warning("加载 AI 评审列表失败。")
        reviews = []

    if not reviews:
        st.info("暂无 AI 评审记录。请返回文档准备阶段提交评审。")
        return

    # 当前有效 ReviewRun
    current_review = None
    for r in reviews:
        if r.is_current:
            current_review = r
            break

    if current_review is None:
        current_review = reviews[0]

    # 排队中 / 运行中
    if current_review.status in ("pending", "running"):
        st.info(f"⏳ AI 评审{_status_label(current_review.status)}，请稍后刷新页面查看结果。")
        if st.button("🔄 刷新状态", key=f"refresh_wo_{wo.id}"):
            st.rerun()
        other_reviews = [r for r in reviews if r.review_run_id != current_review.review_run_id]
        if other_reviews:
            with st.expander(f"📜 历史 AI 评审（{len(other_reviews)} 次）", expanded=False):
                for r in other_reviews:
                    _render_review_card(r, is_current=False)
        return

    # ═══ 模拟 AI 评审标识 ═══
    st.markdown(
        f"<div style='background-color:#FFFAEB;border-left:3px solid {STATUS_PENDING};"
        f"padding:8px 14px;border-radius:6px;margin:8px 0;font-size:13px;color:#B54708;'>"
        f"⚠️ <strong>模拟 AI 评审结果</strong>——当前使用 fake worker 生成，非真实模型输出</div>",
        unsafe_allow_html=True,
    )

    # 当前 ReviewRun 状态
    st.markdown("#### 当前 AI 评审")
    _render_review_card(current_review, is_current=True)

    # 加载详情
    try:
        detail = api.get_ai_review_detail(pid, wid, current_review.review_run_id)
    except Exception:
        st.warning("加载 AI 评审详情失败。")
        detail = None

    if detail:
        st.markdown(f"#### AI 需求候选（共 {len(detail.requirements)} 条）")

        for i, req in enumerate(detail.requirements):
            _render_requirement_card(api, wo, detail, req, i)

    # 文档快照
    if detail and detail.source_document_versions:
        with st.expander("📎 关联文档快照", expanded=False):
            for sv in detail.source_document_versions:
                dv = sv if isinstance(sv, dict) else {}
                st.caption(
                    f"Document: {str(dv.get('document_id', ''))[:8]}..."
                    f" / Version: {str(dv.get('document_version_id', ''))[:8]}..."
                    f" / {dv.get('filename', '无文件名')}"
                )

    # 历史 ReviewRun
    other_reviews = [r for r in reviews if not r.is_current]
    if other_reviews:
        with st.expander(f"📜 历史 AI 评审（{len(other_reviews)} 次）", expanded=False):
            for r in other_reviews:
                _render_review_card(r, is_current=False)
                if st.button(
                    "设为当前有效 →",
                    key=f"select_rr_{wo.id}_{r.review_run_id}",
                ):
                    try:
                        api.select_review_run(pid, wid, r.review_run_id)
                        st.success("已切换当前有效 ReviewRun")
                        st.rerun()
                    except Exception as e:
                        st.error(f"切换失败：{e}")

    # 操作按钮
    st.divider()
    col_new, col_save, col_submit = st.columns(3)
    with col_new:
        if st.button(
            "🔄 重新运行 AI 评审",
            key=f"rerun_ai_{wo.id}",
            use_container_width=True,
            help="使用当前文档重新运行 AI 评审",
        ):
            _handle_submit_ai_review(api, wo)
    with col_save:
        if st.button("💾 保存当前阶段", key=f"ai_save_{wo.id}", use_container_width=True):
            st.success("✅ AI 评审结果已保存")
    with col_submit:
        if st.button(
            "✅ 提交人工审核",
            key=f"ai_submit_{wo.id}",
            type="primary",
            use_container_width=True,
        ):
            _handle_submit_human_review(api, wo)


# ═══════════════════════════════════════════════
# 阶段二：AI 需求评审（只读）
# ═══════════════════════════════════════════════


def _render_ai_review_readonly(api: ReqPilotApiClient, wo: WorkOrderInfo) -> None:
    """已完成 AI 评审阶段的只读展示。"""
    pid = UUID(str(wo.project_id))
    wid = UUID(str(wo.id))

    try:
        reviews = api.list_ai_reviews(pid, wid)
    except Exception:
        st.caption("无法加载 AI 评审记录。")
        return

    current_review = None
    for r in reviews:
        if r.is_current:
            current_review = r
            break

    if current_review is None and reviews:
        current_review = reviews[0]

    if current_review is None:
        st.caption("无 AI 评审记录。")
        return

    _render_review_card(current_review, is_current=True)

    try:
        detail = api.get_ai_review_detail(pid, wid, current_review.review_run_id)
    except Exception:
        st.caption("无法加载 AI 评审详情。")
        return

    if detail:
        st.caption(f"共 {len(detail.requirements)} 条需求候选（只读）")
        for i, req in enumerate(detail.requirements):
            _render_requirement_card_readonly(req, i)


# ═══════════════════════════════════════════════
# AI 结果卡片（可编辑）
# ═══════════════════════════════════════════════


def _render_requirement_card(
    api: ReqPilotApiClient,
    wo: WorkOrderInfo,
    detail: AIReviewDetail,
    req: dict[str, object],
    idx: int,
) -> None:
    req_id = str(req.get("requirement_id", ""))
    rtype = str(req.get("requirement_type", "functional"))
    risk = str(req.get("risk_level", "medium"))
    confidence = req.get("confidence")

    # 类型展示名
    type_labels = {
        "functional": "功能需求",
        "business_rule": "业务规则",
        "permission": "权限",
        "non_functional": "非功能需求",
        "data": "数据需求",
        "integration": "集成需求",
    }
    type_label = type_labels.get(rtype, rtype)

    # 风险 Badge 颜色
    risk_colors = {
        "low": (STATUS_SUCCESS, "#ECFDF3"),
        "medium": (STATUS_PENDING, "#FFFAEB"),
        "high": (STATUS_FAILED, "#FEF3F2"),
        "critical": (STATUS_FAILED, "#FEF3F2"),
    }
    r_color, r_bg = risk_colors.get(risk, (HINT_TEXT, "#F9FAFB"))

    # 编辑模式
    edit_key = f"_wo_ai_edit_{wo.id}_{req_id}"
    is_editing = st.session_state.get(edit_key, False)

    if is_editing:
        _render_requirement_editor(api, wo, detail, req, req_id, edit_key)
        return

    # ── 单层卡片 ──
    with st.container(border=True):
        # 标题行 + Badge + 编辑按钮
        col_h, col_badges, col_btn = st.columns([6, 3, 1])
        with col_h:
            st.markdown(
                f"<span style='font-weight:600;font-size:15px;color:{TITLE_COLOR};'>"
                f"{req.get('title', '未命名')}</span>",
                unsafe_allow_html=True,
            )
        with col_badges:
            # 类型 Badge
            badge_html = (
                f"<span style='display:inline-block;background:#F4EBFF;color:{BRAND_PURPLE};"
                f"padding:1px 8px;border-radius:10px;font-size:11px;font-weight:500;"
                f"margin-right:6px;'>[{type_label}]</span>"
            )
            # 风险 Badge
            badge_html += (
                f"<span style='display:inline-block;background:{r_bg};color:{r_color};"
                f"padding:1px 8px;border-radius:10px;font-size:11px;font-weight:500;"
                f"margin-right:6px;'>[{_risk_label(risk)}]</span>"
            )
            # 置信度 Badge
            if confidence is not None:
                badge_html += (
                    f"<span style='display:inline-block;background:#F0F2F5;color:{SECONDARY_TEXT};"
                    f"padding:1px 8px;border-radius:10px;font-size:11px;font-weight:500;'>"
                    f"{confidence:.0%}</span>"
                )
            st.markdown(badge_html, unsafe_allow_html=True)
        with col_btn:
            if st.button("✏️ 编辑", key=f"edit_btn_{wo.id}_{req_id}"):
                st.session_state[edit_key] = True
                st.rerun()

        # 描述
        if req.get("description"):
            desc_html = (
                f"<p style='color:{BODY_COLOR};font-size:14px;"
                f"margin:8px 0;'>{req['description']}</p>"
            )
            st.markdown(desc_html, unsafe_allow_html=True)

        # 用户角色 / 场景
        col_l, col_r = st.columns(2)
        with col_l:
            _field_row("用户角色", req.get("user_role"))
        with col_r:
            _field_row("使用场景", req.get("scenario"))

        # 预期行为
        _field_row("预期行为", req.get("expected_behavior"))

        # 业务规则
        business_rules = req.get("business_rules", [])
        if isinstance(business_rules, list) and business_rules:
            st.markdown(
                f"<span style='font-weight:600;color:{TITLE_COLOR};"
                f"font-size:13px;'>业务规则</span>",
                unsafe_allow_html=True,
            )
            for rule in business_rules:
                st.markdown(
                    f"<span style='color:{BODY_COLOR};font-size:13px;'>• {rule}</span>",
                    unsafe_allow_html=True,
                )

        # 验收标准
        acceptance_criteria = req.get("acceptance_criteria", [])
        if isinstance(acceptance_criteria, list) and acceptance_criteria:
            st.markdown(
                f"<span style='font-weight:600;color:{TITLE_COLOR};"
                f"font-size:13px;'>验收标准</span>",
                unsafe_allow_html=True,
            )
            for ac in acceptance_criteria:
                st.markdown(
                    f"<span style='color:{STATUS_SUCCESS};font-size:13px;'>✓ {ac}</span>",
                    unsafe_allow_html=True,
                )

        # ── Evidence / 来源 ──
        evidence = req.get("evidence")
        if isinstance(evidence, list) and evidence:
            st.markdown(
                f"<p style='color:{HINT_TEXT};font-size:11px;margin:12px 0 4px 0;'>来源</p>",
                unsafe_allow_html=True,
            )
            for ev in evidence:
                ev_dict = ev if isinstance(ev, dict) else {}
                ref = ev_dict.get("reference", "")
                snippet = ev_dict.get("text_snippet", "")
                if snippet:
                    st.caption(f"📎 {snippet}")
                elif ref:
                    st.caption(f"📎 来源文档：{ref}")
        else:
            st.markdown(
                f"<p style='color:{HINT_TEXT};font-size:11px;margin:12px 0 4px 0;'>"
                f"📎 来源：工作单原始需求</p>",
                unsafe_allow_html=True,
            )


def _field_row(label: str, value: object) -> None:
    if value:
        st.markdown(
            f"<span style='font-weight:600;color:{TITLE_COLOR};font-size:13px;'>{label}</span>",
            unsafe_allow_html=True,
        )
        st.markdown(
            f"<p style='color:{BODY_COLOR};font-size:13px;margin:0 0 4px 0;'>{value}</p>",
            unsafe_allow_html=True,
        )


def _risk_label(risk: str) -> str:
    labels = {"low": "低风险", "medium": "中风险", "high": "高风险", "critical": "严重风险"}
    return labels.get(risk, risk)


# ═══════════════════════════════════════════════
# AI 结果卡片（只读，已完成阶段展示用）
# ═══════════════════════════════════════════════


def _render_requirement_card_readonly(req: dict[str, object], idx: int) -> None:
    rtype = str(req.get("requirement_type", "functional"))
    risk = str(req.get("risk_level", "medium"))
    confidence = req.get("confidence")

    type_labels = {
        "functional": "功能需求",
        "business_rule": "业务规则",
        "permission": "权限",
        "non_functional": "非功能需求",
        "data": "数据需求",
        "integration": "集成需求",
    }
    type_label = type_labels.get(rtype, rtype)

    with st.container(border=True):
        st.markdown(
            f"<span style='font-weight:600;font-size:15px;color:{TITLE_COLOR};'>"
            f"{req.get('title', '未命名')}</span>",
            unsafe_allow_html=True,
        )
        badge_html = (
            f"<span style='display:inline-block;background:#F4EBFF;color:{BRAND_PURPLE};"
            f"padding:1px 8px;border-radius:10px;font-size:11px;font-weight:500;"
            f"margin-right:6px;'>[{type_label}]</span>"
            f"<span style='display:inline-block;background:#F0F2F5;color:{SECONDARY_TEXT};"
            f"padding:1px 8px;border-radius:10px;font-size:11px;font-weight:500;"
            f"margin-right:6px;'>[{_risk_label(risk)}]</span>"
        )
        if confidence is not None:
            badge_html += (
                f"<span style='display:inline-block;background:#F0F2F5;color:{SECONDARY_TEXT};"
                f"padding:1px 8px;border-radius:10px;font-size:11px;font-weight:500;'>"
                f"{confidence:.0%}</span>"
            )
        st.markdown(badge_html, unsafe_allow_html=True)

        if req.get("description"):
            desc_html_readonly = (
                f"<p style='color:{BODY_COLOR};font-size:14px;"
                f"margin:8px 0;'>{req['description']}</p>"
            )
            st.markdown(desc_html_readonly, unsafe_allow_html=True)

        _field_row("用户角色", req.get("user_role"))
        _field_row("使用场景", req.get("scenario"))
        _field_row("预期行为", req.get("expected_behavior"))

        business_rules = req.get("business_rules", [])
        if isinstance(business_rules, list) and business_rules:
            st.markdown(
                f"<span style='font-weight:600;color:{TITLE_COLOR};"
                f"font-size:13px;'>业务规则</span>",
                unsafe_allow_html=True,
            )
            for rule in business_rules:
                st.markdown(
                    f"<span style='color:{BODY_COLOR};font-size:13px;'>• {rule}</span>",
                    unsafe_allow_html=True,
                )

        acceptance_criteria = req.get("acceptance_criteria", [])
        if isinstance(acceptance_criteria, list) and acceptance_criteria:
            st.markdown(
                f"<span style='font-weight:600;color:{TITLE_COLOR};"
                f"font-size:13px;'>验收标准</span>",
                unsafe_allow_html=True,
            )
            for ac in acceptance_criteria:
                st.markdown(
                    f"<span style='color:{STATUS_SUCCESS};font-size:13px;'>✓ {ac}</span>",
                    unsafe_allow_html=True,
                )

        evidence = req.get("evidence")
        if isinstance(evidence, list) and evidence:
            for ev in evidence:
                ev_dict = ev if isinstance(ev, dict) else {}
                snippet = ev_dict.get("text_snippet", "")
                ref = ev_dict.get("reference", "")
                if snippet:
                    st.caption(f"📎 {snippet}")
                elif ref:
                    st.caption(f"📎 来源文档：{ref}")
        else:
            st.caption("📎 来源：工作单原始需求")


# ═══════════════════════════════════════════════
# Review Card（小型状态卡片）
# ═══════════════════════════════════════════════


def _render_review_card(r: AIReviewInfo, is_current: bool) -> None:
    status_emoji = {
        "pending": "⏳",
        "running": "🔄",
        "awaiting_review": "⏸️",
        "completed": "✅",
        "failed": "❌",
    }
    emoji = status_emoji.get(r.status, "❓")
    current_badge = " **[当前有效]**" if is_current else ""
    st.markdown(
        f"{emoji} ReviewRun `{str(r.review_run_id)[:8]}...` — "
        f"状态: **{r.status}**{current_badge}  \n"
        f"创建: {_fmt_ts(r.created_at)} | "
        f"完成: {_fmt_ts(r.completed_at) if r.completed_at else '—'} | "
        f"需求数: {r.requirements_count}"
    )


# ═══════════════════════════════════════════════
# 需求编辑器
# ═══════════════════════════════════════════════


def _render_requirement_editor(
    api: ReqPilotApiClient,
    wo: WorkOrderInfo,
    detail: AIReviewDetail,
    req: dict[str, object],
    req_id: str,
    edit_key: str,
) -> None:
    with st.container(border=True):
        st.markdown(
            f"<span style='font-weight:600;color:{BRAND_PURPLE};font-size:14px;'>✏️ 编辑中</span>",
            unsafe_allow_html=True,
        )
        new_title = st.text_input(
            "标题", value=str(req.get("title", "")), key=f"et_{wo.id}_{req_id}"
        )
        new_desc = st.text_area(
            "描述", value=str(req.get("description", "")), key=f"ed_{wo.id}_{req_id}"
        )
        new_type = st.selectbox(
            "类型",
            options=[
                "functional",
                "business_rule",
                "permission",
                "non_functional",
                "data",
                "integration",
            ],
            index=_type_index(str(req.get("requirement_type", "functional"))),
            key=f"ety_{wo.id}_{req_id}",
        )
        new_risk = st.selectbox(
            "风险等级",
            options=["low", "medium", "high", "critical"],
            index=_risk_index(str(req.get("risk_level", "medium"))),
            key=f"erk_{wo.id}_{req_id}",
        )

        col_save, col_cancel = st.columns(2)
        with col_save:
            if st.button("💾 保存修改", key=f"save_edit_{wo.id}_{req_id}"):
                _save_requirement_edit(
                    api,
                    wo,
                    detail,
                    req_id,
                    {
                        "requirement_id": req_id,
                        "title": new_title,
                        "description": new_desc,
                        "requirement_type": new_type,
                        "risk_level": new_risk,
                        "user_role": req.get("user_role"),
                        "scenario": req.get("scenario"),
                        "expected_behavior": req.get("expected_behavior"),
                        "business_rules": req.get("business_rules", []),
                        "acceptance_criteria": req.get("acceptance_criteria", []),
                        "confidence": req.get("confidence"),
                        "status": req.get("status", "draft"),
                    },
                )
                st.session_state[edit_key] = False
                st.rerun()
        with col_cancel:
            if st.button("取消", key=f"cancel_edit_{wo.id}_{req_id}"):
                st.session_state[edit_key] = False
                st.rerun()


def _type_index(t: str) -> int:
    types = ["functional", "business_rule", "permission", "non_functional", "data", "integration"]
    try:
        return types.index(t)
    except ValueError:
        return 0


def _risk_index(r: str) -> int:
    risks = ["low", "medium", "high", "critical"]
    try:
        return risks.index(r)
    except ValueError:
        return 1


# ═══════════════════════════════════════════════
# Action 函数
# ═══════════════════════════════════════════════


def _handle_save_document_preparation(api: ReqPilotApiClient, wo: WorkOrderInfo) -> None:
    edit = _get_edit_state(str(wo.id))
    selected = st.session_state.get(f"_wo_dv_selected_{wo.id}", [])

    try:
        updated = api.save_document_preparation(
            UUID(str(wo.project_id)),
            UUID(str(wo.id)),
            name=edit.get("name"),
            original_requirement=edit.get("original_requirement"),
            user_business_version=edit.get("user_business_version") or None,
            background=edit.get("background") or None,
            ai_review_goal=edit.get("ai_review_goal") or None,
            document_versions=selected if selected else None,
        )
        st.success("✅ 已保存")
        st.session_state["_wo_detail_target"] = str(updated.id)
        st.rerun()
    except Exception as e:
        st.error(f"保存失败：{e}")


def _handle_submit_ai_review(api: ReqPilotApiClient, wo: WorkOrderInfo) -> None:
    edit = _get_edit_state(str(wo.id))
    selected = st.session_state.get(f"_wo_dv_selected_{wo.id}", [])

    try:
        api.save_document_preparation(
            UUID(str(wo.project_id)),
            UUID(str(wo.id)),
            name=edit.get("name"),
            original_requirement=edit.get("original_requirement"),
            user_business_version=edit.get("user_business_version") or None,
            background=edit.get("background") or None,
            ai_review_goal=edit.get("ai_review_goal") or None,
            document_versions=selected if selected else None,
        )
    except Exception as e:
        st.error(f"提交前保存失败：{e}")
        return

    try:
        result = api.start_ai_review(UUID(str(wo.project_id)), UUID(str(wo.id)))
        st.success(
            f"✅ AI 评审已入队！\n"
            f"ReviewRun: {str(result.review_run_id)[:8]}...\n"
            f"状态: {result.review_run_status}\n"
            f"Worker 将异步执行评审，请稍后刷新页面查看结果。"
        )
        st.session_state["_wo_detail_target"] = str(wo.id)
        st.rerun()
    except Exception as e:
        st.error(f"启动 AI 评审失败：{e}")


def _handle_submit_human_review(api: ReqPilotApiClient, wo: WorkOrderInfo) -> None:
    try:
        updated = api.submit_for_human_review(UUID(str(wo.project_id)), UUID(str(wo.id)))
        st.success("✅ 已提交人工审核！")
        st.session_state["_wo_detail_target"] = str(updated.id)
        st.rerun()
    except Exception as e:
        st.error(f"提交人工审核失败：{e}")


def _save_requirement_edit(
    api: ReqPilotApiClient,
    wo: WorkOrderInfo,
    detail: AIReviewDetail,
    req_id: str,
    updated: dict[str, object],
) -> None:
    all_reqs: list[dict[str, object]] = []
    for r in detail.requirements:
        r_dict = dict(r)
        if str(r_dict.get("requirement_id")) == req_id:
            all_reqs.append(updated)
        else:
            all_reqs.append(r_dict)

    try:
        api.update_ai_results(
            UUID(str(wo.project_id)),
            UUID(str(wo.id)),
            detail.review_run_id,
            all_reqs,
        )
        st.success("✅ 修改已保存")
    except Exception as e:
        st.error(f"保存失败：{e}")


def _parse_status_cn(status: str) -> str:
    labels = {
        "pending": "待解析",
        "parsing": "解析中",
        "ready": "就绪",
        "failed": "失败",
        "needs_ocr": "需 OCR",
        "not_indexed": "未索引",
        "indexing": "索引中",
    }
    return labels.get(status, status)


# ═══════════════════════════════════════════════
# 阶段三：人工审核（占位——10A-3 实现）
# ═══════════════════════════════════════════════


def _render_human_review_placeholder() -> None:
    st.info(
        "当前处于人工审核阶段。"
        "人工审核的四种决策（确认、修改后确认、待澄清、驳回）将在 Phase 10A-3 实现。"
    )
    st.caption("提交人工审核后，文档准备和 AI 评审阶段已锁定。所有 AI 结果将逐条进入人工审核。")


if __name__ == "__main__":
    run()
