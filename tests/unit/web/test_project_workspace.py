"""Phase 6-I1 Project Workspace 行为测试。"""

from __future__ import annotations

from uuid import UUID

from streamlit.testing.v1 import AppTest


def _ss(at, key):
    """AppTest 1.60 安全的 session_state 读取。"""
    try:
        return at.session_state[key]
    except KeyError:
        return None


_PID1 = "00000000-0000-0000-0000-000000000001"
_PID2 = "00000000-0000-0000-0000-000000000002"
TWO = [
    {
        "id": _PID1,
        "name": "Alpha",
        "description": None,
        "status": "active",
        "created_at": "2026-01-01T00:00:00",
        "updated_at": "t",
    },
    {
        "id": _PID2,
        "name": "Beta",
        "description": "desc",
        "status": "active",
        "created_at": "2026-01-02T00:00:00",
        "updated_at": "t",
    },
]


def _pw_script(extra=""):
    return f"""
import streamlit as st
from apps.web.pages.project_workspace import run
from apps.web.api_client import ReqPilotApiClient
import httpx

def _h(req):
    return httpx.Response(200, json={TWO}, headers={{"content-type": "application/json"}})

c = ReqPilotApiClient(transport=httpx.MockTransport(_h), base_url="http://t")
st.session_state["_reqpilot_api_client"] = c
{extra}
run()
"""


class TestSelectProject:
    """选择 Project 的纯状态函数测试。"""

    def test_select_project_sets_id_and_info(self):
        import streamlit as st

        from apps.web.pages.project_workspace import select_project

        select_project({"id": _PID1, "name": "Alpha", "description": "desc", "status": "active"})
        assert st.session_state["current_project_id"] == _PID1
        assert st.session_state["_current_project_info"]["name"] == "Alpha"

    def test_select_project_clears_downstream(self):
        import streamlit as st

        from apps.web.pages.project_workspace import select_project

        st.session_state["current_document_id"] = "doc-1"
        st.session_state["current_version_id"] = "ver-1"
        st.session_state["upload_target_doc"] = "target-1"
        st.session_state["upload_submitted"] = True

        select_project({"id": _PID2, "name": "Beta", "description": None, "status": "active"})

        assert st.session_state["current_project_id"] == _PID2
        assert st.session_state.get("current_document_id") is None
        assert st.session_state.get("current_version_id") is None
        assert st.session_state.get("upload_target_doc") is None
        assert st.session_state.get("upload_submitted") is None

    def test_safe_parse_uuid(self):
        from apps.web.pages.project_workspace import safe_parse_uuid

        assert safe_parse_uuid(_PID1) == UUID(_PID1)
        assert safe_parse_uuid("bad") is None
        assert safe_parse_uuid(None) is None
        assert safe_parse_uuid(42) is None


class TestProjectWorkspace:
    def test_empty_renders(self):
        at = AppTest.from_string("""
import streamlit as st
from apps.web.pages.project_workspace import run
from apps.web.api_client import ReqPilotApiClient
import httpx
def h(req):
    return httpx.Response(200, json=[], headers={"content-type": "application/json"})
c = ReqPilotApiClient(transport=httpx.MockTransport(h), base_url="http://t")
st.session_state["_reqpilot_api_client"] = c
run()
""")
        at.run()
        assert not at.exception
        assert len(at.info) >= 1

    def test_projects_render(self):
        at = AppTest.from_string(_pw_script())
        at.run()
        assert not at.exception
        assert len(at.markdown) >= 2

    def test_error_renders(self):
        at = AppTest.from_string("""
import streamlit as st
from apps.web.pages.project_workspace import run
from apps.web.api_client import ReqPilotApiClient
import httpx
def h(req):
    return httpx.Response(503, content=b"err", headers={"content-type": "text/html"})
c = ReqPilotApiClient(transport=httpx.MockTransport(h), base_url="http://t")
st.session_state["_reqpilot_api_client"] = c
run()
""")
        at.run()
        assert not at.exception

    def test_invalid_uuid_cleared(self):
        at = AppTest.from_string(
            _pw_script(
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

    def test_button_exists(self):
        """按钮绑定存在——选择按钮可点击。"""
        at = AppTest.from_string(_pw_script())
        at.run()
        btn = at.button(key=f"select_{_PID1}")
        btn.click().run()
        # 注：st.rerun() 在 AppTest 中行为受限；
        # 状态转换由 TestSelectProject 覆盖

    def test_project_gone(self):
        at = AppTest.from_string(
            _pw_script(
                extra="""
st.session_state["current_project_id"] = "00000000-0000-0000-0000-000000000099"
st.session_state["current_document_id"] = "doc-1"
"""
            )
        )
        at.run()
        assert not at.exception
        assert _ss(at, "current_project_id") is None
        assert _ss(at, "current_document_id") is None
