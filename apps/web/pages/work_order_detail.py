"""工作单详情——Phase 10A-2 文档准备 + AI 评审阶段。"""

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
from apps.web.theme import TITLE_COLOR

_API_CLIENT_KEY = "_reqpilot_api_client"
_CURRENT_PROJECT_ID_KEY = "current_project_id"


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
    labels = {
        "document_preparation": "① 文档准备",
        "ai_review": "② AI 需求评审",
        "human_review": "③ 人工审核",
        "requirement_registration": "④ 需求登记",
    }
    return labels.get(phase, phase)


def _phase_order() -> list[str]:
    return [
        "document_preparation",
        "ai_review",
        "human_review",
        "requirement_registration",
    ]


def _status_label(status: str) -> str:
    labels = {
        "draft": "草稿",
        "ai_review_queued": "AI 评审排队中",
        "ai_review_running": "AI 评审执行中",
        "ai_review_pending_confirmation": "AI 评审结果待确认",
        "awaiting_human_review": "待人工审核",
        "human_review_in_progress": "人工审核中",
        "registration_in_progress": "需求登记中",
        "registration_failed": "需求登记失败",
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


# ── Session helpers ──


def _ensure_edit_state(wo: WorkOrderInfo) -> None:
    """确保 session_state 中有当前工作单的编辑状态。"""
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
    return st.session_state.get(f"_wo_edit_{wo_id}", {})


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

    # 获取目标 work_order_id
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

    # 加载工作单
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

    # 确保编辑状态
    _ensure_edit_state(wo)

    # 标题与元数据
    st.markdown(
        f"<span style='font-size:22px;font-weight:700;color:{TITLE_COLOR};'>{wo.name}</span>",
        unsafe_allow_html=True,
    )

    col_a, col_b, col_c, col_d, col_e = st.columns(5)
    with col_a:
        st.metric("工作流版本", f"V{wo.workflow_version}")
    with col_b:
        st.metric("用户业务版本", wo.user_business_version or "未提供")
    with col_c:
        st.caption("当前阶段")
        st.markdown(f"**{_phase_label(wo.phase)}**")
    with col_d:
        st.caption("状态")
        st.markdown(f"**{_status_label(wo.status)}**")
    with col_e:
        st.metric("创建时间", _fmt_ts(wo.created_at))

    st.divider()

    # 阶段
    current_phase = wo.phase
    phases = _phase_order()
    current_idx = phases.index(current_phase) if current_phase in phases else 0

    # Phase 3-4 需要 current_review_run_id 来检查状态
    _ = wo.current_review_run_id is not None  # noqa: F841

    for idx, phase_value in enumerate(phases):
        is_current = phase_value == current_phase
        is_unlocked = idx <= current_idx
        phase_title = _phase_label(phase_value)

        if is_current:
            expander_label = f"🟢 **{phase_title}** ← 当前阶段"
            expanded = True
        elif is_unlocked:
            expander_label = f"✅ **{phase_title}**（已完成）"
            expanded = False
        else:
            expander_label = f"🔒 **{phase_title}**（等待解锁）"
            expanded = False

        with st.expander(expander_label, expanded=expanded):
            if phase_value == "document_preparation" and is_current:
                _render_document_preparation(api, wo)
            elif phase_value == "ai_review" and is_current:
                _render_ai_review(api, wo)
            elif phase_value == "ai_review" and is_unlocked:
                st.caption("AI 需求评审阶段已完成，已锁定。")
            elif phase_value == "human_review" and is_current:
                _render_human_review_placeholder()
            elif phase_value == "human_review" and is_unlocked:
                st.caption("人工审核已完成。")
            elif phase_value == "requirement_registration" and is_current:
                st.caption("需求登记阶段。（10A-3 实现）")
            elif phase_value == "requirement_registration" and is_unlocked:
                st.caption("需求登记已完成。")
            elif not is_unlocked:
                st.caption(_unlock_hint(phase_value))

    st.divider()
    col1, _ = st.columns([1, 3])
    with col1:
        if st.button("← 返回工作单列表", type="secondary", use_container_width=True):
            st.switch_page("pages/work_order_list.py")


def _unlock_hint(phase: str) -> str:
    hints = {
        "ai_review": "请先完成文档准备并提交 AI 评审。",
        "human_review": "请先完成 AI 评审并提交人工审核。",
        "requirement_registration": "请先完成人工审核。",
    }
    return hints.get(phase, "等待前一阶段完成。")


# ═══════════════════════════════════════════════════
# 阶段一：文档准备
# ═══════════════════════════════════════════════════


def _render_document_preparation(api: ReqPilotApiClient, wo: WorkOrderInfo) -> None:
    pid = wo.project_id
    edit = _get_edit_state(str(wo.id))

    # 编辑字段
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

    # 更新编辑状态
    st.session_state[f"_wo_edit_{wo.id}"] = {
        "name": new_name,
        "original_requirement": new_orig,
        "user_business_version": new_ubv,
        "background": new_bg,
        "ai_review_goal": new_goal,
    }

    # 关联文档版本
    st.markdown("#### 关联文档")

    # 列出项目中的文档和版本
    try:
        documents = api.list_documents(UUID(str(pid)))
    except Exception:
        documents = []

    if not documents:
        st.info("当前项目暂无文档。请先在文档管理页面上传文档。")
    else:
        # 获取当前已关联的文档版本
        try:
            current_linked = api.get_work_order_document_versions(UUID(str(pid)), UUID(str(wo.id)))
        except Exception:
            current_linked = []

        linked_ids = {v["document_version_id"] for v in current_linked}
        selected_entries: list[dict[str, str]] = list(current_linked)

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
                        entry = {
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

    # 操作按钮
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
    # 先保存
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

    # 提交 AI 评审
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


# ═══════════════════════════════════════════════════
# 阶段二：AI 需求评审
# ═══════════════════════════════════════════════════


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

    # 显示当前 ReviewRun 状态
    st.markdown("#### 当前 AI 评审")
    _render_review_card(current_review, is_current=True)

    # 排队中 / 运行中：显示等待状态
    if current_review.status in ("pending", "running"):
        st.info(f"⏳ AI 评审{_status_label(current_review.status)}，请稍后刷新页面查看结果。")
        if st.button("🔄 刷新状态", key=f"refresh_wo_{wo.id}"):
            st.rerun()
        # Still show historical reviews if any
        other_reviews = [r for r in reviews if r.review_run_id != current_review.review_run_id]
        if other_reviews:
            with st.expander(f"📜 历史 AI 评审（{len(other_reviews)} 次）", expanded=False):
                for r in other_reviews:
                    _render_review_card(r, is_current=False)
        return

    # 显示 AI 结果
    try:
        detail = api.get_ai_review_detail(pid, wid, current_review.review_run_id)
    except Exception:
        st.warning("加载 AI 评审详情失败。")
        detail = None

    if detail:
        st.markdown(f"#### AI 需求候选（共 {len(detail.requirements)} 条）")

        # 显示每条需求
        for i, req in enumerate(detail.requirements):
            req_id = str(req.get("requirement_id", ""))
            with st.expander(
                f"{req.get('requirement_type', '')}: {req.get('title', '未命名')}",
                expanded=(i < 3),
            ):
                # 编辑模式
                edit_key = f"_wo_ai_edit_{wo.id}_{req_id}"

                if st.button("✏️ 编辑", key=f"edit_btn_{wo.id}_{req_id}"):
                    st.session_state[edit_key] = True

                is_editing = st.session_state.get(edit_key, False)

                if is_editing:
                    _render_requirement_editor(api, wo, detail, req, req_id, edit_key)
                else:
                    _render_requirement_display(req)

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


def _render_requirement_display(req: dict[str, object]) -> None:
    """只读显示单条需求。"""
    st.markdown(f"**类型**: {req.get('requirement_type', '')}")
    if req.get("description"):
        st.caption(f"描述: {req['description']}")
    if req.get("user_role"):
        st.caption(f"用户角色: {req['user_role']}")
    if req.get("scenario"):
        st.caption(f"场景: {req['scenario']}")
    if req.get("expected_behavior"):
        st.caption(f"预期行为: {req['expected_behavior']}")

    business_rules = req.get("business_rules", [])
    if isinstance(business_rules, list) and business_rules:
        st.caption("**业务规则**:")
        for rule in business_rules:
            st.caption(f"  • {rule}")

    acceptance_criteria = req.get("acceptance_criteria", [])
    if isinstance(acceptance_criteria, list) and acceptance_criteria:
        st.caption("**验收标准**:")
        for ac in acceptance_criteria:
            st.caption(f"  • {ac}")

    st.caption(f"风险等级: **{req.get('risk_level', '')}**")
    if req.get("confidence") is not None:
        st.caption(f"置信度: {req['confidence']:.0%}")

    # Evidence / 来源
    evidence = req.get("evidence")
    if isinstance(evidence, list) and evidence:
        with st.expander("📎 来源引用", expanded=False):
            for ev in evidence:
                ev_dict = ev if isinstance(ev, dict) else {}
                st.caption(
                    f"📄 Doc {str(ev_dict.get('document_version_id', ''))[:8]}..."
                    f"  |  {ev_dict.get('reference', '')}"
                )
                if ev_dict.get("text_snippet"):
                    st.caption(f"> {ev_dict['text_snippet']}")
    else:
        st.caption("📎 来源: *无文档来源，仅基于原始需求*")


def _render_requirement_editor(
    api: ReqPilotApiClient,
    wo: WorkOrderInfo,
    detail: AIReviewDetail,
    req: dict[str, object],
    req_id: str,
    edit_key: str,
) -> None:
    """编辑单条 AI 需求结果。"""
    new_title = st.text_input("标题", value=str(req.get("title", "")), key=f"et_{wo.id}_{req_id}")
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


def _save_requirement_edit(
    api: ReqPilotApiClient,
    wo: WorkOrderInfo,
    detail: AIReviewDetail,
    req_id: str,
    updated: dict[str, object],
) -> None:
    """保存单条需求编辑。"""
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


def _handle_submit_human_review(api: ReqPilotApiClient, wo: WorkOrderInfo) -> None:
    """提交人工审核。"""
    try:
        updated = api.submit_for_human_review(UUID(str(wo.project_id)), UUID(str(wo.id)))
        st.success("✅ 已提交人工审核！文档准备和 AI 评审阶段已锁定。")
        st.session_state["_wo_detail_target"] = str(updated.id)
        st.rerun()
    except Exception as e:
        st.error(f"提交人工审核失败：{e}")


# ═══════════════════════════════════════════════════
# 阶段三：人工审核（占位——10A-3 实现）
# ═══════════════════════════════════════════════════


def _render_human_review_placeholder() -> None:
    st.info(
        "当前处于人工审核阶段。"
        "人工审核的四种决策（确认、修改后确认、待澄清、驳回）将在 Phase 10A-3 实现。"
    )
    st.caption("提交人工审核后，文档准备和 AI 评审阶段已锁定。所有 AI 结果将逐条进入人工审核。")


if __name__ == "__main__":
    run()
