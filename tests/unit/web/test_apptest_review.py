"""Phase 6-I2 Review AppTest — 独立文件隔离 + 控件断言。"""

from __future__ import annotations

from uuid import UUID

from streamlit.testing.v1 import AppTest

_PID = UUID("00000000-0000-0000-0000-000000000001")
_RID = UUID("00000000-0000-0000-0000-000000000002")
_WID = UUID("00000000-0000-0000-0000-000000000003")


class TestAiReviewFull:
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
        # 页面说明当前后端限制
        all_text = str(at)
        assert "ReviewRun" in all_text or "review_run" in all_text.lower()
        # ReviewRun ID text_input 存在
        assert len(at.text_input) >= 1
        # 入队按钮存在
        assert len(at.button) >= 1


class TestHumanReviewFull:
    def test_awaiting_human(self):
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
        # decision form 存在（带 form 的 radio 和 submit button）
        assert len(at.radio) >= 1
        # button 存在（刷新状态或检索）
        assert len(at.button) >= 1
        # status 元素存在
        assert len(at.metric) >= 1
