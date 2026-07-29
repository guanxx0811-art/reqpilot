"""Document Manager — 文档管理页面。"""

from __future__ import annotations

from typing import Any
from uuid import UUID

import streamlit as st

from apps.web.api_client import (
    ApiError,
    ConnectionError,
    DocumentInfo,
    IngestionVersionInfo,
    ReqPilotApiClient,
    UnexpectedResponse,
)
from apps.web.components.loading_states import (
    show_empty,
    show_error_safe,
    show_loading,
    show_no_selection,
    show_unexpected_error,
)
from apps.web.layout import render_project_header_card
from apps.web.pages.project_workspace import safe_parse_uuid
from apps.web.ui_components import render_page_header

_ALLOWED_EXTENSIONS = ("pdf", "docx", "pptx", "xlsx", "txt")

_API_CLIENT_KEY = "_reqpilot_api_client"
_CURRENT_PROJECT_ID_KEY = "current_project_id"
_FLASH_KEY = "_flash_message"


def _load_project_list(api: ReqPilotApiClient) -> list[object]:
    """加载项目列表，失败返回 []。"""
    try:
        return list(api.list_project_overviews())
    except (ConnectionError, UnexpectedResponse, ApiError):
        return []


def _get_client() -> ReqPilotApiClient:
    """获取或创建 API Client，对 Streamlit 模块重载做防御。"""
    result = st.session_state.get(_API_CLIENT_KEY)
    if result is None or not hasattr(result, "list_documents"):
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


def _parse_status_label(status: str) -> str:
    return {
        "pending": "⏳ 待处理",
        "parsing": "📄 解析中",
        "parsed": "📝 已解析",
        "chunked": "🧩 已分块",
        "ready": "✅ 就绪",
        "failed": "❌ 失败",
        "needs_ocr": "🔍 需 OCR",
    }.get(status, f"❓ {status}")


def _index_status_label(status: str) -> str:
    return {
        "pending": "⏳ 待索引",
        "indexing": "🔄 索引中",
        "indexed": "✅ 已索引",
        "failed": "❌ 索引失败",
    }.get(status, f"❓ {status}")


def _clear_invalid_project() -> None:
    for key in (
        "current_project_id",
        "current_document_id",
        "current_version_id",
        "upload_target_doc",
        "paste_target_doc",
        "upload_submitted",
    ):
        st.session_state.pop(key, None)


def _build_doc_options(
    documents: list[DocumentInfo],
) -> tuple[list[str], dict[str, str]]:
    """使用 UUID 作为 option，title 作为 label。

    当标题重复时，所有同名项都显示短 UUID 区分。
    """
    from collections import Counter

    title_counts: Counter[str] = Counter(d.title for d in documents)
    options: list[str] = []
    labels: dict[str, str] = {}
    for doc in documents:
        did = str(doc.id)
        title = doc.title
        if title_counts[title] > 1:
            label = f"{title} · {did[-8:]}"
        else:
            label = title
        options.append(did)
        labels[did] = label
    return options, labels


# ── 页面入口 ──


def run(client: ReqPilotApiClient | None = None) -> None:
    api = client if client is not None else _get_client()

    render_page_header("文档管理", "上传、查看和管理项目文档")

    _consume_flash()

    project_id_str = st.session_state.get(_CURRENT_PROJECT_ID_KEY)
    if not project_id_str:
        show_no_selection("请先在「项目中心」选择一个项目")
        return

    project_id = safe_parse_uuid(project_id_str)
    if project_id is None:
        _clear_invalid_project()
        st.warning("项目 ID 无效，已重置。请重新选择项目。")
        show_no_selection("请先在「项目中心」选择一个项目")
        return

    render_project_header_card(projects=_load_project_list(api))

    with show_loading("加载文档列表…"):
        try:
            documents = api.list_documents(project_id)
        except ConnectionError as e:
            show_error_safe(e.http_status, e.safe_message)
            return
        except UnexpectedResponse as e:
            show_unexpected_error(e.safe_message)
            return
        except ApiError as e:
            show_error_safe(e.http_status, e.safe_message)
            return

    with st.expander("＋ 新建文档"):
        tab_create, tab_upload, tab_paste = st.tabs(["创建空文档", "上传文件", "粘贴文本"])
        with tab_create:
            _create_document_form(api, project_id)
        with tab_upload:
            _upload_form(api, project_id, documents)
        with tab_paste:
            _paste_form(api, project_id, documents)

    st.divider()

    if not documents:
        show_empty("暂无文档，请新建、上传文件或粘贴文本")
        return

    st.subheader(f"文档列表（{len(documents)}）")

    for doc in documents:
        with st.container(border=True):
            col_main, col_btn = st.columns([9, 1])
            with col_main:
                tag = "🟢" if doc.status == "active" else "📦"
                st.markdown(f"{tag} **{doc.title}**")
                if doc.description:
                    st.caption(doc.description)
                st.caption(f"创建于 {doc.created_at[:10]}")
            with col_btn:
                if st.button("版本", key=f"view_ver_{doc.id}"):
                    new_val = (
                        str(doc.id)
                        if st.session_state.get("current_document_id") != str(doc.id)
                        else None
                    )
                    st.session_state["current_document_id"] = new_val
                    st.rerun()

            selected = st.session_state.get("current_document_id")
            if selected and selected == str(doc.id):
                _show_versions(api, project_id, doc.id, doc.title)


# ── 表单 ──


def _create_document_form(api: ReqPilotApiClient, project_id: UUID) -> None:
    with st.form("create_document_form", clear_on_submit=True):
        title = st.text_input("文档标题", placeholder="输入文档标题")
        desc = st.text_area("文档描述（可选）", placeholder="输入文档描述")
        submitted = st.form_submit_button("创建文档")
        if submitted:
            title_val = title.strip()
            if not title_val:
                st.error("请填写文档标题")
                st.stop()
            with show_loading("创建文档中…"):
                try:
                    new_doc = perform_create_document(
                        api, project_id, title_val, desc.strip() or None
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
            _flash(f"文档「{new_doc.title}」创建成功")
            st.rerun()


def _upload_form(
    api: ReqPilotApiClient,
    project_id: UUID,
    documents: list[DocumentInfo],
) -> None:
    if not documents:
        st.info("请先创建至少一个文档，然后将文件作为该文档的新版本上传。")
        return

    options, labels = _build_doc_options(documents)
    selected_did = st.selectbox(
        "选择目标文档",
        options=options,
        format_func=lambda d: labels.get(d, d),
        key="upload_target_doc",
    )
    selected_doc_id = safe_parse_uuid(selected_did) if selected_did else None

    uploaded = st.file_uploader("选择文件", type=list(_ALLOWED_EXTENSIONS), key="doc_uploader")
    if uploaded is not None and selected_doc_id:
        st.caption(f"文件：{uploaded.name}（{len(uploaded.getvalue())} 字节）")
        submit_disabled = bool(st.session_state.get("upload_submitted", False))
        if st.button("上传并解析", key="upload_btn", disabled=submit_disabled):
            _process_upload_submission(
                api,
                project_id,
                selected_doc_id,
                uploaded.name,
                uploaded.getvalue(),
                rerun=st.rerun,
            )


def _process_upload_submission(
    api: ReqPilotApiClient,
    project_id: UUID,
    document_id: UUID,
    filename: str,
    data: bytes,
    *,
    rerun: Any | None = None,
) -> bool:
    """Production 上传提交编排。rerun 仅在生产成功时调用；测试注入 Mock。"""
    if rerun is None:
        rerun = st.rerun
    st.session_state["upload_submitted"] = True
    success = False
    try:
        with show_loading("上传并解析中…"):
            result = perform_upload_version(api, project_id, document_id, filename, data)
        _flash(
            f"上传成功（版本 {result.version_number}），"
            f"解析状态：{_parse_status_label(result.parse_status)}，"
            f"索引状态：{_index_status_label(result.index_status)}"
            "（来自本次上传响应）"
        )
        success = True
    except ConnectionError as e:
        show_error_safe(e.http_status, e.safe_message)
    except UnexpectedResponse as e:
        show_unexpected_error(e.safe_message)
    except ApiError as e:
        show_error_safe(e.http_status, e.safe_message)
    finally:
        st.session_state["upload_submitted"] = False
    if success:
        rerun()
    return success


def _paste_form(
    api: ReqPilotApiClient,
    project_id: UUID,
    documents: list[DocumentInfo],
) -> None:
    if not documents:
        st.info("请先创建至少一个文档，然后将文本作为该文档的新版本提交。")
        return

    options, labels = _build_doc_options(documents)
    selected_did = st.selectbox(
        "选择目标文档",
        options=options,
        format_func=lambda d: labels.get(d, d),
        key="paste_target_doc",
    )
    selected_doc_id = safe_parse_uuid(selected_did) if selected_did else None

    with st.form("paste_text_form", clear_on_submit=True):
        pasted_text = st.text_area("粘贴文本内容", placeholder="在此粘贴文档文本…", height=200)
        submitted = st.form_submit_button("提交文本")
        if submitted:
            if not pasted_text.strip():
                st.error("请填写文本内容")
                st.stop()
            if not selected_doc_id:
                st.error("请先选择目标文档")
                st.stop()
            _process_paste_submission(
                api,
                project_id,
                selected_doc_id,
                pasted_text,
                rerun=st.rerun,
            )


def _process_paste_submission(
    api: ReqPilotApiClient,
    project_id: UUID,
    document_id: UUID,
    text: str,
    *,
    rerun: Any | None = None,
) -> bool:
    """Production 粘贴提交编排。rerun 仅在生产成功时调用；测试注入 Mock。"""
    if rerun is None:
        rerun = st.rerun
    success = False
    try:
        with show_loading("提交文本中…"):
            result = perform_paste_version(api, project_id, document_id, text)
        _flash(
            f"文本提交成功（版本 {result.version_number}），"
            f"解析状态：{_parse_status_label(result.parse_status)}，"
            f"索引状态：{_index_status_label(result.index_status)}"
            "（来自本次提交响应）"
        )
        success = True
    except ConnectionError as e:
        show_error_safe(e.http_status, e.safe_message)
    except UnexpectedResponse as e:
        show_unexpected_error(e.safe_message)
    except ApiError as e:
        show_error_safe(e.http_status, e.safe_message)
    finally:
        pass
    if success:
        rerun()
    return success


def _show_versions(
    api: ReqPilotApiClient,
    project_id: UUID,
    document_id: UUID,
    doc_title: str,
) -> None:
    st.divider()
    st.caption(f"「{doc_title}」的版本")

    with show_loading("加载版本列表…"):
        try:
            versions = api.list_versions(project_id, document_id)
        except ConnectionError as e:
            show_error_safe(e.http_status, e.safe_message)
            return
        except UnexpectedResponse as e:
            show_unexpected_error(e.safe_message)
            return
        except ApiError as e:
            show_error_safe(e.http_status, e.safe_message)
            return

    if not versions:
        show_empty("暂无版本")
        return

    for ver in versions:
        with st.container(border=True):
            ci, cs = st.columns([7, 3])
            with ci:
                fn = ver.filename or "—"
                st.caption(f"v{ver.version_number} — {fn}")
                st.caption(f"类型：{ver.document_type}　|　来源：{ver.source_kind}")
            with cs:
                st.caption(f"解析：{_parse_status_label(ver.parse_status)}")
                st.caption("索引状态请在上传成功后即时查看，版本列表不提供索引状态")


# ── 可测试 action 函数 ──


def perform_create_document(
    api: ReqPilotApiClient, project_id: UUID, title: str, description: str | None
) -> DocumentInfo:
    """调用 API 创建 Document，异常原样传播。"""
    return api.create_document(project_id, title, description)


def perform_upload_version(
    api: ReqPilotApiClient, project_id: UUID, document_id: UUID, filename: str, data: bytes
) -> IngestionVersionInfo:
    """调用 API 上传版本，异常原样传播。"""
    return api.upload_version(project_id, document_id, filename, data)


def perform_paste_version(
    api: ReqPilotApiClient, project_id: UUID, document_id: UUID, text: str
) -> IngestionVersionInfo:
    """调用 API 粘贴文本版本，异常原样传播。"""
    return api.paste_version(project_id, document_id, text)


if __name__ == "__main__":
    run()
