"""Phase 6-I1 Document Manager 测试。

所有写操作测试调用 production handler，不复刻编排逻辑。
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch
from uuid import UUID

import streamlit as st
from streamlit.testing.v1 import AppTest

from apps.web.api_client import (
    ApiError,
    ConnectionError,
    DocumentInfo,
    IngestionVersionInfo,
    ReqPilotApiClient,
    UnexpectedResponse,
)

_PID = UUID("00000000-0000-0000-0000-000000000001")
_DID1 = UUID("00000000-0000-0000-0000-00000000000a")
_DID2 = UUID("00000000-0000-0000-0000-00000000000b")
_DID3 = UUID("00000000-0000-0000-0000-00000000000c")


def _ss(at, key):
    try:
        return at.session_state[key]
    except KeyError:
        return None


# ═══════════════════════  重复标题  ═══════════════════════


class TestDuplicateTitles:
    def test_both_labels_unique_with_same_prefix(self):
        from apps.web.pages.document_manager import _build_doc_options

        docs = [
            DocumentInfo(
                id=_DID1,
                project_id=_PID,
                title="Same",
                description=None,
                status="active",
                created_at="t",
                updated_at="t",
            ),
            DocumentInfo(
                id=_DID2,
                project_id=_PID,
                title="Same",
                description=None,
                status="active",
                created_at="t",
                updated_at="t",
            ),
        ]
        options, labels = _build_doc_options(docs)
        assert set(options) == {str(_DID1), str(_DID2)}
        l1, l2 = labels[str(_DID1)], labels[str(_DID2)]
        assert l1 != l2, f"Labels must differ: {l1} == {l2}"
        assert str(_DID1)[-8:] in l1
        assert str(_DID2)[-8:] in l2

    def test_unique_title_no_suffix(self):
        from apps.web.pages.document_manager import _build_doc_options

        docs = [
            DocumentInfo(
                id=_DID1,
                project_id=_PID,
                title="Unique",
                description=None,
                status="active",
                created_at="t",
                updated_at="t",
            )
        ]
        _options, labels = _build_doc_options(docs)
        assert labels[str(_DID1)] == "Unique"

    def test_three_all_unique(self):
        from apps.web.pages.document_manager import _build_doc_options

        docs = [
            DocumentInfo(
                id=_DID1,
                project_id=_PID,
                title="Dup",
                description=None,
                status="active",
                created_at="t",
                updated_at="t",
            ),
            DocumentInfo(
                id=_DID2,
                project_id=_PID,
                title="Dup",
                description=None,
                status="active",
                created_at="t",
                updated_at="t",
            ),
            DocumentInfo(
                id=_DID3,
                project_id=_PID,
                title="Dup",
                description=None,
                status="active",
                created_at="t",
                updated_at="t",
            ),
        ]
        _options, labels = _build_doc_options(docs)
        assert len(set(labels.values())) == 3
        for did in [str(_DID1), str(_DID2), str(_DID3)]:
            assert did[-8:] in labels[did]


# ═══════════════════════  production action  ═══════════════════════


class TestPerformCreateDocument:
    def test_calls_api(self):
        from apps.web.pages.document_manager import perform_create_document

        mock_api = MagicMock(spec=ReqPilotApiClient)
        mock_api.create_document.return_value = DocumentInfo(
            id=_DID1,
            project_id=_PID,
            title="Doc Title",
            description="Doc Desc",
            status="active",
            created_at="t",
            updated_at="t",
        )
        result = perform_create_document(mock_api, _PID, "Doc Title", "Doc Desc")
        mock_api.create_document.assert_called_once_with(_PID, "Doc Title", "Doc Desc")
        assert isinstance(result, DocumentInfo)


class TestPerformUpload:
    def test_calls_api(self):
        from apps.web.pages.document_manager import perform_upload_version

        mock_api = MagicMock(spec=ReqPilotApiClient)
        mock_api.upload_version.return_value = IngestionVersionInfo(
            id=_DID1,
            project_id=_PID,
            document_id=_DID2,
            version_number=1,
            filename="req.pdf",
            document_type="pdf",
            source_kind="file",
            content_hash=None,
            storage_path=None,
            parse_status="pending",
            index_status="pending",
            created_at="t",
        )
        result = perform_upload_version(mock_api, _PID, _DID2, "req.pdf", b"data")
        mock_api.upload_version.assert_called_once_with(_PID, _DID2, "req.pdf", b"data")
        assert result.document_id == _DID2


class TestPerformPaste:
    def test_calls_api(self):
        from apps.web.pages.document_manager import perform_paste_version

        mock_api = MagicMock(spec=ReqPilotApiClient)
        mock_api.paste_version.return_value = IngestionVersionInfo(
            id=_DID1,
            project_id=_PID,
            document_id=_DID2,
            version_number=1,
            filename=None,
            document_type="pasted",
            source_kind="pasted_text",
            content_hash=None,
            storage_path=None,
            parse_status="pending",
            index_status="pending",
            created_at="t",
        )
        result = perform_paste_version(mock_api, _PID, _DID2, "requirement text")
        mock_api.paste_version.assert_called_once_with(_PID, _DID2, "requirement text")
        assert result.document_id == _DID2


# ═══════════════════════  production 上传提交编排  ═══════════════════════


_UPLOAD_RESULT = IngestionVersionInfo(
    id=_DID1,
    project_id=_PID,
    document_id=_DID2,
    version_number=2,
    filename="f.pdf",
    document_type="pdf",
    source_kind="file",
    content_hash=None,
    storage_path=None,
    parse_status="pending",
    index_status="indexing",
    created_at="t",
)


class TestProcessUploadSubmission:
    def _make_api(self):
        mock_api = MagicMock(spec=ReqPilotApiClient)
        mock_api.upload_version.return_value = _UPLOAD_RESULT
        return mock_api

    def test_success_returns_true_rerun_called(self):
        from apps.web.pages.document_manager import _process_upload_submission

        mock_api = self._make_api()
        mock_rerun = MagicMock()
        st.session_state["upload_submitted"] = False

        result = _process_upload_submission(
            mock_api, _PID, _DID2, "f.pdf", b"data", rerun=mock_rerun
        )

        assert result is True
        mock_api.upload_version.assert_called_once_with(_PID, _DID2, "f.pdf", b"data")
        mock_rerun.assert_called_once()
        assert st.session_state.get("upload_submitted") is False

    def test_success_flash_contains_version_and_status(self):
        from apps.web.pages.document_manager import _process_upload_submission

        mock_api = self._make_api()
        mock_rerun = MagicMock()
        st.session_state.pop("_flash_message", None)

        _process_upload_submission(mock_api, _PID, _DID2, "f.pdf", b"data", rerun=mock_rerun)

        flash = st.session_state.get("_flash_message")
        assert flash is not None
        kind, text = flash
        assert kind == "success"
        assert "版本 2" in text
        assert "索引中" in text  # _index_status_label("indexing")
        assert "来自本次上传响应" in text

    def test_api_error_returns_false_no_rerun(self):
        from apps.web.pages.document_manager import _process_upload_submission

        mock_api = MagicMock(spec=ReqPilotApiClient)
        mock_api.upload_version.side_effect = ApiError(422, "bad")
        mock_rerun = MagicMock()
        st.session_state.pop("_flash_message", None)

        result = _process_upload_submission(
            mock_api, _PID, _DID2, "f.pdf", b"data", rerun=mock_rerun
        )

        assert result is False
        mock_api.upload_version.assert_called_once()
        mock_rerun.assert_not_called()
        assert st.session_state.get("upload_submitted") is False
        assert "_flash_message" not in st.session_state

    def test_unexpected_response_returns_false(self):
        from apps.web.pages.document_manager import _process_upload_submission

        mock_api = MagicMock(spec=ReqPilotApiClient)
        mock_api.upload_version.side_effect = UnexpectedResponse("bad")
        mock_rerun = MagicMock()
        st.session_state.pop("_flash_message", None)

        result = _process_upload_submission(
            mock_api, _PID, _DID2, "f.pdf", b"data", rerun=mock_rerun
        )

        assert result is False
        mock_rerun.assert_not_called()
        assert st.session_state.get("upload_submitted") is False
        assert "_flash_message" not in st.session_state

    def test_connection_error_returns_false(self):
        from apps.web.pages.document_manager import _process_upload_submission

        mock_api = MagicMock(spec=ReqPilotApiClient)
        mock_api.upload_version.side_effect = ConnectionError("down")
        mock_rerun = MagicMock()
        st.session_state.pop("_flash_message", None)

        result = _process_upload_submission(
            mock_api, _PID, _DID2, "f.pdf", b"data", rerun=mock_rerun
        )

        assert result is False
        mock_rerun.assert_not_called()
        assert st.session_state.get("upload_submitted") is False
        assert "_flash_message" not in st.session_state


# ═══════════════════════  production 粘贴提交编排  ═══════════════════════

_PASTE_RESULT = IngestionVersionInfo(
    id=_DID1,
    project_id=_PID,
    document_id=_DID2,
    version_number=1,
    filename=None,
    document_type="pasted",
    source_kind="pasted_text",
    content_hash=None,
    storage_path=None,
    parse_status="pending",
    index_status="indexing",
    created_at="t",
)


class TestProcessPasteSubmission:
    def test_success_returns_true_rerun_called(self):
        from apps.web.pages.document_manager import _process_paste_submission

        mock_api = MagicMock(spec=ReqPilotApiClient)
        mock_api.paste_version.return_value = _PASTE_RESULT
        mock_rerun = MagicMock()
        st.session_state.pop("_flash_message", None)

        result = _process_paste_submission(
            mock_api, _PID, _DID2, "requirement text", rerun=mock_rerun
        )

        assert result is True
        mock_api.paste_version.assert_called_once_with(_PID, _DID2, "requirement text")
        mock_rerun.assert_called_once()

        flash = st.session_state.get("_flash_message")
        assert flash is not None
        _kind, text = flash
        assert "版本 1" in text
        assert "索引中" in text  # _index_status_label("indexing")

    def test_api_error_returns_false_no_rerun(self):
        from apps.web.pages.document_manager import _process_paste_submission

        mock_api = MagicMock(spec=ReqPilotApiClient)
        mock_api.paste_version.side_effect = ApiError(422, "bad")
        mock_rerun = MagicMock()
        st.session_state.pop("_flash_message", None)

        result = _process_paste_submission(mock_api, _PID, _DID2, "text", rerun=mock_rerun)

        assert result is False
        mock_rerun.assert_not_called()
        assert "_flash_message" not in st.session_state


# ═══════════════════════  loading 路径  ═══════════════════════


class TestLoading:
    def test_list_documents_uses_loading(self):
        from apps.web.pages.document_manager import run

        mock_api = MagicMock(spec=ReqPilotApiClient)
        mock_api.list_documents.return_value = []
        st.session_state["_reqpilot_api_client"] = mock_api
        st.session_state["current_project_id"] = str(_PID)
        messages: list[str] = []

        class _Rec:
            def __init__(self, msg: str) -> None:
                messages.append(msg)

            def __enter__(self) -> _Rec:
                return self

            def __exit__(self, *a: object) -> None:
                pass

        # 裸模式 run() 会进入 st.expander → st.tabs → 表单函数，产生 form 上下文污染。
        # 该测试不关心这些路径，patch 掉以避免干扰后续 AppTest 测试。
        with (
            patch("apps.web.pages.document_manager.show_loading", _Rec),
            patch("apps.web.pages.document_manager.render_project_header_card"),
            patch("apps.web.pages.document_manager._create_document_form"),
            patch("apps.web.pages.document_manager._upload_form"),
            patch("apps.web.pages.document_manager._paste_form"),
        ):
            run(client=mock_api)
        assert "加载文档列表…" in messages

    def test_list_versions_uses_loading(self):
        from apps.web.pages.document_manager import _show_versions

        mock_api = MagicMock(spec=ReqPilotApiClient)
        mock_api.list_versions.return_value = []
        messages: list[str] = []

        class _Rec:
            def __init__(self, msg: str) -> None:
                messages.append(msg)

            def __enter__(self) -> _Rec:
                return self

            def __exit__(self, *a: object) -> None:
                pass

        with patch("apps.web.pages.document_manager.show_loading", _Rec):
            _show_versions(mock_api, _PID, _DID1, "Test")
        assert "加载版本列表…" in messages


# ═══════════════════════  AppTest 页面  ═══════════════════════


class TestDocumentManagerPage:
    def test_no_project(self):
        at = AppTest.from_string("""
import streamlit as st
from apps.web.pages.document_manager import run
from apps.web.api_client import ReqPilotApiClient
import httpx
c = ReqPilotApiClient(
    transport=httpx.MockTransport(lambda r: httpx.Response(200, json=[])),
    base_url="http://t")
st.session_state["_reqpilot_api_client"] = c
st.session_state["current_project_id"] = None
run()
""")
        at.run()
        assert not at.exception

    def test_invalid_uuid(self):
        at = AppTest.from_string("""
import streamlit as st
from apps.web.pages.document_manager import run
from apps.web.api_client import ReqPilotApiClient
import httpx
c = ReqPilotApiClient(
    transport=httpx.MockTransport(lambda r: httpx.Response(200, json=[])),
    base_url="http://t")
st.session_state["_reqpilot_api_client"] = c
st.session_state["current_project_id"] = "bad"
st.session_state["current_document_id"] = "x"
run()
""")
        at.run()
        assert not at.exception
        assert _ss(at, "current_project_id") is None
        assert _ss(at, "current_document_id") is None
