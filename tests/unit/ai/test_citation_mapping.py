"""Citation 映射测试。"""

from __future__ import annotations

from uuid import uuid4

import pytest

from reqpilot.application.ai.citation_mapping import (
    CitationCatalog,
    CitationHandle,
)
from reqpilot.application.ai.errors import (
    CrossProjectCitationError,
    CrossRunCitationError,
    DuplicateCitationHandleError,
    InvalidCitationHandleError,
    UnknownCitationHandleError,
)
from reqpilot.domain.evidence.entity import Evidence


def _make_evidence(**kw) -> Evidence:
    defaults = dict(
        project_id=uuid4(),
        review_run_id=uuid4(),
        document_id=uuid4(),
        document_version_id=uuid4(),
        chunk_id=uuid4(),
        chunk_index=0,
        text_snapshot="evidence text",
        reference_snapshot="ref",
        source_type="pdf",
    )
    defaults.update(kw)
    return Evidence(**defaults)


class TestCitationHandle:
    def test_e1_valid(self) -> None:
        h = CitationHandle("E1")
        assert h.value == "E1"

    def test_e99_valid(self) -> None:
        h = CitationHandle("E99")
        assert h.value == "E99"

    def test_e0_invalid(self) -> None:
        with pytest.raises(InvalidCitationHandleError):
            CitationHandle("E0")

    def test_empty_invalid(self) -> None:
        with pytest.raises(InvalidCitationHandleError):
            CitationHandle("")

    def test_format_invalid(self) -> None:
        with pytest.raises(InvalidCitationHandleError):
            CitationHandle("F1")

    def test_long_handle_invalid(self) -> None:
        with pytest.raises(InvalidCitationHandleError):
            CitationHandle("E12345678901")

    def test_hashable(self) -> None:
        s = {CitationHandle("E1"), CitationHandle("E2"), CitationHandle("E1")}
        assert len(s) == 2


class TestCitationCatalog:
    def test_from_evidence_list(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev1 = _make_evidence(project_id=pid, review_run_id=rid, text_snapshot="text A")
        ev2 = _make_evidence(project_id=pid, review_run_id=rid, text_snapshot="text B")
        catalog = CitationCatalog.from_evidence_list([ev1, ev2], pid, rid)
        assert len(catalog) == 2
        assert catalog.bindings[0].handle.value == "E1"
        assert catalog.bindings[1].handle.value == "E2"

    def test_stable_order(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev1 = _make_evidence(project_id=pid, review_run_id=rid, text_snapshot="A")
        ev2 = _make_evidence(project_id=pid, review_run_id=rid, text_snapshot="B")
        catalog = CitationCatalog.from_evidence_list([ev1, ev2], pid, rid)
        assert catalog.bindings[0].text_snapshot == "A"
        assert catalog.bindings[1].text_snapshot == "B"

    def test_duplicate_evidence_id_rejected(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid)
        with pytest.raises(ValueError, match="重复"):
            CitationCatalog.from_evidence_list([ev, ev], pid, rid)

    def test_cross_project_rejected(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=uuid4(), review_run_id=rid)
        with pytest.raises(CrossProjectCitationError):
            CitationCatalog.from_evidence_list([ev], pid, rid)

    def test_cross_run_rejected(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=uuid4())
        with pytest.raises(CrossRunCitationError):
            CitationCatalog.from_evidence_list([ev], pid, rid)

    def test_resolve(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid)
        catalog = CitationCatalog.from_evidence_list([ev], pid, rid)
        binding = catalog.resolve(CitationHandle("E1"))
        assert binding.evidence_id == ev.id

    def test_resolve_unknown(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid)
        catalog = CitationCatalog.from_evidence_list([ev], pid, rid)
        with pytest.raises(UnknownCitationHandleError):
            catalog.resolve(CitationHandle("E99"))

    def test_resolve_handles(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev1 = _make_evidence(project_id=pid, review_run_id=rid)
        ev2 = _make_evidence(project_id=pid, review_run_id=rid)
        catalog = CitationCatalog.from_evidence_list([ev1, ev2], pid, rid)
        bindings = catalog.resolve_handles([CitationHandle("E2"), CitationHandle("E1")])
        assert bindings[0].evidence_id == ev2.id
        assert bindings[1].evidence_id == ev1.id

    def test_resolve_handles_duplicate(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid)
        catalog = CitationCatalog.from_evidence_list([ev], pid, rid)
        with pytest.raises(DuplicateCitationHandleError):
            catalog.resolve_handles([CitationHandle("E1"), CitationHandle("E1")])

    def test_prompt_view_no_uuids(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid, text_snapshot="用户必须支持邮箱登录")
        catalog = CitationCatalog.from_evidence_list([ev], pid, rid)
        view = catalog.prompt_view()
        assert "[E1]" in view
        assert "用户必须支持邮箱登录" in view
        assert str(pid) not in view
        assert str(ev.id) not in view
