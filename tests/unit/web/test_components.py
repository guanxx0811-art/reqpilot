"""Phase 6-I1 组件渲染测试 — 使用元素 value 断言文本。"""

from __future__ import annotations

from streamlit.testing.v1 import AppTest


def _visible_text(at) -> str:
    """收集所有可见文本用于断言。"""
    parts: list[str] = []
    for cap in at.caption:
        parts.append(cap.value or "")
    for md in at.markdown:
        parts.append(md.value or "")
    for info in at.info:
        parts.append(info.value or "")
    for warn in at.warning:
        parts.append(warn.value or "")
    for err in at.error:
        parts.append(err.value or "")
    for succ in at.success:
        parts.append(succ.value or "")
    for met in at.metric:
        parts.append(met.value or "")
    return " ".join(parts)


class TestEvidenceCard:
    def _at(self, **overrides):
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
        return AppTest.from_string(f"""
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
""")

    def test_renders_reference(self):
        at = self._at()
        at.run()
        assert not at.exception
        assert "prd.pdf v1 p3" in _visible_text(at)

    def test_renders_text(self):
        at = self._at()
        at.run()
        assert "system shall respond in 2s" in _visible_text(at)

    def test_renders_score(self):
        at = self._at()
        at.run()
        vt = _visible_text(at)
        assert "0.92" in vt
        assert "RERANK" in vt

    def test_renders_page_number(self):
        at = self._at(page_number=5)
        at.run()
        assert "第 5 页" in _visible_text(at)

    def test_renders_heading_path(self):
        at = self._at(heading_path=("Auth", "Login"))
        at.run()
        vt = _visible_text(at)
        assert "Auth" in vt
        assert "Login" in vt

    def test_hides_chunk_id(self):
        at = self._at()
        at.run()
        vt = _visible_text(at) + str(at.main)
        assert "00000000-0000-0000-0000-000000000099" not in vt

    def test_hides_document_id(self):
        at = self._at()
        at.run()
        vt = _visible_text(at) + str(at.main)
        assert "00000000-0000-0000-0000-000000000098" not in vt

    def test_hides_doc_version_id(self):
        at = self._at()
        at.run()
        vt = _visible_text(at) + str(at.main)
        assert "00000000-0000-0000-0000-000000000097" not in vt

    def test_no_embedding_or_prompt(self):
        at = self._at()
        at.run()
        vt = _visible_text(at)
        forbidden = [
            "embedding",
            "prompt",
            "processing_token",
            "lease",
            "generation",
            "worker_id",
            "checkpoint",
        ]
        for term in forbidden:
            assert term not in vt.lower(), f"'{term}' should not appear in Evidence Card"


class TestWorkflowStatus:
    def _at(self, status, review, human, code="None"):
        return AppTest.from_string(f"""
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
""")

    def test_queued_visible(self):
        at = self._at("queued", "pending", "False")
        at.run()
        assert not at.exception
        assert "queued" in _visible_text(at).lower()

    def test_running_visible(self):
        at = self._at("running", "running", "False")
        at.run()
        assert "running" in _visible_text(at).lower()

    def test_awaiting_human_visible(self):
        at = self._at("awaiting_human", "awaiting_review", "True")
        at.run()
        vt = _visible_text(at)
        assert "awaiting_human" in vt.lower()
        # 人工审核提示
        assert "需要人工审核" in vt

    def test_completed_visible(self):
        at = self._at("completed", "completed", "False")
        at.run()
        assert "completed" in _visible_text(at).lower()

    def test_failed_visible(self):
        at = self._at("failed", "failed", "False", '"ERR_CODE"')
        at.run()
        vt = _visible_text(at)
        assert "failed" in vt.lower()
        assert "ERR_CODE" in vt

    def test_unknown_visible(self):
        at = self._at("unknown_xyz", "unknown", "False")
        at.run()
        assert "unknown_xyz" in _visible_text(at)

    def test_hides_wf_execution_id(self):
        at = self._at("completed", "completed", "False")
        at.run()
        vt = _visible_text(at) + str(at.main)
        assert "00000000-0000-0000-0000-000000000099" not in vt

    def test_no_internal_fields(self):
        at = self._at("completed", "completed", "False")
        at.run()
        vt = _visible_text(at)
        forbidden = [
            "processing_token",
            "lease",
            "generation",
            "worker_id",
            "checkpoint",
            "decision_id",
        ]
        for term in forbidden:
            assert term not in vt.lower(), f"'{term}' should not appear in Workflow Status"


class TestLoading:
    def test_context_manager(self):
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
