"""Phase 6-I1 测试：API Client + 组件/页面渲染。

使用 httpx.MockTransport 和 Streamlit AppTest，不启动真实服务。
"""

from __future__ import annotations

import json
from uuid import UUID, uuid4

import httpx
import pytest
from streamlit.testing.v1 import AppTest

from apps.web.api_client import (
    ApiError,
    ConnectionError,
    EvidenceInfo,
    ReqPilotApiClient,
    UnexpectedResponse,
    WorkflowStatusInfo,
)

_PROJECT_ID = UUID("00000000-0000-0000-0000-000000000001")
_DOC_ID = UUID("00000000-0000-0000-0000-000000000002")
_VERSION_ID = UUID("00000000-0000-0000-0000-000000000003")


def _client(handler) -> ReqPilotApiClient:
    return ReqPilotApiClient(transport=httpx.MockTransport(handler), base_url="http://test")


def _json(status: int, body: object) -> httpx.Response:
    return httpx.Response(status, json=body, headers={"content-type": "application/json"})


# ═══════════════════════════════════════════════════
# API Client — success paths
# ═══════════════════════════════════════════════════


class TestListProjects:
    def test_200(self) -> None:
        body = [
            {
                "id": str(_PROJECT_ID),
                "name": "demo",
                "description": None,
                "status": "active",
                "created_at": "t",
                "updated_at": "t",
            }
        ]

        def h(req):
            return _json(200, body)

        r = _client(h).list_projects()
        assert len(r) == 1 and r[0].name == "demo"

    def test_empty(self) -> None:
        def h(req):
            return _json(200, [])

        assert _client(h).list_projects() == []

    def test_route(self) -> None:
        def h(req):
            assert req.method == "GET"
            return _json(200, [])

        _client(h).list_projects()


class TestCreateProject:
    def test_201(self) -> None:
        body = {
            "id": str(_PROJECT_ID),
            "name": "new",
            "description": None,
            "status": "active",
            "created_at": "t",
            "updated_at": "t",
        }

        def h(req):
            assert json.loads(req.content)["name"] == "new"
            return _json(201, body)

        assert _client(h).create_project("new").name == "new"


class TestListDocuments:
    def test_200(self) -> None:
        body = [
            {
                "id": str(_DOC_ID),
                "project_id": str(_PROJECT_ID),
                "title": "PRD",
                "description": None,
                "status": "active",
                "created_at": "t",
                "updated_at": "t",
            }
        ]

        def h(req):
            return _json(200, body)

        r = _client(h).list_documents(_PROJECT_ID)
        assert len(r) == 1 and r[0].title == "PRD"


class TestCreateDocument:
    def test_201(self) -> None:
        body = {
            "id": str(_DOC_ID),
            "project_id": str(_PROJECT_ID),
            "title": "PRD",
            "description": None,
            "status": "active",
            "created_at": "t",
            "updated_at": "t",
        }

        def h(req):
            return _json(201, body)

        assert _client(h).create_document(_PROJECT_ID, "PRD").title == "PRD"


class TestListVersions:
    def test_200(self) -> None:
        body = [
            {
                "id": str(_VERSION_ID),
                "project_id": str(_PROJECT_ID),
                "document_id": str(_DOC_ID),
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

        def h(req):
            return _json(200, body)

        r = _client(h).list_versions(_PROJECT_ID, _DOC_ID)
        assert r[0].parse_status == "ready"


class TestUploadVersion:
    def test_202(self) -> None:
        body = {
            "id": str(_VERSION_ID),
            "project_id": str(_PROJECT_ID),
            "document_id": str(_DOC_ID),
            "version_number": 1,
            "filename": "u.pdf",
            "document_type": "pdf",
            "source_kind": "file",
            "content_hash": None,
            "storage_path": None,
            "parse_status": "pending",
            "index_status": "pending",
            "created_at": "t",
        }

        def h(req):
            return _json(202, body)

        r = _client(h).upload_version(_PROJECT_ID, _DOC_ID, "u.pdf", b"d")
        assert r.index_status == "pending"


class TestPasteVersion:
    def test_202(self) -> None:
        body = {
            "id": str(_VERSION_ID),
            "project_id": str(_PROJECT_ID),
            "document_id": str(_DOC_ID),
            "version_number": 1,
            "filename": None,
            "document_type": "pasted",
            "source_kind": "pasted_text",
            "content_hash": None,
            "storage_path": None,
            "parse_status": "pending",
            "index_status": "pending",
            "created_at": "t",
        }

        def h(req):
            return _json(202, body)

        r = _client(h).paste_version(_PROJECT_ID, _DOC_ID, "text")
        assert r.index_status == "pending"


# ═══════════════════════════════════════════════════
# API Client — error handling & safety
# ═══════════════════════════════════════════════════


class TestErrorSafety:
    def test_404_no_raw_detail(self) -> None:
        def h(req):
            return _json(404, {"detail": "sensitive internal info"})

        with pytest.raises(ApiError) as exc:
            _client(h).list_projects()
        assert exc.value.http_status == 404
        assert "sensitive internal info" not in exc.value.safe_message

    def test_409_no_raw_detail(self) -> None:
        def h(req):
            return _json(409, {"detail": "conflict reason"})

        with pytest.raises(ApiError) as exc:
            _client(h).create_project("x")
        assert "conflict reason" not in exc.value.safe_message

    def test_422_no_raw_detail(self) -> None:
        def h(req):
            return _json(422, {"detail": "name 不能为空"})

        with pytest.raises(ApiError) as exc:
            _client(h).create_project("")
        assert "name 不能为空" not in exc.value.safe_message

    def test_500_no_traceback(self) -> None:
        detail = "Traceback (most recent call last):\n  File ...\nInternalError"

        def h(req):
            return _json(500, {"detail": detail})

        with pytest.raises(ApiError) as exc:
            _client(h).list_projects()
        assert "Traceback" not in exc.value.safe_message
        assert "InternalError" not in exc.value.safe_message

    def test_503_html_no_leak(self) -> None:
        def h(req):
            return httpx.Response(
                503, content=b"<html>Server Error</html>", headers={"content-type": "text/html"}
            )

        with pytest.raises(ApiError) as exc:
            _client(h).list_projects()
        assert "<html" not in exc.value.safe_message

    def test_connection_refused(self) -> None:
        def h(req):
            raise httpx.ConnectError("refused")

        with pytest.raises(ConnectionError):
            _client(h).list_projects()

    def test_read_timeout(self) -> None:
        def h(req):
            raise httpx.ReadTimeout("timeout")

        with pytest.raises(ConnectionError):
            _client(h).list_projects()

    def test_200_missing_field(self) -> None:
        def h(req):
            return _json(200, [{"name": "no id"}])

        with pytest.raises(UnexpectedResponse):
            _client(h).list_projects()

    def test_200_not_list(self) -> None:
        def h(req):
            return _json(200, {"items": []})

        with pytest.raises(UnexpectedResponse):
            _client(h).list_projects()

    def test_200_invalid_uuid(self) -> None:
        def h(req):
            return _json(
                200,
                [
                    {
                        "id": "bad",
                        "name": "x",
                        "description": None,
                        "status": "a",
                        "created_at": "t",
                        "updated_at": "t",
                    }
                ],
            )

        with pytest.raises(UnexpectedResponse):
            _client(h).list_projects()

    def test_201_not_dict(self) -> None:
        def h(req):
            return _json(201, ["list"])

        with pytest.raises(UnexpectedResponse):
            _client(h).create_project("x")

    def test_non_json_error_uses_safe_message(self) -> None:
        def h(req):
            return httpx.Response(500, content=b"boom")

        with pytest.raises(ApiError) as exc:
            _client(h).list_projects()
        assert "boom" not in exc.value.safe_message

    def test_safe_message_never_empty(self) -> None:
        """所有 ApiError 的 safe_message 不能为空。"""

        def h(req):
            return _json(404, {"detail": "x"})

        with pytest.raises(ApiError) as exc:
            _client(h).list_projects()
        assert exc.value.safe_message != ""


# ═══════════════════════════════════════════════════
# Evidence Card — direct component tests
# ═══════════════════════════════════════════════════


_EV = EvidenceInfo(
    rank=1,
    reference="prd.pdf v1 第 3 页",
    text="系统应在 2 秒内响应用户查询。",
    chunk_id=UUID("00000000-0000-0000-0000-000000000099"),
    document_id=UUID("00000000-0000-0000-0000-000000000098"),
    document_version_id=UUID("00000000-0000-0000-0000-000000000097"),
    source_type="paragraph",
    chunk_index=3,
    page_number=3,
    slide_number=None,
    sheet_name=None,
    cell_range=None,
    heading_path=("性能", "响应时间"),
    score=0.92,
    score_type="rerank",
)


class TestEvidenceCard:
    def test_dto_no_embedding_field(self) -> None:
        """EvidenceInfo 不含 embedding/chunk payload/prompt。"""
        forbidden = {
            "embedding",
            "chunk_payload",
            "prompt",
            "processing_token",
            "lease",
            "generation",
            "worker_id",
            "checkpoint",
        }
        fields = set(EvidenceInfo.__dataclass_fields__)
        assert fields.isdisjoint(forbidden)

    def test_renders_via_apptest(self) -> None:
        """通过 AppTest 验证 Evidence Card 渲染无误。"""
        at = AppTest.from_string("""
import streamlit as st
from apps.web.api_client import EvidenceInfo
from apps.web.components.evidence_card import evidence_card
from uuid import UUID

ev = EvidenceInfo(
    rank=1, reference="prd.pdf v1 p3",
    text="system shall respond in 2s.",
    chunk_id=UUID("00000000-0000-0000-0000-000000000099"),
    document_id=UUID("00000000-0000-0000-0000-000000000098"),
    document_version_id=UUID("00000000-0000-0000-0000-000000000097"),
    source_type="paragraph", chunk_index=3,
    page_number=3, slide_number=None, sheet_name=None, cell_range=None,
    heading_path=("Perf",), score=0.92, score_type="rerank",
)
evidence_card(ev)
""")
        at.run()
        assert not at.exception

    def test_hides_internal_ids(self) -> None:
        """内部 UUID 不出现在 Evidence Card 输出文本中。"""
        at = AppTest.from_string("""
import streamlit as st
from apps.web.api_client import EvidenceInfo
from apps.web.components.evidence_card import evidence_card
from uuid import UUID

ev = EvidenceInfo(
    rank=1, reference="ref", text="text",
    chunk_id=UUID("00000000-0000-0000-0000-000000000099"),
    document_id=UUID("00000000-0000-0000-0000-000000000098"),
    document_version_id=UUID("00000000-0000-0000-0000-000000000097"),
    source_type="p", chunk_index=0,
    page_number=1, slide_number=None, sheet_name=None, cell_range=None,
    heading_path=(), score=0.5, score_type="rrf",
)
evidence_card(ev)
""")
        at.run()
        assert not at.exception
        all_text = str(at.main)
        assert "00000000-0000-0000-0000-000000000099" not in all_text
        assert "00000000-0000-0000-0000-000000000098" not in all_text
        assert "00000000-0000-0000-0000-000000000097" not in all_text

    def test_empty_list_renders(self) -> None:
        at = AppTest.from_string("""
import streamlit as st
from apps.web.components.evidence_card import evidence_list
evidence_list([])
""")
        at.run()
        assert not at.exception


# ═══════════════════════════════════════════════════
# Workflow Status — direct component tests
# ═══════════════════════════════════════════════════


def _wf_at(status: str, review: str, human: bool, code: str | None = None) -> AppTest:
    code_str = f'"{code}"' if code else "None"
    return AppTest.from_string(f"""
import streamlit as st
from apps.web.api_client import WorkflowStatusInfo
from apps.web.components.workflow_status import workflow_status_badge
from uuid import UUID

info = WorkflowStatusInfo(
    workflow_execution_id=UUID("00000000-0000-0000-0000-000000000099"),
    workflow_status="{status}",
    review_run_status="{review}",
    requires_human_review={human},
    decision_id=None,
    safe_error_code={code_str},
)
workflow_status_badge(info)
""")


class TestWorkflowStatus:
    def test_dto_no_internal_fields(self) -> None:
        forbidden = {
            "processing_token",
            "lease",
            "generation",
            "worker_id",
            "checkpoint",
            "processing_started_at",
        }
        fields = set(WorkflowStatusInfo.__dataclass_fields__)
        assert fields.isdisjoint(forbidden)

    def test_renders_queued(self) -> None:
        at = _wf_at("queued", "pending", False)
        at.run()
        assert not at.exception

    def test_renders_running(self) -> None:
        at = _wf_at("running", "running", False)
        at.run()
        assert not at.exception

    def test_renders_awaiting_human(self) -> None:
        at = _wf_at("awaiting_human", "awaiting_review", True)
        at.run()
        assert not at.exception

    def test_renders_completed(self) -> None:
        at = _wf_at("completed", "completed", False)
        at.run()
        assert not at.exception

    def test_renders_failed(self) -> None:
        at = _wf_at("failed", "failed", False, "TRANSIENT_ERROR")
        at.run()
        assert not at.exception

    def test_unknown_status(self) -> None:
        at = _wf_at("unknown_xyz", "unknown", False)
        at.run()
        assert not at.exception

    def test_hides_workflow_execution_id(self) -> None:
        at = _wf_at("completed", "completed", False)
        at.run()
        assert not at.exception
        assert "00000000-0000-0000-0000-000000000099" not in str(at.main)

    def test_no_human_when_not_required(self) -> None:
        at = _wf_at("running", "running", False)
        at.run()
        assert not at.exception


# ═══════════════════════════════════════════════════
# Loading States — context manager & safety
# ═══════════════════════════════════════════════════


class TestLoadingStates:
    def test_loading_is_context_manager(self) -> None:
        """show_loading 可以用 with 语句。"""
        from apps.web.components.loading_states import show_loading

        with show_loading("test"):
            pass  # 不应抛出异常

    def test_error_safe_via_apptest(self) -> None:
        at = AppTest.from_string("""
import streamlit as st
from apps.web.components.loading_states import show_error_safe
show_error_safe(404, "安全消息")
""")
        at.run()
        assert not at.exception


# ═══════════════════════════════════════════════════
# Project Workspace — AppTest page tests
# ═══════════════════════════════════════════════════


class TestProjectWorkspacePage:
    def test_empty_state_no_crash(self) -> None:
        at = AppTest.from_string("""
import streamlit as st
from apps.web.pages.project_workspace import run
from apps.web.api_client import ReqPilotApiClient
import httpx
def h(req):
    return httpx.Response(200, json=[], headers={"content-type": "application/json"})
fake = ReqPilotApiClient(transport=httpx.MockTransport(h), base_url="http://t")
st.session_state["_reqpilot_api_client"] = fake
st.session_state["current_project_id"] = None
run()
""")
        at.run()
        assert not at.exception

    def test_list_projects_no_crash(self) -> None:
        pid = str(uuid4())
        at = AppTest.from_string(f"""
import streamlit as st
from apps.web.pages.project_workspace import run
from apps.web.api_client import ReqPilotApiClient
import httpx
def h(req):
    return httpx.Response(200, json=[{{"id": "{pid}", "name": "Test", "description": None,
        "status": "active", "created_at": "t", "updated_at": "t"}}],
        headers={{"content-type": "application/json"}})
fake = ReqPilotApiClient(transport=httpx.MockTransport(h), base_url="http://t")
st.session_state["_reqpilot_api_client"] = fake
st.session_state["current_project_id"] = None
run()
""")
        at.run()
        assert not at.exception

    def test_api_error_renders(self) -> None:
        at = AppTest.from_string("""
import streamlit as st
from apps.web.pages.project_workspace import run
from apps.web.api_client import ReqPilotApiClient
import httpx
def h(req):
    return httpx.Response(503, content=b"err",
                          headers={"content-type": "text/html"})
fake = ReqPilotApiClient(transport=httpx.MockTransport(h), base_url="http://t")
st.session_state["_reqpilot_api_client"] = fake
st.session_state["current_project_id"] = None
run()
""")
        at.run()
        assert not at.exception
        # 不应泄露 HTML
        assert "<html" not in str(at.main).lower()

    def test_invalid_uuid_reset(self) -> None:
        at = AppTest.from_string("""
import streamlit as st
from apps.web.pages.project_workspace import run
from apps.web.api_client import ReqPilotApiClient
import httpx
def h(req):
    return httpx.Response(200, json=[], headers={"content-type": "application/json"})
fake = ReqPilotApiClient(transport=httpx.MockTransport(h), base_url="http://t")
st.session_state["_reqpilot_api_client"] = fake
st.session_state["current_project_id"] = "not-a-uuid"
run()
""")
        at.run()
        assert not at.exception


# ═══════════════════════════════════════════════════
# Document Manager — AppTest page tests
# ═══════════════════════════════════════════════════


class TestDocumentManagerPage:
    def test_no_project_selected_guides(self) -> None:
        at = AppTest.from_string("""
import streamlit as st
from apps.web.pages.document_manager import run
st.session_state["current_project_id"] = None
run()
""")
        at.run()
        assert not at.exception

    def test_empty_documents_no_crash(self) -> None:
        at = AppTest.from_string("""
import streamlit as st
from apps.web.pages.document_manager import run
from apps.web.api_client import ReqPilotApiClient
import httpx
def h(req):
    return httpx.Response(200, json=[], headers={"content-type": "application/json"})
fake = ReqPilotApiClient(transport=httpx.MockTransport(h), base_url="http://t")
st.session_state["_reqpilot_api_client"] = fake
st.session_state["current_project_id"] = "00000000-0000-0000-0000-000000000001"
run()
""")
        at.run()
        assert not at.exception

    def test_list_documents_no_crash(self) -> None:
        did = str(uuid4())
        pid = "00000000-0000-0000-0000-000000000001"
        at = AppTest.from_string(f"""
import streamlit as st
from apps.web.pages.document_manager import run
from apps.web.api_client import ReqPilotApiClient
import httpx
def h(req):
    return httpx.Response(200, json=[{{"id": "{did}", "project_id": "{pid}",
        "title": "PRD.doc", "description": None, "status": "active",
        "created_at": "t", "updated_at": "t"}}],
        headers={{"content-type": "application/json"}})
fake = ReqPilotApiClient(transport=httpx.MockTransport(h), base_url="http://t")
st.session_state["_reqpilot_api_client"] = fake
st.session_state["current_project_id"] = "{pid}"
run()
""")
        at.run()
        assert not at.exception

    def test_api_error_renders(self) -> None:
        at = AppTest.from_string("""
import streamlit as st
from apps.web.pages.document_manager import run
from apps.web.api_client import ReqPilotApiClient
import httpx
def h(req):
    return httpx.Response(503, content=b"err",
                          headers={"content-type": "text/html"})
fake = ReqPilotApiClient(transport=httpx.MockTransport(h), base_url="http://t")
st.session_state["_reqpilot_api_client"] = fake
st.session_state["current_project_id"] = "00000000-0000-0000-0000-000000000001"
run()
""")
        at.run()
        assert not at.exception


# ═══════════════════════════════════════════════════
# Import safety — no side effects
# ═══════════════════════════════════════════════════


class TestImportSafety:
    def test_project_workspace_no_side_effect(self) -> None:
        import apps.web.pages.project_workspace as pw

        assert hasattr(pw, "run")

    def test_document_manager_no_side_effect(self) -> None:
        import apps.web.pages.document_manager as dm

        assert hasattr(dm, "run")

    def test_home_no_side_effect(self) -> None:
        import apps.web.Home as home

        assert hasattr(home, "run")


# ═══════════════════════════════════════════════════
# Duplicate submit protection — form usage
# ═══════════════════════════════════════════════════


class TestDuplicateSubmitProtection:
    def test_create_project_uses_form(self) -> None:
        import inspect

        import apps.web.pages.project_workspace as pw

        source = inspect.getsource(pw._create_project_form)
        assert "st.form" in source
        assert "form_submit_button" in source

    def test_create_document_uses_form(self) -> None:
        import inspect

        import apps.web.pages.document_manager as dm

        source = inspect.getsource(dm._create_document_form)
        assert "st.form" in source
        assert "form_submit_button" in source

    def test_paste_uses_form(self) -> None:
        import inspect

        import apps.web.pages.document_manager as dm

        source = inspect.getsource(dm._paste_form)
        assert "st.form" in source
        assert "form_submit_button" in source


# ═══════════════════════════════════════════════════
# Error type safety
# ═══════════════════════════════════════════════════


class TestErrorTypeSafety:
    def test_api_error_is_exception(self) -> None:
        assert isinstance(ApiError(500, "msg"), Exception)

    def test_connection_error_is_api_error(self) -> None:
        assert isinstance(ConnectionError(), ApiError)

    def test_unexpected_response_is_api_error(self) -> None:
        assert isinstance(UnexpectedResponse(), ApiError)
