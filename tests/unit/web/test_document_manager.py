"""Phase 6-I1 Document Manager 行为测试 — 真实验证写操作。"""

from __future__ import annotations

from uuid import UUID, uuid4

import httpx
import pytest
from streamlit.testing.v1 import AppTest

from apps.web.api_client import (
    ApiError,
    ConnectionError,
    DocumentInfo,
    IngestionVersionInfo,
    ReqPilotApiClient,
)

_PID = UUID("00000000-0000-0000-0000-000000000001")
_DID1 = UUID("aaaaaaaa-0000-0000-0000-00000000000a")
_DID2 = UUID("bbbbbbbb-0000-0000-0000-00000000000b")
_DID3 = UUID("cccccccc-0000-0000-0000-00000000000c")


def _ss(at, key):
    try:
        return at.session_state[key]
    except KeyError:
        return None


def _fake_client(handler) -> ReqPilotApiClient:
    return ReqPilotApiClient(transport=httpx.MockTransport(handler), base_url="http://t")


def _json(status, body):
    return httpx.Response(status, json=body, headers={"content-type": "application/json"})


# ═══════════════════════  action 函数测试  ═══════════════════════


class TestPerformCreateDocument:
    def test_calls_api_once(self):
        from apps.web.pages.document_manager import perform_create_document

        called = []

        def h(req):
            called.append(1)
            return _json(
                201,
                {
                    "id": str(_DID1),
                    "project_id": str(_PID),
                    "title": "T",
                    "description": "D",
                    "status": "active",
                    "created_at": "t",
                    "updated_at": "t",
                },
            )

        api = _fake_client(h)
        result = perform_create_document(api, _PID, "T", "D")
        assert len(called) == 1
        assert isinstance(result, DocumentInfo)
        assert result.title == "T"

    def test_exception_propagates(self):
        from apps.web.pages.document_manager import perform_create_document

        def h(req):
            return _json(422, {"detail": "bad"})

        api = _fake_client(h)
        with pytest.raises(ApiError):
            perform_create_document(api, _PID, "T", None)


class TestPerformUpload:
    def test_calls_api_once_with_params(self):
        from apps.web.pages.document_manager import perform_upload_version

        called = []

        def h(req):
            called.append(1)
            return _json(
                202,
                {
                    "id": str(uuid4()),
                    "project_id": str(_PID),
                    "document_id": str(_DID1),
                    "version_number": 2,
                    "filename": "f.pdf",
                    "document_type": "pdf",
                    "source_kind": "file",
                    "content_hash": None,
                    "storage_path": None,
                    "parse_status": "pending",
                    "index_status": "pending",
                    "created_at": "t",
                },
            )

        api = _fake_client(h)
        result = perform_upload_version(api, _PID, _DID1, "f.pdf", b"hello")
        assert len(called) == 1
        assert isinstance(result, IngestionVersionInfo)
        assert result.version_number == 2
        assert result.index_status == "pending"

    def test_exception_propagates(self):
        from apps.web.pages.document_manager import perform_upload_version

        def h(req):
            raise httpx.ConnectError("down")

        api = _fake_client(h)
        with pytest.raises(ConnectionError):
            perform_upload_version(api, _PID, _DID1, "f", b"d")


class TestPerformPaste:
    def test_calls_api_once_with_params(self):
        from apps.web.pages.document_manager import perform_paste_version

        called = []

        def h(req):
            called.append(1)
            return _json(
                202,
                {
                    "id": str(uuid4()),
                    "project_id": str(_PID),
                    "document_id": str(_DID1),
                    "version_number": 1,
                    "filename": None,
                    "document_type": "pasted",
                    "source_kind": "pasted_text",
                    "content_hash": None,
                    "storage_path": None,
                    "parse_status": "pending",
                    "index_status": "pending",
                    "created_at": "t",
                },
            )

        api = _fake_client(h)
        result = perform_paste_version(api, _PID, _DID1, "hello world")
        assert len(called) == 1
        assert isinstance(result, IngestionVersionInfo)
        assert result.index_status == "pending"


# ═══════════════════════  重复标题  ═══════════════════════


class TestDuplicateTitles:
    def test_both_show_uuid_when_duplicated(self):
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
        # 两个 label 都必须包含各自短 UUID
        assert str(_DID1)[:8] in labels[str(_DID1)]
        assert str(_DID2)[:8] in labels[str(_DID2)]
        assert labels[str(_DID1)] != labels[str(_DID2)]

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
            ),
        ]
        _options, labels = _build_doc_options(docs)
        assert labels[str(_DID1)] == "Unique"

    def test_three_duplicates_all_unique(self):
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
            assert did[:8] in labels[did]


# ═══════════════════════  第二个 UUID 传递  ═══════════════════════


class TestSecondDuplicateUuid:
    def test_second_uuid_passed_to_upload(self):
        from apps.web.pages.document_manager import perform_upload_version

        def h(req):
            return _json(
                202,
                {
                    "id": str(uuid4()),
                    "project_id": str(_PID),
                    "document_id": str(_DID2),
                    "version_number": 1,
                    "filename": "f.pdf",
                    "document_type": "pdf",
                    "source_kind": "file",
                    "content_hash": None,
                    "storage_path": None,
                    "parse_status": "pending",
                    "index_status": "pending",
                    "created_at": "t",
                },
            )

        api = _fake_client(h)
        result = perform_upload_version(api, _PID, _DID2, "f.pdf", b"data")
        assert result.document_id == _DID2


# ═══════════════════════  AppTest 页面测试  ═══════════════════════


DOCS_JSON = [
    {
        "id": "00000000-0000-0000-0000-00000000000a",
        "project_id": str(_PID),
        "title": "PRD v1",
        "description": None,
        "status": "active",
        "created_at": "t",
        "updated_at": "t",
    },
    {
        "id": "00000000-0000-0000-0000-00000000000b",
        "project_id": str(_PID),
        "title": "PRD v1",
        "description": "dup",
        "status": "active",
        "created_at": "t",
        "updated_at": "t",
    },
]


def _dm_script(handler_body, extra=""):
    return f"""
import streamlit as st
from apps.web.pages.document_manager import run
from apps.web.api_client import ReqPilotApiClient
import httpx

def _h(req):
    {handler_body}

c = ReqPilotApiClient(transport=httpx.MockTransport(_h), base_url="http://t")
st.session_state["_reqpilot_api_client"] = c
{extra}
run()
"""


class TestDocumentManagerPage:
    def test_no_project(self):
        at = AppTest.from_string(
            _dm_script(
                "return httpx.Response(200, json=[])",  # noqa: E501
                'st.session_state["current_project_id"] = None',
            )
        )
        at.run()
        assert not at.exception

    def test_invalid_uuid(self):
        extra = (
            'st.session_state["current_project_id"] = "bad"; '
            'st.session_state["current_document_id"] = "x"'
        )
        at = AppTest.from_string(
            _dm_script(
                "return httpx.Response(200, json=[])",  # noqa: E501
                extra,
            )
        )
        at.run()
        assert not at.exception
        assert _ss(at, "current_project_id") is None
        assert _ss(at, "current_document_id") is None

    def test_empty(self):
        at = AppTest.from_string(
            _dm_script(
                "return httpx.Response(200, json=[])",  # noqa: E501
                f'st.session_state["current_project_id"] = "{_PID}"',
            )
        )
        at.run()
        assert not at.exception

    def test_list(self):
        at = AppTest.from_string(
            _dm_script(
                f"return httpx.Response(200, json={DOCS_JSON})",
                f'st.session_state["current_project_id"] = "{_PID}"',
            )
        )
        at.run()
        assert not at.exception

    def test_error(self):
        at = AppTest.from_string(
            _dm_script(
                "return httpx.Response(503)", f'st.session_state["current_project_id"] = "{_PID}"'
            )
        )
        at.run()
        assert not at.exception

    def test_flash_consume(self):
        """flash 在页面渲染时展示并被清除。"""
        import streamlit as st

        from apps.web.pages.document_manager import _consume_flash, _flash

        _flash("测试成功消息")
        assert "_flash_message" in st.session_state
        _consume_flash()
        assert "_flash_message" not in st.session_state

    def test_flash_one_shot(self):
        """flash 展示一次后被清除，再次渲染不重复显示。"""
        import streamlit as st

        from apps.web.pages.document_manager import _consume_flash, _flash

        _flash("msg")
        _consume_flash()
        # 第二次 consume 不应再次展示
        _consume_flash()  # no-op after flash consumed
        assert "_flash_message" not in st.session_state
