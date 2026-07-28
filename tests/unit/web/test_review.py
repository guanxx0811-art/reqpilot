"""Phase 6-I2 Review 工作流测试。"""

from __future__ import annotations

from unittest.mock import MagicMock
from uuid import UUID, uuid4

import httpx
import pytest
from streamlit.testing.v1 import AppTest

from apps.web.api_client import (
    ApiError,
    HumanDecisionInfo,
    ReqPilotApiClient,
    UnexpectedResponse,
    WorkflowEnqueueInfo,
    WorkflowStatusInfo,
)

_PID = UUID("00000000-0000-0000-0000-000000000001")
_RID = UUID("00000000-0000-0000-0000-000000000002")
_WID = UUID("00000000-0000-0000-0000-000000000003")


def _fake_client(handler) -> ReqPilotApiClient:
    return ReqPilotApiClient(transport=httpx.MockTransport(handler), base_url="http://t")


def _json(status, body):
    return httpx.Response(status, json=body, headers={"content-type": "application/json"})


def _wf_status_body(**kw):
    return {
        "workflow_execution_id": kw.get("wf_id", str(_WID)),
        "workflow_status": kw.get("ws", "running"),
        "review_run_status": kw.get("rs", "running"),
        "requires_human_review": kw.get("hr", False),
        "decision_id": kw.get("did"),
        "safe_error_code": kw.get("ec"),
    }


# ═══════════════════════  API client  ═══════════════════════


class TestEnqueueWorkflow:
    def test_route(self):
        def h(req):
            assert req.method == "POST"
            assert "/workflow-executions" in str(req.url)
            return _json(
                202, {"workflow_execution_id": str(_WID), "status": "queued", "idempotent": False}
            )

        result = _fake_client(h).enqueue_workflow(_PID, _RID, uuid4())
        assert isinstance(result, WorkflowEnqueueInfo)
        assert result.workflow_execution_id == _WID

    def test_404(self):
        def h(req):
            return _json(404, {"detail": "s"})

        with pytest.raises(ApiError) as e:
            _fake_client(h).enqueue_workflow(_PID, _RID, uuid4())
        assert e.value.http_status == 404
        assert "s" not in e.value.safe_message

    def test_field_missing(self):
        def h(req):
            return _json(202, {"workflow_execution_id": str(_WID)})

        with pytest.raises(UnexpectedResponse):
            _fake_client(h).enqueue_workflow(_PID, _RID, uuid4())

    def test_uuid_invalid(self):
        def h(req):
            return _json(202, {"workflow_execution_id": "bad", "status": "q", "idempotent": False})

        with pytest.raises(UnexpectedResponse):
            _fake_client(h).enqueue_workflow(_PID, _RID, uuid4())

    def test_idempotent_not_bool(self):
        def h(req):
            return _json(
                202, {"workflow_execution_id": str(_WID), "status": "q", "idempotent": "yes"}
            )

        with pytest.raises(UnexpectedResponse):
            _fake_client(h).enqueue_workflow(_PID, _RID, uuid4())


class TestGetWorkflowStatus:
    def test_route(self):
        def h(req):
            assert req.method == "GET"
            return _json(200, _wf_status_body(ws="awaiting_human", rs="awaiting_review", hr=True))

        result = _fake_client(h).get_workflow_status(_PID, _RID, _WID)
        assert isinstance(result, WorkflowStatusInfo)
        assert result.workflow_status == "awaiting_human"
        assert result.requires_human_review is True

    def test_404(self):
        def h(req):
            return _json(404, {"detail": "x"})

        with pytest.raises(ApiError):
            _fake_client(h).get_workflow_status(_PID, _RID, _WID)

    def test_requires_human_review_not_bool(self):
        def h(req):
            return _json(200, _wf_status_body(hr="yes"))

        with pytest.raises(UnexpectedResponse):
            _fake_client(h).get_workflow_status(_PID, _RID, _WID)


class TestSubmitDecision:
    def test_route_and_body(self):
        import json

        def h(req):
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

        result = _fake_client(h).submit_decision(_PID, _RID, _WID, uuid4(), "approve")
        assert isinstance(result, HumanDecisionInfo)
        assert result.decision == "approve"

    def test_409(self):
        def h(req):
            return _json(409, {"detail": "c"})

        with pytest.raises(ApiError) as e:
            _fake_client(h).submit_decision(_PID, _RID, _WID, uuid4(), "approve")
        assert e.value.http_status == 409

    def test_422(self):
        def h(req):
            return _json(422, {"detail": "b"})

        with pytest.raises(ApiError) as e:
            _fake_client(h).submit_decision(_PID, _RID, _WID, uuid4(), "approve")
        assert e.value.http_status == 422


# ═══════════════════════  production handlers  ═══════════════════════


class TestProcessEnqueueSubmission:
    def test_success(self):
        import streamlit as st

        from apps.web.pages.ai_review import _process_enqueue_submission

        mock_api = MagicMock(spec=ReqPilotApiClient)
        mock_api.enqueue_workflow.return_value = WorkflowEnqueueInfo(
            workflow_execution_id=_WID, status="queued", idempotent=False
        )
        mock_rerun = MagicMock()
        st.session_state.pop("enqueue_submitted", None)

        result = _process_enqueue_submission(mock_api, _PID, _RID, rerun=mock_rerun)
        assert result is True
        mock_api.enqueue_workflow.assert_called_once()
        mock_rerun.assert_called_once()
        assert st.session_state.get("enqueue_submitted") is False
        assert st.session_state.get("current_workflow_execution_id") == str(_WID)

    def test_api_error_no_rerun(self):
        import streamlit as st

        from apps.web.pages.ai_review import _process_enqueue_submission

        mock_api = MagicMock(spec=ReqPilotApiClient)
        mock_api.enqueue_workflow.side_effect = ApiError(503, "bad")
        mock_rerun = MagicMock()

        result = _process_enqueue_submission(mock_api, _PID, _RID, rerun=mock_rerun)
        assert result is False
        mock_rerun.assert_not_called()
        assert st.session_state.get("enqueue_submitted") is False


class TestProcessDecisionSubmission:
    def test_success(self):
        import streamlit as st

        from apps.web.pages.human_review import _process_decision_submission

        mock_api = MagicMock(spec=ReqPilotApiClient)
        mock_api.submit_decision.return_value = HumanDecisionInfo(
            decision_id=uuid4(),
            submission_id=uuid4(),
            decision="approve",
            idempotent=False,
            workflow_status="completed",
        )
        mock_rerun = MagicMock()
        st.session_state.pop("decision_submitted", None)

        result = _process_decision_submission(
            mock_api, _PID, _RID, _WID, "approve", "ok", rerun=mock_rerun
        )
        assert result is True
        mock_api.submit_decision.assert_called_once()
        mock_rerun.assert_called_once()
        assert st.session_state.get("decision_submitted") is False

    def test_409_no_rerun(self):
        import streamlit as st

        from apps.web.pages.human_review import _process_decision_submission

        mock_api = MagicMock(spec=ReqPilotApiClient)
        mock_api.submit_decision.side_effect = ApiError(409, "conflict")
        mock_rerun = MagicMock()

        result = _process_decision_submission(
            mock_api, _PID, _RID, _WID, "approve", None, rerun=mock_rerun
        )
        assert result is False
        mock_rerun.assert_not_called()
        assert st.session_state.get("decision_submitted") is False


# ═══════════════════════  AppTest page  ═══════════════════════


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

    def test_backend_blocked(self):
        at = AppTest.from_string(f"""
import streamlit as st
from apps.web.pages.requirement_registry import run
st.session_state["current_project_id"] = "{_PID}"
run()
""")
        at.run()
        assert not at.exception
        assert len(at.warning) >= 1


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

    def test_backend_blocked(self):
        at = AppTest.from_string(f"""
import streamlit as st
from apps.web.pages.evaluation_dashboard import run
st.session_state["current_project_id"] = "{_PID}"
run()
""")
        at.run()
        assert not at.exception
        assert len(at.warning) >= 1
