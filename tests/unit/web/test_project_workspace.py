"""Phase 6-I1 Project Workspace 行为测试 — 真实验证写操作。"""

from __future__ import annotations

from uuid import UUID

import httpx
import pytest
from streamlit.testing.v1 import AppTest

from apps.web.api_client import (
    ApiError,
    ProjectInfo,
    ReqPilotApiClient,
)

_PID1 = "00000000-0000-0000-0000-000000000001"
_PID2 = "00000000-0000-0000-0000-000000000002"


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


class TestPerformCreateProject:
    def test_calls_api_once(self):
        """create_project 只调用一次，参数正确。"""
        called = []

        def h(req):
            called.append(1)
            import json

            body = json.loads(req.content)
            assert body["name"] == "TestP"
            assert body["description"] == "desc"
            return _json(
                201,
                {
                    "id": _PID1,
                    "name": "TestP",
                    "description": "desc",
                    "status": "active",
                    "created_at": "t",
                    "updated_at": "t",
                },
            )

        api = _fake_client(h)
        result = api.create_project("TestP", "desc")
        assert len(called) == 1
        assert isinstance(result, ProjectInfo)
        assert result.name == "TestP"

    def test_exception_propagates(self):
        def h(req):
            return _json(422, {"detail": "bad"})

        api = _fake_client(h)
        with pytest.raises(ApiError):
            api.create_project("", None)


# ═══════════════════════  select_project 纯函数  ═══════════════════════


class TestSelectProject:
    def test_sets_id_and_info(self):
        import streamlit as st

        from apps.web.pages.project_workspace import select_project

        select_project({"id": _PID1, "name": "Alpha", "description": "desc", "status": "active"})
        assert st.session_state["current_project_id"] == _PID1
        assert st.session_state["_current_project_info"]["name"] == "Alpha"

    def test_clears_downstream(self):
        import streamlit as st

        from apps.web.pages.project_workspace import select_project

        st.session_state["current_document_id"] = "doc"
        st.session_state["upload_target_doc"] = "t"
        st.session_state["upload_submitted"] = True

        select_project({"id": _PID2, "name": "Beta", "description": None, "status": "active"})

        assert st.session_state["current_project_id"] == _PID2
        assert st.session_state.get("current_document_id") is None
        assert st.session_state.get("upload_target_doc") is None
        assert st.session_state.get("upload_submitted") is None

    def test_safe_parse_uuid(self):
        from apps.web.pages.project_workspace import safe_parse_uuid

        assert safe_parse_uuid(_PID1) == UUID(_PID1)
        assert safe_parse_uuid("bad") is None
        assert safe_parse_uuid(None) is None
        assert safe_parse_uuid(42) is None


# ═══════════════════════  flash 测试  ═══════════════════════


class TestFlash:
    def test_write_and_consume(self):
        import streamlit as st

        from apps.web.pages.project_workspace import _consume_flash, _flash

        _flash("项目「Test」创建成功")
        assert "_flash_message" in st.session_state
        _consume_flash()
        assert "_flash_message" not in st.session_state

    def test_one_shot(self):
        import streamlit as st

        from apps.web.pages.project_workspace import _consume_flash, _flash

        _flash("msg")
        _consume_flash()
        _consume_flash()  # 第二次不应有副作用
        assert "_flash_message" not in st.session_state


# ═══════════════════════  AppTest 页面测试  ═══════════════════════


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


class TestProjectWorkspacePage:
    def test_empty(self):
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

    def test_list(self):
        at = AppTest.from_string(_pw_script())
        at.run()
        assert not at.exception

    def test_error(self):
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

    def test_invalid_uuid(self):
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
