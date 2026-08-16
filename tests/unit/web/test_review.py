"""Phase 6-I2 Review 完整测试：API 契约 + production handler + 幂等 ID + 状态清理 + AppTest。"""

from __future__ import annotations

from unittest.mock import MagicMock
from uuid import UUID, uuid4

import httpx
import pytest
from streamlit.testing.v1 import AppTest

from apps.web.api_client import (
    ApiError,
    ConnectionError,
    HumanDecisionInfo,
    ReqPilotApiClient,
    UnexpectedResponse,
    WorkflowEnqueueInfo,
)


def _mock_columns(spec):
    """Return correct number of mock columns for any st.columns() call."""
    n = spec if isinstance(spec, int) else len(spec)
    return [MagicMock() for _ in range(n)]


_PID = UUID("00000000-0000-0000-0000-000000000001")
_RID = UUID("00000000-0000-0000-0000-000000000002")
_WID = UUID("00000000-0000-0000-0000-000000000003")


def _fake_client(handler) -> ReqPilotApiClient:
    return ReqPilotApiClient(transport=httpx.MockTransport(handler), base_url="http://t")


def _json(status, body):
    return httpx.Response(status, json=body, headers={"content-type": "application/json"})


# ═══════════ API client contracts ═══════════


class TestSearchEvidence:
    def test_route(self):
        def h(req):
            assert req.method == "POST"
            assert "/retrieval/search" in str(req.url)
            return _json(
                200,
                {
                    "project_id": str(_PID),
                    "original_query": "q",
                    "effective_query": "q",
                    "rewrite_applied": False,
                    "rerank_applied": False,
                    "degradations": [],
                    "evidence": [],
                },
            )

        result = _fake_client(h).search_evidence(_PID, "q")
        assert result.project_id == _PID

    def test_404(self):
        def h(req):
            return _json(404, {"detail": "s"})

        with pytest.raises(ApiError) as e:
            _fake_client(h).search_evidence(_PID, "q")
        assert e.value.http_status == 404
        assert "s" not in e.value.safe_message

    def test_500(self):
        def h(req):
            return _json(500, {"detail": "b"})

        with pytest.raises(ApiError) as e:
            _fake_client(h).search_evidence(_PID, "q")
        assert e.value.http_status == 500
        assert "b" not in e.value.safe_message

    def test_rerank_applied_not_bool(self):
        def h(req):
            return _json(
                200,
                {
                    "project_id": str(_PID),
                    "original_query": "q",
                    "effective_query": "q",
                    "rewrite_applied": False,
                    "rerank_applied": "yes",
                    "degradations": [],
                    "evidence": [],
                },
            )

        with pytest.raises(UnexpectedResponse):
            _fake_client(h).search_evidence(_PID, "q")

    def test_evidence_not_list(self):
        def h(req):
            return _json(
                200,
                {
                    "project_id": str(_PID),
                    "original_query": "q",
                    "effective_query": "q",
                    "rewrite_applied": False,
                    "rerank_applied": False,
                    "degradations": [],
                    "evidence": "bad",
                },
            )

        with pytest.raises(UnexpectedResponse):
            _fake_client(h).search_evidence(_PID, "q")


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

    def test_404(self):
        def h(req):
            return _json(404, {"detail": "s"})

        with pytest.raises(ApiError) as e:
            _fake_client(h).enqueue_workflow(_PID, _RID, uuid4())
        assert e.value.http_status == 404

    def test_500(self):
        def h(req):
            return _json(500, {"detail": "b"})

        with pytest.raises(ApiError) as e:
            _fake_client(h).enqueue_workflow(_PID, _RID, uuid4())
        assert e.value.http_status == 500

    def test_connect_error(self):
        def h(req):
            raise httpx.ConnectError("refused")

        with pytest.raises(ConnectionError):
            _fake_client(h).enqueue_workflow(_PID, _RID, uuid4())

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

        result = _fake_client(h).get_workflow_status(_PID, _RID, _WID)
        assert result.workflow_status == "running"
        assert result.requires_human_review is False

    def test_404(self):
        def h(req):
            return _json(404, {"detail": "x"})

        with pytest.raises(ApiError):
            _fake_client(h).get_workflow_status(_PID, _RID, _WID)

    def test_requires_human_review_not_bool(self):
        def h(req):
            return _json(
                200,
                {
                    "workflow_execution_id": str(_WID),
                    "workflow_status": "r",
                    "review_run_status": "r",
                    "requires_human_review": "yes",
                    "decision_id": None,
                    "safe_error_code": None,
                },
            )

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


# ═══════════ production handlers ═══════════


class TestProcessEnqueueSubmission:
    def _make_api(self):
        m = MagicMock(spec=ReqPilotApiClient)
        m.enqueue_workflow.return_value = WorkflowEnqueueInfo(
            workflow_execution_id=_WID, status="queued", idempotent=False
        )
        return m

    def test_success_full_path(self):
        import streamlit as st

        from apps.web.pages.ai_review import _process_enqueue_submission

        mock_api = self._make_api()
        mock_rerun = MagicMock()
        st.session_state.pop("enqueue_request_id", None)
        st.session_state.pop("enqueue_submitted", None)

        result = _process_enqueue_submission(mock_api, _PID, _RID, rerun=mock_rerun)
        assert result is True
        mock_api.enqueue_workflow.assert_called_once()
        mock_rerun.assert_called_once()
        assert st.session_state.get("enqueue_submitted") is False
        # request_id 成功后已清除
        assert "enqueue_request_id" not in st.session_state
        assert st.session_state.get("current_workflow_execution_id") == str(_WID)

    def test_retry_reuses_request_id(self):
        import streamlit as st

        from apps.web.pages.ai_review import _process_enqueue_submission

        mock_api = self._make_api()
        mock_api.enqueue_workflow.side_effect = ConnectionError("down")
        mock_rerun = MagicMock()
        st.session_state.pop("enqueue_request_id", None)

        # 第一次失败
        result1 = _process_enqueue_submission(mock_api, _PID, _RID, rerun=mock_rerun)
        assert result1 is False
        rid = st.session_state.get("enqueue_request_id")
        assert rid is not None

        # 第二次重试应复用同一 ID
        mock_api.enqueue_workflow.side_effect = None
        mock_api.enqueue_workflow.return_value = WorkflowEnqueueInfo(
            workflow_execution_id=_WID, status="queued", idempotent=False
        )
        result2 = _process_enqueue_submission(mock_api, _PID, _RID, rerun=mock_rerun)
        assert result2 is True
        # 两次调用使用同一个 request_id
        call_args_list = mock_api.enqueue_workflow.call_args_list
        assert len(call_args_list) == 2
        assert call_args_list[0][0][2] == UUID(rid)
        assert call_args_list[1][0][2] == UUID(rid)
        assert "enqueue_request_id" not in st.session_state

    def test_422_clears_request_id(self):
        import streamlit as st

        from apps.web.pages.ai_review import _process_enqueue_submission

        mock_api = MagicMock(spec=ReqPilotApiClient)
        mock_api.enqueue_workflow.side_effect = ApiError(422, "bad")
        mock_rerun = MagicMock()
        st.session_state.pop("enqueue_request_id", None)

        result = _process_enqueue_submission(mock_api, _PID, _RID, rerun=mock_rerun)
        assert result is False
        assert "enqueue_request_id" not in st.session_state

    def test_connection_error_keeps_request_id(self):
        import streamlit as st

        from apps.web.pages.ai_review import _process_enqueue_submission

        mock_api = MagicMock(spec=ReqPilotApiClient)
        mock_api.enqueue_workflow.side_effect = ConnectionError("down")
        mock_rerun = MagicMock()
        st.session_state.pop("enqueue_request_id", None)

        result = _process_enqueue_submission(mock_api, _PID, _RID, rerun=mock_rerun)
        assert result is False
        mock_rerun.assert_not_called()
        assert "enqueue_request_id" in st.session_state

    def test_unexpected_response_keeps_request_id(self):
        import streamlit as st

        from apps.web.pages.ai_review import _process_enqueue_submission

        mock_api = MagicMock(spec=ReqPilotApiClient)
        mock_api.enqueue_workflow.side_effect = UnexpectedResponse("bad")
        mock_rerun = MagicMock()
        st.session_state.pop("enqueue_request_id", None)

        result = _process_enqueue_submission(mock_api, _PID, _RID, rerun=mock_rerun)
        assert result is False
        mock_rerun.assert_not_called()
        assert "enqueue_request_id" in st.session_state

    def test_500_keeps_request_id(self):
        import streamlit as st

        from apps.web.pages.ai_review import _process_enqueue_submission

        mock_api = MagicMock(spec=ReqPilotApiClient)
        mock_api.enqueue_workflow.side_effect = ApiError(500, "boom")
        mock_rerun = MagicMock()
        st.session_state.pop("enqueue_request_id", None)

        result = _process_enqueue_submission(mock_api, _PID, _RID, rerun=mock_rerun)
        assert result is False
        mock_rerun.assert_not_called()
        assert "enqueue_request_id" in st.session_state


class TestProcessDecisionSubmission:
    def _make_api(self):
        m = MagicMock(spec=ReqPilotApiClient)
        m.submit_decision.return_value = HumanDecisionInfo(
            decision_id=uuid4(),
            submission_id=uuid4(),
            decision="approve",
            idempotent=False,
            workflow_status="completed",
        )
        return m

    def test_success_full_path(self):
        import streamlit as st

        from apps.web.pages.human_review import _process_decision_submission

        mock_api = self._make_api()
        mock_rerun = MagicMock()
        st.session_state.pop("decision_submission_id", None)
        st.session_state.pop("decision_submitted", None)

        result = _process_decision_submission(
            mock_api, _PID, _RID, _WID, "approve", "ok", rerun=mock_rerun
        )
        assert result is True
        mock_api.submit_decision.assert_called_once()
        mock_rerun.assert_called_once()
        assert st.session_state.get("decision_submitted") is False
        assert "decision_submission_id" not in st.session_state

    def test_409_no_rerun(self):
        import streamlit as st

        from apps.web.pages.human_review import _process_decision_submission

        mock_api = MagicMock(spec=ReqPilotApiClient)
        mock_api.submit_decision.side_effect = ApiError(409, "conflict")
        mock_rerun = MagicMock()
        st.session_state.pop("decision_submission_id", None)

        result = _process_decision_submission(
            mock_api, _PID, _RID, _WID, "approve", None, rerun=mock_rerun
        )
        assert result is False
        mock_rerun.assert_not_called()
        assert "decision_submission_id" not in st.session_state

    def test_422_clears_submission_id(self):
        import streamlit as st

        from apps.web.pages.human_review import _process_decision_submission

        mock_api = MagicMock(spec=ReqPilotApiClient)
        mock_api.submit_decision.side_effect = ApiError(422, "bad")
        mock_rerun = MagicMock()
        st.session_state.pop("decision_submission_id", None)

        result = _process_decision_submission(
            mock_api, _PID, _RID, _WID, "approve", None, rerun=mock_rerun
        )
        assert result is False
        assert "decision_submission_id" not in st.session_state

    def test_connection_error_keeps_submission_id(self):
        import streamlit as st

        from apps.web.pages.human_review import _process_decision_submission

        mock_api = MagicMock(spec=ReqPilotApiClient)
        mock_api.submit_decision.side_effect = ConnectionError("down")
        mock_rerun = MagicMock()
        st.session_state.pop("decision_submission_id", None)

        result = _process_decision_submission(
            mock_api, _PID, _RID, _WID, "approve", None, rerun=mock_rerun
        )
        assert result is False
        assert "decision_submission_id" in st.session_state

    def test_unexpected_response_keeps_submission_id(self):
        import streamlit as st

        from apps.web.pages.human_review import _process_decision_submission

        mock_api = MagicMock(spec=ReqPilotApiClient)
        mock_api.submit_decision.side_effect = UnexpectedResponse("bad")
        mock_rerun = MagicMock()
        st.session_state.pop("decision_submission_id", None)
        result = _process_decision_submission(
            mock_api, _PID, _RID, _WID, "approve", None, rerun=mock_rerun
        )
        assert result is False
        mock_rerun.assert_not_called()
        assert "decision_submission_id" in st.session_state

    def test_500_keeps_submission_id(self):
        import streamlit as st

        from apps.web.pages.human_review import _process_decision_submission

        mock_api = MagicMock(spec=ReqPilotApiClient)
        mock_api.submit_decision.side_effect = ApiError(500, "boom")
        mock_rerun = MagicMock()
        st.session_state.pop("decision_submission_id", None)
        result = _process_decision_submission(
            mock_api, _PID, _RID, _WID, "approve", None, rerun=mock_rerun
        )
        assert result is False
        mock_rerun.assert_not_called()
        assert "decision_submission_id" in st.session_state


# ═══════════ session_state cleanup ═══════════


class TestSessionStateCleanup:
    def test_project_switch_clears_all_i2_keys(self):
        import streamlit as st

        from apps.web.pages.project_workspace import (
            _PROJECT_SCOPED_KEYS,
            _clear_downstream_state,
        )

        i2_keys = [
            "current_requirement_id",
            "enqueue_request_id",
            "decision_submission_id",
            "ai_review_evidence",
            "human_review_evidence",
            "enqueue_submitted",
            "decision_submitted",
        ]
        for key in i2_keys:
            st.session_state[key] = "test-val"
        _clear_downstream_state()
        for key in i2_keys:
            assert key not in st.session_state, f"{key} should be cleared"
        # 确认所有 _PROJECT_SCOPED_KEYS 都被清理覆盖
        for key in _PROJECT_SCOPED_KEYS:
            st.session_state[key] = "v"
        _clear_downstream_state()
        for key in _PROJECT_SCOPED_KEYS:
            assert key not in st.session_state, f"{key} should be in scoped keys and cleared"


# ═══════════ AppTest ═══════════


class TestStateSync:
    @pytest.fixture(autouse=True)
    def _mock_streamlit_warning(self, monkeypatch):
        """Mock st.warning to avoid ScriptRunContext requirement in test mode."""
        import streamlit as st

        monkeypatch.setattr(st, "warning", lambda msg: None)

    def test_sync_review_run_empty(self):
        import streamlit as st

        from apps.web.pages.ai_review import _sync_selected_review_run

        st.session_state["current_review_run_id"] = str(_RID)
        st.session_state["current_workflow_execution_id"] = str(_WID)
        st.session_state["enqueue_request_id"] = "rid-1"
        result = _sync_selected_review_run([])
        assert result is None
        assert "current_review_run_id" not in st.session_state
        assert "current_workflow_execution_id" not in st.session_state

    def test_sync_review_run_invalid(self):
        import streamlit as st

        from apps.web.pages.ai_review import _sync_selected_review_run

        st.session_state["current_review_run_id"] = str(_RID)
        st.session_state["current_workflow_execution_id"] = str(_WID)
        result = _sync_selected_review_run([])
        assert result is None
        assert "current_review_run_id" not in st.session_state
        assert "current_workflow_execution_id" not in st.session_state

    def test_sync_review_run_same(self):
        import streamlit as st

        from apps.web.api_client import ReviewRunSummaryInfo
        from apps.web.pages.ai_review import _sync_selected_review_run

        rr = ReviewRunSummaryInfo(
            id=_RID,
            project_id=_PID,
            status="completed",
            review_goal=None,
            created_at="2026-01-01",
            updated_at="2026-01-01",
            started_at=None,
            completed_at=None,
        )
        st.session_state["current_review_run_id"] = str(_RID)
        st.session_state["current_workflow_execution_id"] = str(_WID)
        result = _sync_selected_review_run([rr])
        assert result == _RID
        assert st.session_state["current_workflow_execution_id"] == str(_WID)

    def test_sync_review_run_switch(self):
        import streamlit as st

        from apps.web.api_client import ReviewRunSummaryInfo
        from apps.web.pages.ai_review import _sync_selected_review_run

        st.session_state["current_review_run_id"] = str(_RID)
        st.session_state["current_workflow_execution_id"] = str(_WID)
        st.session_state["enqueue_request_id"] = "rid-1"
        new_rid = UUID("00000000-0000-0000-0000-000000000099")
        rr = ReviewRunSummaryInfo(
            id=new_rid,
            project_id=_PID,
            status="completed",
            review_goal=None,
            created_at="2026-01-01",
            updated_at="2026-01-01",
            started_at=None,
            completed_at=None,
        )
        result = _sync_selected_review_run([rr])
        assert result is None  # current id not in list → cleared
        assert "current_review_run_id" not in st.session_state
        assert "current_workflow_execution_id" not in st.session_state

    def test_sync_workflow_empty(self):
        import streamlit as st

        from apps.web.pages.human_review import _sync_selected_review_run

        st.session_state["current_review_run_id"] = str(_WID)
        st.session_state["human_review_evidence"] = "ev"
        result = _sync_selected_review_run([])
        assert result is None
        assert "current_review_run_id" not in st.session_state

    def test_sync_workflow_invalid(self):
        import streamlit as st

        from apps.web.pages.human_review import _sync_selected_review_run

        st.session_state["current_review_run_id"] = str(_WID)
        result = _sync_selected_review_run([])
        assert result is None
        assert "current_review_run_id" not in st.session_state

    def test_sync_workflow_same(self):
        import streamlit as st

        from apps.web.api_client import ReviewRunSummaryInfo
        from apps.web.pages.human_review import _sync_selected_review_run

        rr = ReviewRunSummaryInfo(
            id=_WID,
            project_id=_PID,
            status="completed",
            review_goal=None,
            created_at="2026-01-01",
            updated_at="2026-01-01",
            started_at=None,
            completed_at=None,
        )
        st.session_state["current_review_run_id"] = str(_WID)
        st.session_state["decision_submission_id"] = "sid-1"
        result = _sync_selected_review_run([rr])
        assert result == _WID
        assert st.session_state["decision_submission_id"] == "sid-1"

    def test_sync_workflow_switch(self):
        import streamlit as st

        from apps.web.api_client import ReviewRunSummaryInfo
        from apps.web.pages.human_review import _sync_selected_review_run

        st.session_state["current_review_run_id"] = str(_WID)
        st.session_state["decision_submission_id"] = "sid-1"
        new_wid = UUID("00000000-0000-0000-0000-000000000099")
        rr = ReviewRunSummaryInfo(
            id=new_wid,
            project_id=_PID,
            status="completed",
            review_goal=None,
            created_at="2026-01-01",
            updated_at="2026-01-01",
            started_at=None,
            completed_at=None,
        )
        result = _sync_selected_review_run([rr])
        assert result is None  # current id not in list → cleared
        assert "current_review_run_id" not in st.session_state


class TestRegistryPage:
    def test_no_project(self):
        at = AppTest.from_string("""
import streamlit as st
from apps.web.pages.requirement_registry import run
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

    def test_empty_list_with_fake_client(self):
        from unittest.mock import patch

        import streamlit as st

        from apps.web.api_client import ReqPilotApiClient
        from apps.web.pages.requirement_registry import run

        fake = MagicMock(spec=ReqPilotApiClient)
        fake.list_requirements.return_value = []
        st.session_state["current_project_id"] = str(_PID)
        st.session_state.pop("current_requirement_id", None)
        with (
            patch("apps.web.pages.requirement_registry.render_project_header_card"),
            patch.object(st, "header"),
            patch.object(st, "caption"),
            patch.object(st, "selectbox", return_value="全部"),
            patch.object(st, "columns", side_effect=_mock_columns),
            patch.object(st, "info"),
        ):
            run(client=fake)
        fake.list_requirements.assert_called_once()
        assert st.session_state.get("current_requirement_id") is None

    def test_non_empty_list_with_fake_client(self):
        from unittest.mock import patch

        import streamlit as st

        from apps.web.api_client import ReqPilotApiClient, RequirementSummaryInfo

        fake = MagicMock(spec=ReqPilotApiClient)
        summary = RequirementSummaryInfo(
            id=_RID,
            project_id=_PID,
            origin_key="REQ-001",
            status="draft",
            requirement_type="functional",
            title="登录",
            risk_level="medium",
            current_version=1,
            created_at="t",
        )
        fake.list_requirements.return_value = [summary]
        st.session_state["current_project_id"] = str(_PID)
        st.session_state.pop("current_requirement_id", None)
        from apps.web.pages.requirement_registry import run

        with (
            patch("apps.web.pages.requirement_registry.render_project_header_card"),
            patch.object(st, "header"),
            patch.object(st, "caption"),
            patch.object(st, "selectbox", return_value="全部"),
            patch.object(st, "columns", side_effect=_mock_columns),
            patch.object(st, "container", return_value=MagicMock()),
            patch.object(st, "button", return_value=False),
        ):
            run(client=fake)
        fake.list_requirements.assert_called_once()


class TestEvaluationPage:
    def test_baseline_with_fake_client(self):
        from unittest.mock import patch

        import streamlit as st

        from apps.web.api_client import (
            EvalMetricSet,
            EvaluationBaselineInfo,
            ReqPilotApiClient,
        )

        metrics = EvalMetricSet(
            all_correct_rate=0.9,
            avg_citation_completeness=0.95,
            avg_field_completeness=0.95,
            category_match_rate=0.95,
            human_decision_match_rate=1.0,
            schema_valid_rate=0.95,
        )
        baseline = EvaluationBaselineInfo(
            dataset_version="1.0.0",
            generated_at="t",
            total_cases=22,
            executed_cases=22,
            failed_cases=0,
            real_model_used=False,
            token_usage_available=False,
            token_usage_note="not available",
            recommendation="ready_for_demo",
            aggregate_metrics=metrics,
            configurations=(),
            per_case_results=(),
            errors=(),
        )
        fake = MagicMock(spec=ReqPilotApiClient)
        fake.get_phase7_baseline.return_value = baseline
        st.session_state["current_project_id"] = str(_PID)
        from apps.web.pages.evaluation_dashboard import run

        with (
            patch.object(st, "header"),
            patch.object(st, "caption"),
            patch.object(st, "subheader"),
            patch.object(st, "info"),
            patch.object(st, "columns", side_effect=_mock_columns),
            patch.object(st, "metric"),
            patch.object(st, "dataframe"),
            patch.object(st, "expander", return_value=MagicMock()),
        ):
            run(client=fake)
        fake.get_phase7_baseline.assert_called_once()

    def test_service_unavailable_with_fake_client(self):
        from unittest.mock import patch

        import streamlit as st

        from apps.web.api_client import ApiError, ReqPilotApiClient

        fake = MagicMock(spec=ReqPilotApiClient)
        fake.get_phase7_baseline.side_effect = ApiError(
            http_status=503, safe_message="Phase 7 baseline report 不可用"
        )
        st.session_state["current_project_id"] = str(_PID)
        from apps.web.pages.evaluation_dashboard import run

        with (
            patch.object(st, "header"),
            patch.object(st, "caption"),
            patch.object(st, "error"),
        ):
            run(client=fake)
        fake.get_phase7_baseline.assert_called_once()
