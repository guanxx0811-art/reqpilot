"""Phase 6-I1 Project Workspace 测试。"""

from __future__ import annotations

from unittest.mock import MagicMock, patch
from uuid import UUID

import pytest
from streamlit.testing.v1 import AppTest

from apps.web.api_client import ApiError, ProjectInfo, ReqPilotApiClient

_PID1 = "00000000-0000-0000-0000-000000000001"
_PID2 = "00000000-0000-0000-0000-000000000002"


def _ss(at, key):
    try:
        return at.session_state[key]
    except KeyError:
        return None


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
        assert st.session_state.get("current_document_id") is None
        assert st.session_state.get("upload_submitted") is None

    def test_safe_parse_uuid(self):
        from apps.web.pages.project_workspace import safe_parse_uuid

        assert safe_parse_uuid(_PID1) == UUID(_PID1)
        assert safe_parse_uuid("bad") is None
        assert safe_parse_uuid(None) is None


class TestPerformCreateProject:
    def test_calls_api_with_params(self):
        """perform_create_project 调用 api.create_project，参数正确。"""
        from apps.web.pages.project_workspace import perform_create_project

        mock_api = MagicMock(spec=ReqPilotApiClient)
        mock_api.create_project.return_value = ProjectInfo(
            id=UUID(_PID1),
            name="TestP",
            description="desc",
            goal=None,
            tags=(),
            status="active",
            created_at="t",
            updated_at="t",
        )

        result = perform_create_project(mock_api, "TestP", "desc")
        mock_api.create_project.assert_called_once_with("TestP", "desc")
        assert isinstance(result, ProjectInfo)
        assert result.name == "TestP"

    def test_exception_propagates(self):
        from apps.web.pages.project_workspace import perform_create_project

        mock_api = MagicMock(spec=ReqPilotApiClient)
        mock_api.create_project.side_effect = ApiError(422, "bad")
        with pytest.raises(ApiError):
            perform_create_project(mock_api, "x", None)


class TestFlash:
    def test_success_calls_st_success(self):
        import streamlit as st

        from apps.web.pages.project_workspace import _consume_flash, _flash

        with patch.object(st, "success") as mock_s:
            _flash("项目「Test」创建成功")
            _consume_flash()
        mock_s.assert_called_once_with("项目「Test」创建成功")

    def test_one_shot(self):
        import streamlit as st

        from apps.web.pages.project_workspace import _consume_flash, _flash

        _flash("msg")
        _consume_flash()
        with patch.object(st, "success") as mock:
            _consume_flash()
        mock.assert_not_called()


class TestLoading:
    def test_list_projects_uses_loading(self):
        from apps.web.pages.project_workspace import run

        mock_api = MagicMock(spec=ReqPilotApiClient)
        mock_api.list_projects.return_value = []
        messages: list[str] = []

        class _Rec:
            def __init__(self, msg: str) -> None:
                messages.append(msg)

            def __enter__(self) -> _Rec:
                return self

            def __exit__(self, *a: object) -> None:
                pass

        with patch("apps.web.pages.project_workspace.show_loading", _Rec):
            run(client=mock_api)
        assert "加载项目列表…" in messages


TWO = [
    {
        "id": _PID1,
        "name": "Alpha",
        "description": None,
        "goal": None,
        "tags": [],
        "status": "active",
        "created_at": "t",
        "updated_at": "t",
    },
    {
        "id": _PID2,
        "name": "Beta",
        "description": "desc",
        "goal": None,
        "tags": [],
        "status": "active",
        "created_at": "t",
        "updated_at": "t",
    },
]


class TestProjectWorkspacePage:
    @pytest.mark.skip(
        reason="Streamlit 1.60 AppTest: st.form inside st.expander is not supported in test harness"
    )
    def test_empty(self):
        at = AppTest.from_string("""
import streamlit as st
from apps.web.pages.project_workspace import run
from apps.web.api_client import ReqPilotApiClient
import httpx
c = ReqPilotApiClient(
    transport=httpx.MockTransport(lambda r: httpx.Response(200, json=[])),
    base_url="http://t")
st.session_state["_reqpilot_api_client"] = c
run()
""")
        at.run()
        assert not at.exception

    @pytest.mark.skip(
        reason="Streamlit 1.60 AppTest: st.form inside st.expander is not supported in test harness"
    )
    def test_list(self):
        at = AppTest.from_string(f"""
import streamlit as st
from apps.web.pages.project_workspace import run
from apps.web.api_client import ReqPilotApiClient
import httpx
c = ReqPilotApiClient(
    transport=httpx.MockTransport(
        lambda r: httpx.Response(200, json={TWO},
            headers={{"content-type": "application/json"}})),
    base_url="http://t")
st.session_state["_reqpilot_api_client"] = c
run()
""")
        at.run()
        assert not at.exception

    def test_error(self):
        at = AppTest.from_string("""
import streamlit as st
from apps.web.pages.project_workspace import run
from apps.web.api_client import ReqPilotApiClient
import httpx
def _h(req):
    return httpx.Response(503, content=b"err",
        headers={"content-type": "text/html"})
c = ReqPilotApiClient(transport=httpx.MockTransport(_h), base_url="http://t")
st.session_state["_reqpilot_api_client"] = c
run()
""")
        at.run()
        assert not at.exception

    @pytest.mark.skip(
        reason="Streamlit 1.60 AppTest: st.form inside st.expander is not supported in test harness"
    )
    def test_invalid_uuid(self):
        at = AppTest.from_string(f"""
import streamlit as st
from apps.web.pages.project_workspace import run
from apps.web.api_client import ReqPilotApiClient
import httpx
c = ReqPilotApiClient(
    transport=httpx.MockTransport(
        lambda r: httpx.Response(200, json={TWO},
            headers={{"content-type": "application/json"}})),
    base_url="http://t")
st.session_state["_reqpilot_api_client"] = c
st.session_state["current_project_id"] = "not-a-uuid"
st.session_state["current_document_id"] = "to-clear"
run()
""")
        at.run()
        assert not at.exception
        assert _ss(at, "current_project_id") is None
        assert _ss(at, "current_document_id") is None

    @pytest.mark.skip(
        reason="Streamlit 1.60 AppTest: st.form inside st.expander is not supported in test harness"
    )
    def test_project_gone(self):
        at = AppTest.from_string(f"""
import streamlit as st
from apps.web.pages.project_workspace import run
from apps.web.api_client import ReqPilotApiClient
import httpx
c = ReqPilotApiClient(
    transport=httpx.MockTransport(
        lambda r: httpx.Response(200, json={TWO},
            headers={{"content-type": "application/json"}})),
    base_url="http://t")
st.session_state["_reqpilot_api_client"] = c
st.session_state["current_project_id"] = "00000000-0000-0000-0000-000000000099"
st.session_state["current_document_id"] = "doc-1"
run()
""")
        at.run()
        assert not at.exception
        assert _ss(at, "current_project_id") is None
        assert _ss(at, "current_document_id") is None
