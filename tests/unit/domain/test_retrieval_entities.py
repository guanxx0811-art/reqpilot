"""检索领域值对象单元测试。"""

from __future__ import annotations

import dataclasses
import math
from uuid import UUID, uuid4

import pytest

from reqpilot.domain.retrieval import (
    EvidenceCandidate,
    RetrievalQuery,
    ScoredChunk,
    SparseVector,
)


def _uuids() -> tuple[UUID, UUID, UUID, UUID]:
    return uuid4(), uuid4(), uuid4(), uuid4()


def _scored(**overrides: object) -> ScoredChunk:
    pid, did, vid, cid = _uuids()
    base: dict[str, object] = {
        "project_id": pid,
        "document_id": did,
        "document_version_id": vid,
        "chunk_id": cid,
        "chunk_index": 0,
        "text": "hello world",
        "source_type": "pdf",
        "char_count": 11,
        "score": 0.875,
    }
    base.update(overrides)
    return ScoredChunk(**base)  # type: ignore[arg-type]


# --- RetrievalQuery ---


def test_query_ok_strips_text() -> None:
    pid = uuid4()
    q = RetrievalQuery(project_id=pid, text="  需求 A  ", limit=5)
    assert q.project_id == pid
    assert q.text == "需求 A"
    assert q.limit == 5


def test_query_default_limit() -> None:
    q = RetrievalQuery(project_id=uuid4(), text="x")
    assert q.limit >= 1


def test_query_empty_text_rejected() -> None:
    with pytest.raises(ValueError):
        RetrievalQuery(project_id=uuid4(), text="   ")
    with pytest.raises(ValueError):
        RetrievalQuery(project_id=uuid4(), text="")


def test_query_limit_must_be_positive() -> None:
    with pytest.raises(ValueError):
        RetrievalQuery(project_id=uuid4(), text="x", limit=0)
    with pytest.raises(ValueError):
        RetrievalQuery(project_id=uuid4(), text="x", limit=-3)


def test_query_limit_bool_rejected() -> None:
    with pytest.raises(ValueError):
        RetrievalQuery(project_id=uuid4(), text="x", limit=True)  # type: ignore[arg-type]


def test_query_immutable() -> None:
    q = RetrievalQuery(project_id=uuid4(), text="x")
    with pytest.raises(dataclasses.FrozenInstanceError):
        q.text = "y"  # type: ignore[misc]


# --- SparseVector ---


def test_sparse_ok() -> None:
    sv = SparseVector(indices=[3, 1, 2], values=[0.1, 0.2, 0.3])
    assert sv.indices == (3, 1, 2)
    assert sv.values == (0.1, 0.2, 0.3)
    assert not sv.is_empty


def test_sparse_empty_allowed() -> None:
    sv = SparseVector(indices=[], values=[])
    assert sv.indices == ()
    assert sv.values == ()
    assert sv.is_empty


def test_sparse_length_mismatch_rejected() -> None:
    with pytest.raises(ValueError):
        SparseVector(indices=[1, 2], values=[0.1])


def test_sparse_duplicate_index_rejected() -> None:
    with pytest.raises(ValueError):
        SparseVector(indices=[1, 1], values=[0.1, 0.2])


def test_sparse_negative_index_rejected() -> None:
    with pytest.raises(ValueError):
        SparseVector(indices=[-1, 2], values=[0.1, 0.2])


def test_sparse_nan_value_rejected() -> None:
    with pytest.raises(ValueError):
        SparseVector(indices=[1], values=[math.nan])


def test_sparse_inf_value_rejected() -> None:
    with pytest.raises(ValueError):
        SparseVector(indices=[1], values=[math.inf])


def test_sparse_bool_rejected() -> None:
    with pytest.raises(ValueError):
        SparseVector(indices=[True], values=[0.1])  # type: ignore[list-item]
    with pytest.raises(ValueError):
        SparseVector(indices=[1], values=[True])  # type: ignore[list-item]


def test_sparse_immutable() -> None:
    sv = SparseVector(indices=[1], values=[0.1])
    with pytest.raises(dataclasses.FrozenInstanceError):
        sv.indices = (2,)  # type: ignore[misc]


# --- ScoredChunk ---


def test_scored_ok_and_traceability() -> None:
    pid, did, vid, cid = _uuids()
    s = ScoredChunk(
        project_id=pid,
        document_id=did,
        document_version_id=vid,
        chunk_id=cid,
        chunk_index=2,
        text="hello world",
        source_type="pdf",
        char_count=11,
        score=0.9,
        page_number=3,
        heading_path=["intro", "scope"],
    )
    assert s.project_id == pid
    assert s.document_id == did
    assert s.document_version_id == vid
    assert s.chunk_id == cid
    assert s.chunk_index == 2
    assert s.score == 0.9
    assert s.page_number == 3
    assert s.heading_path == ("intro", "scope")


def test_scored_nan_score_rejected() -> None:
    with pytest.raises(ValueError):
        _scored(score=math.nan)


def test_scored_inf_score_rejected() -> None:
    with pytest.raises(ValueError):
        _scored(score=math.inf)


def test_scored_bool_score_rejected() -> None:
    with pytest.raises(ValueError):
        _scored(score=True)  # type: ignore[arg-type]


def test_scored_char_count_mismatch_rejected() -> None:
    with pytest.raises(ValueError):
        _scored(text="hello", char_count=99)


def test_scored_empty_text_rejected() -> None:
    with pytest.raises(ValueError):
        _scored(text="   ", char_count=3)


def test_scored_negative_chunk_index_rejected() -> None:
    with pytest.raises(ValueError):
        _scored(chunk_index=-1, char_count=11)


def test_scored_page_number_zero_rejected() -> None:
    with pytest.raises(ValueError):
        _scored(page_number=0)


def test_scored_immutable() -> None:
    s = _scored()
    with pytest.raises(dataclasses.FrozenInstanceError):
        s.score = 0.1  # type: ignore[misc]


def test_scored_heading_path_list_normalized() -> None:
    s = _scored(heading_path=["a", "b"])
    assert isinstance(s.heading_path, tuple)
    assert s.heading_path == ("a", "b")


# --- EvidenceCandidate ---


def test_evidence_ok_and_trace_chunk() -> None:
    s = _scored()
    ev = EvidenceCandidate(chunk=s, reference="  a.pdf · 第3页  ")
    assert ev.chunk is s
    assert ev.reference == "a.pdf · 第3页"


def test_evidence_empty_reference_rejected() -> None:
    with pytest.raises(ValueError):
        EvidenceCandidate(chunk=_scored(), reference="   ")


def test_evidence_immutable() -> None:
    ev = EvidenceCandidate(chunk=_scored(), reference="ref")
    with pytest.raises(dataclasses.FrozenInstanceError):
        ev.reference = "x"  # type: ignore[misc]


# --- RetrievalQuery scope ---


def test_query_default_scope_empty() -> None:
    q = RetrievalQuery(project_id=uuid4(), text="test")
    assert q.document_version_ids == ()


def test_query_single_version_ok() -> None:
    vid = uuid4()
    q = RetrievalQuery(project_id=uuid4(), text="test", document_version_ids=(vid,))
    assert q.document_version_ids == (vid,)


def test_query_multi_version_ok() -> None:
    v1, v2 = uuid4(), uuid4()
    q = RetrievalQuery(project_id=uuid4(), text="test", document_version_ids=(v1, v2))
    assert q.document_version_ids == (v1, v2)


def test_query_scope_order_preserved() -> None:
    v1, v2, v3 = uuid4(), uuid4(), uuid4()
    q = RetrievalQuery(project_id=uuid4(), text="test", document_version_ids=(v1, v2, v3))
    assert q.document_version_ids == (v1, v2, v3)


def test_query_scope_duplicate_rejected() -> None:
    vid = uuid4()
    with pytest.raises(ValueError, match="重复"):
        RetrievalQuery(project_id=uuid4(), text="test", document_version_ids=(vid, vid))


def test_query_scope_str_element_rejected() -> None:
    with pytest.raises(ValueError, match="UUID"):
        RetrievalQuery(project_id=uuid4(), text="test", document_version_ids=("not-uuid",))  # type: ignore[arg-type]


def test_query_scope_int_element_rejected() -> None:
    with pytest.raises(ValueError, match="UUID"):
        RetrievalQuery(project_id=uuid4(), text="test", document_version_ids=(1,))  # type: ignore[arg-type]


def test_query_scope_none_element_rejected() -> None:
    with pytest.raises(ValueError, match="UUID"):
        RetrievalQuery(project_id=uuid4(), text="test", document_version_ids=(None,))  # type: ignore[arg-type]


def test_query_scope_whole_none_rejected() -> None:
    with pytest.raises(ValueError, match="tuple"):
        RetrievalQuery(project_id=uuid4(), text="test", document_version_ids=None)  # type: ignore[arg-type]


def test_query_three_field_backward_compat() -> None:
    q = RetrievalQuery(project_id=uuid4(), text="test", limit=5)
    assert q.limit == 5
    assert q.document_version_ids == ()


def test_query_scope_frozen() -> None:
    q = RetrievalQuery(project_id=uuid4(), text="test")
    with pytest.raises(dataclasses.FrozenInstanceError):
        q.document_version_ids = (uuid4(),)  # type: ignore[misc]
