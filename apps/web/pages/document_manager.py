"""Document Manager — 文档管理页面。

在当前 Project 范围内管理文档：列表、创建、上传文件、粘贴文本、查看版本。
只使用已确认存在的 Document API，不在 UI 中伪造后端能力。

注意：
- 版本列表（GET .../versions）返回 parse_status，不返回 index_status。
- index_status 仅在 upload/paste 的 202 即时响应中返回，后续列表无法读取。
"""

from __future__ import annotations

from uuid import UUID

import streamlit as st

from apps.web.api_client import (
    ApiError,
    ConnectionError,
    DocumentInfo,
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
from apps.web.pages.project_workspace import safe_parse_uuid

_ALLOWED_EXTENSIONS = ("pdf", "docx", "pptx", "xlsx", "txt")

_API_CLIENT_KEY = "_reqpilot_api_client"
_CURRENT_PROJECT_ID_KEY = "current_project_id"


def _get_client() -> ReqPilotApiClient:
    if _API_CLIENT_KEY not in st.session_state:
        st.session_state[_API_CLIENT_KEY] = ReqPilotApiClient()
    return st.session_state[_API_CLIENT_KEY]  # type: ignore[no-any-return]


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


def _clear_invalid_project() -> None:
    """清理无效 Project 及相关状态。"""
    st.session_state.pop(_CURRENT_PROJECT_ID_KEY, None)
    st.session_state.pop("current_document_id", None)
    st.session_state.pop("current_version_id", None)
    st.session_state.pop("upload_target_doc", None)
    st.session_state.pop("paste_target_doc", None)
    st.session_state.pop("upload_submitted", None)


def _build_doc_options(documents: list[DocumentInfo]) -> tuple[list[str], dict[str, str]]:
    """使用 UUID 作为 option，title 作为显示文本。

    重复标题通过追加短 UUID 区分。
    """
    options: list[str] = []
    labels: dict[str, str] = {}
    seen: dict[str, int] = {}
    for doc in documents:
        did = str(doc.id)
        title = doc.title
        if title in seen:
            dup_idx = seen[title]  # noqa: F841  # used in label construction below
            seen[title] = seen[title] + 1
            label = f"{title} ({did[:8]}…)"
        else:
            seen[title] = 0
            label = title
        options.append(did)
        labels[did] = label
    return options, labels


# ── 页面入口 ──


def run(client: ReqPilotApiClient | None = None) -> None:
    api = client if client is not None else _get_client()

    st.header("文档管理")
    st.caption("上传、查看和管理项目文档")

    project_id_str = st.session_state.get(_CURRENT_PROJECT_ID_KEY)
    if not project_id_str:
        show_no_selection("请先在「项目工作区」中选择一个项目")
        return

    project_id = safe_parse_uuid(project_id_str)
    if project_id is None:
        _clear_invalid_project()
        st.warning("项目 ID 无效，已重置。请重新选择项目。")
        show_no_selection("请先在「项目工作区」中选择一个项目")
        return

    # ── 加载文档列表 ──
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

    # ── 新建文档 ──
    with st.expander("＋ 新建文档"):
        tab_create, tab_upload, tab_paste = st.tabs(["创建空文档", "上传文件", "粘贴文本"])
        with tab_create:
            _create_document_form(api, project_id)
        with tab_upload:
            _upload_form(api, project_id, documents)
        with tab_paste:
            _paste_form(api, project_id, documents)

    # ── 文档列表 ──
    st.divider()

    if not documents:
        show_empty("暂无文档，请新建、上传文件或粘贴文本")
        return

    st.subheader(f"文档列表（{len(documents)}）")

    for doc in documents:
        with st.container(border=True):
            col_main, col_btn = st.columns([9, 1])
            with col_main:
                status_tag = "🟢" if doc.status == "active" else "📦"
                st.markdown(f"{status_tag} **{doc.title}**")
                if doc.description:
                    st.caption(doc.description)
                st.caption(f"创建于 {doc.created_at[:10]}")
            with col_btn:
                if st.button("版本", key=f"view_ver_{doc.id}"):
                    new_selected = (
                        str(doc.id)
                        if st.session_state.get("current_document_id") != str(doc.id)
                        else None
                    )
                    st.session_state["current_document_id"] = new_selected
                    st.rerun()

            selected_doc_id = st.session_state.get("current_document_id")
            if selected_doc_id and selected_doc_id == str(doc.id):
                _show_versions(api, project_id, doc.id, doc.title)


# ── 表单 ──


def _create_document_form(api: ReqPilotApiClient, project_id: UUID) -> None:
    with st.form("create_document_form", clear_on_submit=True):
        title = st.text_input("文档标题", placeholder="输入文档标题")
        desc = st.text_area("文档描述（可选）", placeholder="输入文档描述")
        submitted = st.form_submit_button("创建文档", disabled=not title.strip())
        if submitted and title.strip():
            with show_loading("创建文档中…"):
                try:
                    new_doc = api.create_document(project_id, title.strip(), desc.strip() or None)
                    st.success(f"文档「{new_doc.title}」创建成功")
                    st.rerun()
                except ConnectionError as e:
                    show_error_safe(e.http_status, e.safe_message)
                except UnexpectedResponse as e:
                    show_unexpected_error(e.safe_message)
                except ApiError as e:
                    show_error_safe(e.http_status, e.safe_message)


def _upload_form(api: ReqPilotApiClient, project_id: UUID, documents: list) -> None:  # type: ignore[type-arg]
    if not documents:
        st.info("请先创建至少一个文档，然后将文件作为该文档的新版本上传。")
        return

    options, labels = _build_doc_options(documents)
    selected_did = st.selectbox(
        "选择目标文档",
        options=options,
        format_func=lambda did: labels.get(did, did),
        key="upload_target_doc",
    )
    selected_doc_id = safe_parse_uuid(selected_did) if selected_did else None

    uploaded = st.file_uploader("选择文件", type=list(_ALLOWED_EXTENSIONS), key="doc_uploader")
    if uploaded is not None and selected_doc_id:
        st.caption(f"文件：{uploaded.name}（{len(uploaded.getvalue())} 字节）")

        if "upload_submitted" not in st.session_state:
            st.session_state["upload_submitted"] = False

        submit_disabled = bool(st.session_state.get("upload_submitted", False))
        if st.button("上传并解析", key="upload_btn", disabled=submit_disabled):
            st.session_state["upload_submitted"] = True
            try:
                with show_loading("上传并解析中…"):
                    result = api.upload_version(
                        project_id, selected_doc_id, uploaded.name, uploaded.getvalue()
                    )
                st.success(f"上传成功（版本 {result.version_number}），后台解析中。")
                st.caption(f"当前索引状态：{_index_status_label(result.index_status)}")
            except ConnectionError as e:
                show_error_safe(e.http_status, e.safe_message)
            except UnexpectedResponse as e:
                show_unexpected_error(e.safe_message)
            except ApiError as e:
                show_error_safe(e.http_status, e.safe_message)
            finally:
                st.session_state["upload_submitted"] = False
            st.rerun()


def _paste_form(api: ReqPilotApiClient, project_id: UUID, documents: list) -> None:  # type: ignore[type-arg]
    if not documents:
        st.info("请先创建至少一个文档，然后将文本作为该文档的新版本提交。")
        return

    options, labels = _build_doc_options(documents)
    selected_did = st.selectbox(
        "选择目标文档",
        options=options,
        format_func=lambda did: labels.get(did, did),
        key="paste_target_doc",
    )
    selected_doc_id = safe_parse_uuid(selected_did) if selected_did else None

    with st.form("paste_text_form", clear_on_submit=True):
        pasted_text = st.text_area("粘贴文本内容", placeholder="在此粘贴文档文本…", height=200)
        submitted = st.form_submit_button("提交文本", disabled=not pasted_text.strip())
        if submitted and pasted_text.strip() and selected_doc_id:
            with show_loading("提交文本中…"):
                try:
                    result = api.paste_version(project_id, selected_doc_id, pasted_text)
                    st.success(f"文本提交成功（版本 {result.version_number}），后台处理中。")
                    st.caption(f"当前索引状态：{_index_status_label(result.index_status)}")
                    st.rerun()
                except ConnectionError as e:
                    show_error_safe(e.http_status, e.safe_message)
                except UnexpectedResponse as e:
                    show_unexpected_error(e.safe_message)
                except ApiError as e:
                    show_error_safe(e.http_status, e.safe_message)


# ── 版本展示 ──


def _show_versions(
    api: ReqPilotApiClient, project_id: UUID, document_id: UUID, doc_title: str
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
            col_info, col_status = st.columns([7, 3])
            with col_info:
                fn = ver.filename or "—"
                st.caption(f"v{ver.version_number} — {fn}")
                st.caption(f"类型：{ver.document_type}　|　来源：{ver.source_kind}")
            with col_status:
                st.caption(f"解析：{_parse_status_label(ver.parse_status)}")
                st.caption("索引状态请在上传成功后即时查看，版本列表不提供索引状态")


if __name__ == "__main__":
    run()
