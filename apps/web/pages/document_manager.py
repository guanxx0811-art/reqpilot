"""Document Manager — 文档管理页面。

在当前 Project 范围内管理文档：列表、创建、上传文件、粘贴文本、查看版本和索引状态。
只使用已确认存在的 Document API，不在 UI 中伪造后端能力。
"""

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
    show_connection_error,
    show_empty,
    show_error_safe,
    show_no_selection,
    show_unexpected_error,
)

_ALLOWED_EXTENSIONS = ("pdf", "docx", "pptx", "xlsx", "txt")
_DOCUMENT_TYPES = {
    ".pdf": "pdf",
    ".docx": "docx",
    ".pptx": "pptx",
    ".xlsx": "xlsx",
    ".txt": "txt",
}

_API_CLIENT_KEY = "_reqpilot_api_client"
_CURRENT_PROJECT_ID_KEY = "current_project_id"


def _get_client() -> ReqPilotApiClient:
    if _API_CLIENT_KEY not in st.session_state:
        st.session_state[_API_CLIENT_KEY] = ReqPilotApiClient()
    return st.session_state[_API_CLIENT_KEY]  # type: ignore[no-any-return]


def _doc_type_from_filename(filename: str) -> str:
    dot = filename.rfind(".")
    if dot == -1:
        return "txt"
    ext = filename[dot:].lower()
    return _DOCUMENT_TYPES.get(ext, "txt")


def _parse_status_label(status: str) -> str:
    labels: dict[str, str] = {
        "pending": "⏳ 待处理",
        "parsing": "📄 解析中",
        "parsed": "📝 已解析",
        "chunked": "🧩 已分块",
        "ready": "✅ 就绪",
        "failed": "❌ 失败",
        "needs_ocr": "🔍 需 OCR",
    }
    return labels.get(status, f"❓ {status}")


def _index_status_label(status: str) -> str:
    labels: dict[str, str] = {
        "pending": "⏳ 待索引",
        "indexing": "🔄 索引中",
        "indexed": "✅ 已索引",
        "failed": "❌ 索引失败",
    }
    return labels.get(status, f"❓ {status}")


# ── 页面入口 ──


def run() -> None:
    st.header("文档管理")
    st.caption("上传、查看和管理项目文档")

    project_id_str = st.session_state.get(_CURRENT_PROJECT_ID_KEY)
    if not project_id_str:
        show_no_selection("请先在「项目工作区」中选择一个项目")
        return

    project_id = UUID(project_id_str)
    client = _get_client()

    # ── 新建文档 ──
    with st.expander("＋ 新建文档"):
        tab_create, tab_upload, tab_paste = st.tabs(["创建空文档", "上传文件", "粘贴文本"])

        with tab_create:
            title = st.text_input("文档标题", key="doc_title", placeholder="输入文档标题")
            desc = st.text_area("文档描述（可选）", key="doc_desc", placeholder="输入文档描述")
            if st.button("创建文档", key="create_doc_btn", disabled=not title.strip()):
                try:
                    new_doc = client.create_document(
                        project_id, title.strip(), desc.strip() or None
                    )
                    st.success(f"文档「{new_doc.title}」创建成功")
                    st.rerun()
                except ConnectionError:
                    show_connection_error()
                except ApiError as e:
                    show_error_safe(e.http_status, e.safe_error_code, e.safe_message)

        with tab_upload:
            uploaded = st.file_uploader(
                "选择文件",
                type=list(_ALLOWED_EXTENSIONS),
                key="doc_uploader",
            )
            if uploaded is not None:
                st.caption(f"文件：{uploaded.name}（{len(uploaded.getvalue())} 字节）")
                if st.button("上传并解析", key="upload_btn"):
                    try:
                        result = client.upload_version(
                            project_id,
                            _get_or_create_doc_for_upload(client, project_id, uploaded.name),
                            uploaded.name,
                            uploaded.getvalue(),
                        )
                        st.success(f"上传成功（版本 {result.version_number}），后台解析中")
                        st.rerun()
                    except ConnectionError:
                        show_connection_error()
                    except ApiError as e:
                        show_error_safe(e.http_status, e.safe_error_code, e.safe_message)

        with tab_paste:
            pasted_text = st.text_area(
                "粘贴文本内容",
                key="paste_text",
                placeholder="在此粘贴文档文本…",
                height=200,
            )
            paste_title = st.text_input("文本标题", key="paste_title", placeholder="输入标题")
            if st.button("提交文本", key="paste_btn", disabled=not pasted_text.strip()):
                try:
                    doc_id = _get_or_create_doc_for_upload(
                        client,
                        project_id,
                        (paste_title.strip() or "pasted") + ".txt",
                    )
                    result = client.paste_version(project_id, doc_id, pasted_text)
                    st.success(f"文本提交成功（版本 {result.version_number}），后台处理中")
                    st.rerun()
                except ConnectionError:
                    show_connection_error()
                except ApiError as e:
                    show_error_safe(e.http_status, e.safe_error_code, e.safe_message)

    # ── 文档列表 ──
    st.divider()

    try:
        documents = client.list_documents(project_id)
    except ConnectionError:
        show_connection_error()
        return
    except UnexpectedResponse as e:
        show_unexpected_error(e.safe_message)
        return
    except ApiError as e:
        show_error_safe(e.http_status, e.safe_error_code, e.safe_message)
        return

    if not documents:
        show_empty("暂无文档，请新建、上传文件或粘贴文本")
        return

    st.subheader(f"文档列表（{len(documents)}）")

    for doc in documents:
        with st.container(border=True):
            col_main, col_actions = st.columns([8, 2])
            with col_main:
                status_tag = "🟢" if doc.status == "active" else "📦"
                st.markdown(f"{status_tag} **{doc.title}**")
                if doc.description:
                    st.caption(doc.description)
                st.caption(f"创建于 {doc.created_at[:10]}")
            with col_actions:
                if st.button("查看版本", key=f"view_ver_{doc.id}"):
                    st.session_state["current_document_id"] = str(doc.id)
                    st.rerun()
                if st.button("删除", key=f"del_doc_{doc.id}"):
                    try:
                        client.delete_document(project_id, doc.id)
                        st.success("文档已删除")
                        st.rerun()
                    except ConnectionError:
                        show_connection_error()
                    except ApiError as e:
                        show_error_safe(e.http_status, e.safe_error_code, e.safe_message)

            # ── 版本列表 ──
            selected_doc_id = st.session_state.get("current_document_id")
            if selected_doc_id and selected_doc_id == str(doc.id):
                _show_versions(client, project_id, doc.id, doc.title)


def _get_or_create_doc_for_upload(
    client: ReqPilotApiClient, project_id: UUID, filename: str
) -> UUID:
    """上传/粘贴前确保有一个 Document 承载版本。若不存在则自动创建。"""

    try:
        existing = client.list_documents(project_id)
        for d in existing:
            if d.title == filename:
                return d.id
    except ApiError:
        pass
    new_doc = client.create_document(project_id, filename)
    return new_doc.id


def _show_versions(
    client: ReqPilotApiClient,
    project_id: UUID,
    document_id: UUID,
    doc_title: str,
) -> None:
    """展开显示 Document 的版本列表。"""
    st.divider()
    st.caption(f"「{doc_title}」的版本")

    try:
        versions = client.list_versions(project_id, document_id)
    except ConnectionError:
        show_connection_error()
        return
    except ApiError as e:
        show_error_safe(e.http_status, e.safe_error_code, e.safe_message)
        return

    if not versions:
        show_empty("暂无版本")
        return

    for ver in versions:
        with st.container(border=True):
            col_info, col_status, col_action = st.columns([5, 3, 2])
            with col_info:
                fn = ver.filename or "—"
                st.caption(f"v{ver.version_number} — {fn}")
                st.caption(f"类型：{ver.document_type}　|　来源：{ver.source_kind}")
            with col_status:
                st.caption(f"解析：{_parse_status_label(ver.parse_status)}")
                # IngestionVersionInfo 才有 index_status
            with col_action:
                if st.button("重试索引", key=f"retry_{ver.id}"):
                    try:
                        client.retry_index(project_id, document_id, ver.id)
                        st.success("已提交重试")
                        st.rerun()
                    except ConnectionError:
                        show_connection_error()
                    except ApiError as e:
                        show_error_safe(e.http_status, e.safe_error_code, e.safe_message)


# Streamlit page entry
if __name__ == "__main__":
    run()
else:
    run()
