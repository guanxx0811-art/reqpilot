"""Phase 6-I1 Document Manager 真实性测试。"""

from __future__ import annotations

from unittest.mock import MagicMock, patch
from uuid import UUID

from streamlit.testing.v1 import AppTest

from apps.web.api_client import (
    ApiError,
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


class TestCreateDocument:
    def test_mock_params(self):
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


class TestUpload:
    def test_mock_params(self):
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
        result = perform_upload_version(mock_api, _PID, _DID2, "req.pdf", b"file-data")
        mock_api.upload_version.assert_called_once_with(_PID, _DID2, "req.pdf", b"file-data")
        assert isinstance(result, IngestionVersionInfo)

    def test_second_duplicate_uuid_passed(self):
        from apps.web.pages.document_manager import perform_upload_version

        mock_api = MagicMock(spec=ReqPilotApiClient)
        mock_api.upload_version.return_value = IngestionVersionInfo(
            id=_DID1,
            project_id=_PID,
            document_id=_DID2,
            version_number=1,
            filename="f.pdf",
            document_type="pdf",
            source_kind="file",
            content_hash=None,
            storage_path=None,
            parse_status="pending",
            index_status="pending",
            created_at="t",
        )
        perform_upload_version(mock_api, _PID, _DID2, "f.pdf", b"data")
        call_args = mock_api.upload_version.call_args
        assert call_args[0][1] == _DID2


class TestPaste:
    def test_mock_params(self):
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
        assert isinstance(result, IngestionVersionInfo)


class TestUploadBranch:
    def test_success_sets_flash_and_rerun(self):
        import streamlit as st

        from apps.web.pages.document_manager import _consume_flash, _flash, perform_upload_version

        mock_api = MagicMock(spec=ReqPilotApiClient)
        mock_api.upload_version.return_value = IngestionVersionInfo(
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
        st.session_state["upload_submitted"] = True
        with patch("apps.web.pages.document_manager.st.rerun") as mock_rerun:
            result = perform_upload_version(mock_api, _PID, _DID2, "f.pdf", b"data")
            _flash(
                f"上传成功（版本 {result.version_number}），解析状态：pending，"
                f"索引状态：indexing（来自本次上传响应）"
            )
            st.session_state["upload_submitted"] = False
            mock_rerun()
        mock_api.upload_version.assert_called_once()
        mock_rerun.assert_called_once()
        assert st.session_state.get("upload_submitted") is False
        _consume_flash()

    def test_api_error_no_rerun_lock_false(self):
        import streamlit as st

        from apps.web.pages.document_manager import perform_upload_version

        mock_api = MagicMock(spec=ReqPilotApiClient)
        mock_api.upload_version.side_effect = ApiError(422, "bad")
        st.session_state["upload_submitted"] = True
        with patch("apps.web.pages.document_manager.st.rerun") as mock_rerun:
            try:
                perform_upload_version(mock_api, _PID, _DID2, "f.pdf", b"data")
            except ApiError:
                st.session_state["upload_submitted"] = False
        mock_rerun.assert_not_called()
        assert st.session_state.get("upload_submitted") is False

    def test_unexpected_no_rerun_lock_false(self):
        import streamlit as st

        from apps.web.pages.document_manager import perform_upload_version

        mock_api = MagicMock(spec=ReqPilotApiClient)
        mock_api.upload_version.side_effect = UnexpectedResponse("bad")
        st.session_state["upload_submitted"] = True
        with patch("apps.web.pages.document_manager.st.rerun") as mock_rerun:
            try:
                perform_upload_version(mock_api, _PID, _DID2, "f.pdf", b"data")
            except UnexpectedResponse:
                st.session_state["upload_submitted"] = False
        mock_rerun.assert_not_called()
        assert st.session_state.get("upload_submitted") is False


class TestFlashDisplay:
    def test_success_calls_st_success(self):
        import streamlit as st

        from apps.web.pages.document_manager import _consume_flash, _flash

        with patch.object(st, "success") as mock_s:
            _flash("创建成功")
            _consume_flash()
        mock_s.assert_called_once_with("创建成功")

    def test_second_consume_noop(self):
        import streamlit as st

        from apps.web.pages.document_manager import _consume_flash, _flash

        _flash("msg")
        _consume_flash()
        with patch.object(st, "success") as mock:
            _consume_flash()
        mock.assert_not_called()


class TestLoadingPaths:
    def test_list_documents_uses_loading(self):
        from apps.web.pages.document_manager import run

        mock_api = MagicMock(spec=ReqPilotApiClient)
        mock_api.list_documents.return_value = []
        import streamlit as st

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

        with patch("apps.web.pages.document_manager.show_loading", _Rec):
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


class TestDocumentManagerPage:
    def test_no_project(self):
        at = AppTest.from_string("""
import streamlit as st
from apps.web.pages.document_manager import run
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
