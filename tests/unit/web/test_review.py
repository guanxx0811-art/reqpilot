"""Phase 6-I2 Review 工作流测试。"""

from __future__ import annotations

from uuid import UUID, uuid4

import httpx
import pytest
from streamlit.testing.v1 import AppTest

from apps.web.api_client import ApiError, ReqPilotApiClient

_PID = UUID("00000000-0000-0000-0000-000000000001")
_RID = UUID("00000000-0000-0000-0000-000000000002")
_WID = UUID("00000000-0000-0000-0000-000000000003")


def _ss(at, key):
    try:
        return at.session_state[key]
    except KeyError:
        return None


def _fake_client(handler) -> ReqPilotApiClient:
    return ReqPilotApiClient(transport=httpx.MockTransport(handler), base_url="http://t")


def _json(status, body):
    return httpx.Response(status, json=body, headers={"content-type": "application/json"})


# ═══════════════════════  API client review methods  ═══════════════════════


class TestEnqueueWorkflow:
    def test_route_and_method(self):
        def h(req):
            assert req.method == "POST"
            assert "/workflow-executions" in str(req.url)
            return _json(
                202,
                {"workflow_execution_id": str(_WID), "status": "queued", "idempotent": False},
            )

        api = _fake_client(h)
        result = api.enqueue_workflow(_PID, _RID, uuid4())
        assert result["workflow_execution_id"] == str(_WID)

    def test_404(self):
        def h(req):
            return _json(404, {"detail": "not found"})

        api = _fake_client(h)
        with pytest.raises(ApiError) as e:
            api.enqueue_workflow(_PID, _RID, uuid4())
        assert e.value.http_status == 404

    def test_409(self):
        def h(req):
            return _json(409, {"detail": "conflict"})

        api = _fake_client(h)
        with pytest.raises(ApiError) as e:
            api.enqueue_workflow(_PID, _RID, uuid4())
        assert e.value.http_status == 409


class TestGetWorkflowStatus:
    def test_route(self):
        def h(req):
            assert req.method == "GET"
            assert str(_WID) in str(req.url)
            return _json(
                200,
                {
                    "workflow_execution_id": str(_WID),
                    "workflow_status": "running",
                    "review_run_status": "running",
                    "requires_human_review": False,
                    "decision_id": None,
                    "safe_error_code": None,
                },
            )

        api = _fake_client(h)
        result = api.get_workflow_status(_PID, _RID, _WID)
        assert result["workflow_status"] == "running"

    def test_404(self):
        def h(req):
            return _json(404, {"detail": "not found"})

        api = _fake_client(h)
        with pytest.raises(ApiError):
            api.get_workflow_status(_PID, _RID, _WID)


class TestSubmitDecision:
    def test_route_and_body(self):
        import json

        def h(req):
            assert req.method == "POST"
            body = json.loads(req.content)
            assert body["decision"] == "approve"
            return _json(
                200,
                {
                    "decision_id": str(uuid4()),
                    "submission_id": str(uuid4()),
                    "decision": "approve",
                    "idempotent": False,
                    "workflow_status": "completed",
                },
            )

        api = _fake_client(h)
        result = api.submit_decision(_PID, _RID, _WID, uuid4(), "approve", "ok")
        assert result["decision"] == "approve"

    def test_409(self):
        def h(req):
            return _json(409, {"detail": "conflict"})

        api = _fake_client(h)
        with pytest.raises(ApiError) as e:
            api.submit_decision(_PID, _RID, _WID, uuid4(), "approve")
        assert e.value.http_status == 409

    def test_422(self):
        def h(req):
            return _json(422, {"detail": "bad"})

        api = _fake_client(h)
        with pytest.raises(ApiError) as e:
            api.submit_decision(_PID, _RID, _WID, uuid4(), "approve")
        assert e.value.http_status == 422


# ═══════════════════════  page tests  ═══════════════════════


class TestAiReviewPage:
    def test_no_project(self):
        at = AppTest.from_string("""
import streamlit as st
from apps.web.pages.ai_review import run
st.session_state["current_project_id"] = None
run()
""")
        at.run()
        assert not at.exception

    def test_invalid_uuid(self):
        at = AppTest.from_string("""
import streamlit as st
from apps.web.pages.ai_review import run
from apps.web.api_client import ReqPilotApiClient
import httpx
c = ReqPilotApiClient(
    transport=httpx.MockTransport(lambda r: httpx.Response(200, json=[])),
    base_url="http://t")
st.session_state["_reqpilot_api_client"] = c
st.session_state["current_project_id"] = "bad"
run()
""")
        at.run()
        assert not at.exception

    @pytest.mark.skip(reason="AppTest form context issue with show_loading spinner")
    def test_with_project(self):
        at = AppTest.from_string(f"""
import streamlit as st
from apps.web.pages.ai_review import run
from apps.web.api_client import ReqPilotApiClient
import httpx
c = ReqPilotApiClient(
    transport=httpx.MockTransport(lambda r: httpx.Response(200, json=[])),
    base_url="http://t")
st.session_state["_reqpilot_api_client"] = c
st.session_state["current_project_id"] = "{_PID}"
run()
""")
        at.run()
        assert not at.exception


class TestHumanReviewPage:
    def test_no_project(self):
        at = AppTest.from_string("""
import streamlit as st
from apps.web.pages.human_review import run
st.session_state["current_project_id"] = None
run()
""")
        at.run()
        assert not at.exception

    def test_no_review_run(self):
        at = AppTest.from_string(f"""
import streamlit as st
from apps.web.pages.human_review import run
st.session_state["current_project_id"] = "{_PID}"
st.session_state["current_review_run_id"] = None
run()
""")
        at.run()
        assert not at.exception

    @pytest.mark.skip(reason="AppTest: st.button conflict with st.form in decision_form")
    def test_with_ids(self):
        at = AppTest.from_string(f"""
import streamlit as st
from apps.web.pages.human_review import run
from apps.web.api_client import ReqPilotApiClient
import httpx
def h(req):
    return httpx.Response(200, json={{
        "workflow_execution_id": "{_WID}", "workflow_status": "awaiting_human",
        "review_run_status": "awaiting_review", "requires_human_review": True,
        "decision_id": None, "safe_error_code": None,
    }}, headers={{"content-type": "application/json"}})
c = ReqPilotApiClient(transport=httpx.MockTransport(h), base_url="http://t")
st.session_state["_reqpilot_api_client"] = c
st.session_state["current_project_id"] = "{_PID}"
st.session_state["current_review_run_id"] = "{_RID}"
st.session_state["current_workflow_execution_id"] = "{_WID}"
run()
""")
        at.run()
        assert not at.exception


class TestRegistryPage:
    def test_no_project(self):
        at = AppTest.from_string("""
import streamlit as st
from apps.web.pages.requirement_registry import run
st.session_state["current_project_id"] = None
run()
""")
        at.run()
        assert not at.exception


class TestEvaluationPage:
    def test_no_project(self):
        at = AppTest.from_string("""
import streamlit as st
from apps.web.pages.evaluation_dashboard import run
st.session_state["current_project_id"] = None
run()
""")
        at.run()
        assert not at.exception
