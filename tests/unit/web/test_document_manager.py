"""Phase 6-I1 Document Manager 交互测试。"""

from __future__ import annotations

from streamlit.testing.v1 import AppTest

_PID = "00000000-0000-0000-0000-000000000001"
_DID1 = "00000000-0000-0000-0000-00000000000a"
_DID2 = "00000000-0000-0000-0000-00000000000b"

DOCS = [
    {
        "id": _DID1,
        "project_id": _PID,
        "title": "PRD v1",
        "description": None,
        "status": "active",
        "created_at": "t",
        "updated_at": "t",
    },
    {
        "id": _DID2,
        "project_id": _PID,
        "title": "PRD v1",
        "description": "dup",
        "status": "active",
        "created_at": "t",
        "updated_at": "t",
    },
]


def _script(handler_body="return httpx.Response(200, json=[])", extra=""):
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


class TestDocumentManager:
    def test_no_project(self):
        at = AppTest.from_string(_script(extra='st.session_state["current_project_id"] = None'))
        at.run()
        assert not at.exception
        assert len(at.info) >= 1

    def test_invalid_uuid(self):
        at = AppTest.from_string(
            _script(
                extra="""
st.session_state["current_project_id"] = "not-a-uuid"
st.session_state["current_document_id"] = "to-clear"
"""
            )
        )
        at.run()
        assert not at.exception
        try:
            assert at.session_state["current_project_id"] is None
        except KeyError:
            pass
        try:
            assert at.session_state["current_document_id"] is None
        except KeyError:
            pass

    def test_empty_documents(self):
        at = AppTest.from_string(
            _script(extra=f'st.session_state["current_project_id"] = "{_PID}"')
        )
        at.run()
        assert not at.exception
        assert len(at.info) >= 1

    def test_documents_render(self):
        hb = f"return httpx.Response(200, json={DOCS}, headers={{'content-type': 'application/json'}})"  # noqa: E501
        at = AppTest.from_string(
            _script(handler_body=hb, extra=f'st.session_state["current_project_id"] = "{_PID}"')
        )
        at.run()
        assert not at.exception
        assert len(at.markdown) >= 2

    def test_error_renders(self):
        hb = "return httpx.Response(503, content=b'err', headers={'content-type': 'text/html'})"  # noqa: E501
        at = AppTest.from_string(
            _script(handler_body=hb, extra=f'st.session_state["current_project_id"] = "{_PID}"')
        )
        at.run()
        assert not at.exception

    def test_versions_render(self):
        vers = [
            {
                "id": "00000000-0000-0000-0000-0000000000cc",
                "project_id": _PID,
                "document_id": _DID1,
                "version_number": 1,
                "filename": "f.pdf",
                "document_type": "pdf",
                "source_kind": "file",
                "document_date": None,
                "content_hash": None,
                "storage_path": None,
                "parse_status": "ready",
                "created_at": "t",
            }
        ]
        at = AppTest.from_string(
            _script(
                handler_body=f"""
if "/versions" in str(req.url):
    return httpx.Response(200, json={vers}, headers={{"content-type": "application/json"}})
return httpx.Response(200, json={DOCS}, headers={{"content-type": "application/json"}})
""",
                extra=f'st.session_state["current_project_id"] = "{_PID}"; '
                f'st.session_state["current_document_id"] = "{_DID1}"',
            )
        )
        at.run()
        assert not at.exception

    def test_explicit_document_selection(self):
        hb = f"return httpx.Response(200, json={DOCS}, headers={{'content-type': 'application/json'}})"  # noqa: E501
        at = AppTest.from_string(
            _script(handler_body=hb, extra=f'st.session_state["current_project_id"] = "{_PID}"')
        )
        at.run()
        assert not at.exception
        assert len(at.selectbox) >= 2
