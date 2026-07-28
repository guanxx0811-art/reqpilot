"""Phase 6-I1 组件渲染测试。"""

from __future__ import annotations

from streamlit.testing.v1 import AppTest


def _ev_card_script(**overrides):
    kw = dict(
        rank=1,
        reference="prd.pdf v1 p3",
        text="system shall respond in 2s.",
        chunk_id="00000000-0000-0000-0000-000000000099",
        document_id="00000000-0000-0000-0000-000000000098",
        document_version_id="00000000-0000-0000-0000-000000000097",
        source_type="paragraph",
        chunk_index=3,
        page_number=3,
        slide_number=None,
        sheet_name=None,
        cell_range=None,
        heading_path=("Perf",),
        score=0.92,
        score_type="rerank",
    )
    kw.update(overrides)
    return f"""
import streamlit as st
from apps.web.api_client import EvidenceInfo
from apps.web.components.evidence_card import evidence_card
from uuid import UUID

ev = EvidenceInfo(
    rank={kw["rank"]}, reference="{kw["reference"]}", text="{kw["text"]}",
    chunk_id=UUID("{kw["chunk_id"]}"),
    document_id=UUID("{kw["document_id"]}"),
    document_version_id=UUID("{kw["document_version_id"]}"),
    source_type="{kw["source_type"]}", chunk_index={kw["chunk_index"]},
    page_number={kw["page_number"]}, slide_number={kw["slide_number"]},
    sheet_name={kw["sheet_name"]}, cell_range={kw["cell_range"]},
    heading_path={kw["heading_path"]}, score={kw["score"]}, score_type="{kw["score_type"]}",
)
evidence_card(ev)
"""


def _wf_script(status, review, human, code="None"):
    return f"""
import streamlit as st
from apps.web.api_client import WorkflowStatusInfo
from apps.web.components.workflow_status import workflow_status_badge
from uuid import UUID

info = WorkflowStatusInfo(
    workflow_execution_id=UUID("00000000-0000-0000-0000-000000000099"),
    workflow_status="{status}", review_run_status="{review}",
    requires_human_review={human}, decision_id=None, safe_error_code={code},
)
workflow_status_badge(info)
"""


class TestEvidenceCard:
    def test_renders(self):
        at = AppTest.from_string(_ev_card_script())
        at.run()
        assert not at.exception

    def test_hides_chunk_id(self):
        at = AppTest.from_string(_ev_card_script())
        at.run()
        assert "00000000-0000-0000-0000-000000000099" not in str(at.main)

    def test_hides_document_id(self):
        at = AppTest.from_string(_ev_card_script())
        at.run()
        assert "00000000-0000-0000-0000-000000000098" not in str(at.main)

    def test_hides_document_version_id(self):
        at = AppTest.from_string(_ev_card_script())
        at.run()
        assert "00000000-0000-0000-0000-000000000097" not in str(at.main)

    def test_renders_with_locations(self):
        at = AppTest.from_string(
            _ev_card_script(
                page_number=5,
                slide_number=None,
                sheet_name=None,
                heading_path=("Auth", "Login"),
            )
        )
        at.run()
        assert not at.exception


class TestWorkflowStatus:
    def test_queued(self):
        at = AppTest.from_string(_wf_script("queued", "pending", "False"))
        at.run()
        assert not at.exception

    def test_running(self):
        at = AppTest.from_string(_wf_script("running", "running", "False"))
        at.run()
        assert not at.exception

    def test_awaiting_human(self):
        at = AppTest.from_string(_wf_script("awaiting_human", "awaiting_review", "True"))
        at.run()
        assert not at.exception

    def test_completed(self):
        at = AppTest.from_string(_wf_script("completed", "completed", "False"))
        at.run()
        assert not at.exception

    def test_failed(self):
        at = AppTest.from_string(_wf_script("failed", "failed", "False", '"ERR_CODE"'))
        at.run()
        assert not at.exception

    def test_unknown(self):
        at = AppTest.from_string(_wf_script("unknown_xyz", "unknown", "False"))
        at.run()
        assert not at.exception

    def test_hides_wf_execution_id(self):
        at = AppTest.from_string(_wf_script("completed", "completed", "False"))
        at.run()
        assert "00000000-0000-0000-0000-000000000099" not in str(at.main)


class TestLoading:
    def test_context_manager_works(self):
        from apps.web.components.loading_states import show_loading

        with show_loading("test"):
            pass

    def test_apptest_spinner(self):
        at = AppTest.from_string("""
import streamlit as st
from apps.web.components.loading_states import show_loading
with show_loading("loading..."):
    st.write("done")
""")
        at.run()
        assert not at.exception
