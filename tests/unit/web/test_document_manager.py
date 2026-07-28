"""Phase 6-I1 Document Manager 行为测试。"""

from __future__ import annotations

from uuid import UUID, uuid4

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


def _ss(at, key):
    try:
        return at.session_state[key]
    except KeyError:
        return None


def _dm_script(handler_body="return httpx.Response(200, json=[])", extra=""):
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


class TestDuplicateTitles:
    """重复标题的 Document 选择测试。"""

    def test_both_appear_in_options(self):
        """两个同名 Document 的 option 都存在且不同。"""
        from apps.web.api_client import DocumentInfo
        from apps.web.pages.document_manager import _build_doc_options

        docs = [
            DocumentInfo(
                id=UUID(_DID1),
                project_id=UUID(_PID),
                title="PRD v1",
                description=None,
                status="active",
                created_at="t",
                updated_at="t",
            ),
            DocumentInfo(
                id=UUID(_DID2),
                project_id=UUID(_PID),
                title="PRD v1",
                description="dup",
                status="active",
                created_at="t",
                updated_at="t",
            ),
        ]
        options, labels = _build_doc_options(docs)
        assert len(options) == 2
        assert set(options) == {_DID1, _DID2}
        # 两个 label 必须不同
        assert labels[_DID1] != labels[_DID2]
        # 至少一个包含短 UUID
        assert _DID2[:8] in labels[_DID2]

    def test_three_identical_titles(self):
        from apps.web.api_client import DocumentInfo
        from apps.web.pages.document_manager import _build_doc_options

        d3 = str(uuid4())
        docs = [
            DocumentInfo(
                id=UUID(_DID1),
                project_id=UUID(_PID),
                title="Same",
                description=None,
                status="active",
                created_at="t",
                updated_at="t",
            ),
            DocumentInfo(
                id=UUID(_DID2),
                project_id=UUID(_PID),
                title="Same",
                description=None,
                status="active",
                created_at="t",
                updated_at="t",
            ),
            DocumentInfo(
                id=UUID(d3),
                project_id=UUID(_PID),
                title="Same",
                description=None,
                status="active",
                created_at="t",
                updated_at="t",
            ),
        ]
        options, labels = _build_doc_options(docs)
        assert len(options) == 3
        # 所有 label 必须唯一
        assert len(set(labels.values())) == 3
        # 第二、三个都包含短 UUID
        assert _DID2[:8] in labels[_DID2]
        assert d3[:8] in labels[d3]


class TestCreateDocument:
    """Document 创建行为测试。"""

    def test_create_document_renders(self):
        """创建 Document 表单存在且可渲染。"""
        at = AppTest.from_string(
            _dm_script(
                handler_body=f"return httpx.Response(200, json={DOCS}, headers={{'content-type': 'application/json'}})",  # noqa: E501
                extra=f'st.session_state["current_project_id"] = "{_PID}"',
            )
        )
        at.run()
        assert not at.exception
        # 展开 expander 后应有 text_input
        assert len(at.text_input) >= 1


class TestDocumentManager:
    def test_no_project(self):
        at = AppTest.from_string(_dm_script(extra='st.session_state["current_project_id"] = None'))
        at.run()
        assert not at.exception

    def test_invalid_uuid(self):
        at = AppTest.from_string(
            _dm_script(
                extra="""
st.session_state["current_project_id"] = "not-a-uuid"
st.session_state["current_document_id"] = "to-clear"
"""
            )
        )
        at.run()
        assert not at.exception
        assert _ss(at, "current_project_id") is None
        assert _ss(at, "current_document_id") is None

    def test_empty(self):
        at = AppTest.from_string(
            _dm_script(extra=f'st.session_state["current_project_id"] = "{_PID}"')
        )
        at.run()
        assert not at.exception

    def test_list(self):
        at = AppTest.from_string(
            _dm_script(
                handler_body=f"return httpx.Response(200, json={DOCS}, headers={{'content-type': 'application/json'}})",  # noqa: E501
                extra=f'st.session_state["current_project_id"] = "{_PID}"',
            )
        )
        at.run()
        assert not at.exception

    def test_error(self):
        at = AppTest.from_string(
            _dm_script(
                handler_body="return httpx.Response(503, content=b'err', headers={'content-type': 'text/html'})",  # noqa: E501
                extra=f'st.session_state["current_project_id"] = "{_PID}"',
            )
        )
        at.run()
        assert not at.exception

    def test_versions(self):
        vers = [
            {
                "id": str(uuid4()),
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
            _dm_script(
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

    def test_selectbox_exists(self):
        at = AppTest.from_string(
            _dm_script(
                handler_body=f"return httpx.Response(200, json={DOCS}, headers={{'content-type': 'application/json'}})",  # noqa: E501
                extra=f'st.session_state["current_project_id"] = "{_PID}"',
            )
        )
        at.run()
        assert not at.exception
        assert len(at.selectbox) >= 2
