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
        reference_snapshot="reference text",
        source_type="pdf",
    )
    defaults.update(kw)
    return Evidence(**defaults)


class TestCitationHandle:
    def test_e1_valid(self) -> None:
        h = CitationHandle("E1")
        assert h.value == "E1"

    def test_e0_invalid(self) -> None:
        with pytest.raises(InvalidCitationHandleError):
            CitationHandle("E0")

    def test_format_invalid(self) -> None:
        with pytest.raises(InvalidCitationHandleError):
            CitationHandle("F1")


class TestCitationCatalog:
    def test_from_evidence_list(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev1 = _make_evidence(project_id=pid, review_run_id=rid)
        ev2 = _make_evidence(project_id=pid, review_run_id=rid)
        catalog = CitationCatalog.from_evidence_list([ev1, ev2], pid, rid)
        assert len(catalog) == 2
        assert catalog.bindings[0].handle.value == "E1"
        assert catalog.bindings[1].handle.value == "E2"

    def test_duplicate_evidence_rejected(self) -> None:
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
        b = catalog.resolve(CitationHandle("E1"))
        assert b.evidence_id == ev.id

    def test_resolve_unknown(self) -> None:
        pid = uuid4()
        rid = uuid4()
        catalog = CitationCatalog.from_evidence_list(
            [_make_evidence(project_id=pid, review_run_id=rid)], pid, rid
        )
        with pytest.raises(UnknownCitationHandleError):
            catalog.resolve(CitationHandle("E99"))

    def test_resolve_handles_duplicate(self) -> None:
        pid = uuid4()
        rid = uuid4()
        catalog = CitationCatalog.from_evidence_list(
            [_make_evidence(project_id=pid, review_run_id=rid)], pid, rid
        )
        with pytest.raises(DuplicateCitationHandleError):
            catalog.resolve_handles([CitationHandle("E1"), CitationHandle("E1")])

    def test_prompt_item_repr_no_text(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid, text_snapshot="用户登录")
        catalog = CitationCatalog.from_evidence_list([ev], pid, rid)
        r = repr(catalog.prompt_items[0])
        assert "用户登录" not in r

    def test_binding_no_text_fields(self) -> None:
        pid = uuid4()
        rid = uuid4()
        catalog = CitationCatalog.from_evidence_list(
            [_make_evidence(project_id=pid, review_run_id=rid)], pid, rid
        )
        b = catalog.bindings[0]
        assert not hasattr(b, "text_snapshot")

    def test_mismatched_prompt_handle_in_direct_construct(self) -> None:
        """直接构造时 prompt handle 与 binding handle 不一致拒绝。"""
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid)
        catalog = CitationCatalog.from_evidence_list([ev], pid, rid)
        # 尝试构造错位 catalog
        from reqpilot.application.ai.citation_mapping import PromptCitation

        with pytest.raises(ValueError):
            CitationCatalog(
                bindings=catalog.bindings,
                prompt_items=(
                    PromptCitation(
                        handle=CitationHandle("E99"),
                        text_snapshot="x",
                        reference_snapshot="y",
                    ),
                ),
                project_id=pid,
                review_run_id=rid,
            )
