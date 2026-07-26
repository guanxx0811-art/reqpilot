"""RRF 融合单元测试。"""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from reqpilot.application.retrieval.fusion import reciprocal_rank_fusion
from reqpilot.domain.errors import ValidationError
from reqpilot.domain.retrieval import ScoredChunk


def _scored(
    chunk_id: UUID,
    project_id: UUID,
    document_id: UUID,
    document_version_id: UUID,
    chunk_index: int = 0,
    text: str = "hello",
    score: float = 0.9,
) -> ScoredChunk:
    return ScoredChunk(
        project_id=project_id,
        document_id=document_id,
        document_version_id=document_version_id,
        chunk_id=chunk_id,
        chunk_index=chunk_index,
        text=text,
        source_type="paragraph",
        char_count=len(text),
        score=score,
    )


def _uuids() -> tuple[UUID, UUID, UUID, UUID]:
    return uuid4(), uuid4(), uuid4(), uuid4()


def test_dense_only() -> None:
    pid, did, vid, cid = _uuids()
    sc = _scored(cid, pid, did, vid)
    out = reciprocal_rank_fusion([sc], [], limit=10)
    assert len(out) == 1
    assert out[0].chunk_id == cid
    assert out[0].score == pytest.approx(1.0 / 61.0)


def test_sparse_only() -> None:
    pid, did, vid, cid = _uuids()
    sc = _scored(cid, pid, did, vid)
    out = reciprocal_rank_fusion([], [sc], limit=10)
    assert len(out) == 1
    assert out[0].chunk_id == cid


def test_overlap_accumulates() -> None:
    pid, did, vid, cid = _uuids()
    sc = _scored(cid, pid, did, vid)
    out = reciprocal_rank_fusion([sc], [sc], limit=10)
    assert len(out) == 1
    expected = 1.0 / 61.0 + 1.0 / 61.0
    assert out[0].score == pytest.approx(expected)


def test_dedup_by_chunk_id() -> None:
    pid, did, vid, cid1, cid2 = (*_uuids(), uuid4())
    sc1 = _scored(cid1, pid, did, vid, text="aaa")
    sc2 = _scored(cid2, pid, did, vid, text="bbb")
    out = reciprocal_rank_fusion([sc1, sc2], [sc1], limit=10)
    assert len(out) == 2
    # sc1 appears in both lists → higher fused score
    assert out[0].chunk_id == cid1


def test_limit() -> None:
    pid, did, vid = _uuids()[:3]
    scored = [_scored(uuid4(), pid, did, vid, text=f"c{i}") for i in range(5)]
    out = reciprocal_rank_fusion(scored, [], limit=2)
    assert len(out) == 2


def test_rrf_formula_correct() -> None:
    pid, did, vid, cid = _uuids()
    sc = _scored(cid, pid, did, vid)
    # rank=1, k=60 → 1/(60+1) = 1/61
    out = reciprocal_rank_fusion([sc], [], rrf_k=60, limit=10)
    assert out[0].score == pytest.approx(1.0 / 61.0)


def test_custom_rrf_k() -> None:
    pid, did, vid, cid = _uuids()
    sc = _scored(cid, pid, did, vid)
    out = reciprocal_rank_fusion([sc], [], rrf_k=10, limit=10)
    assert out[0].score == pytest.approx(1.0 / 11.0)


def test_invalid_rrf_k_zero() -> None:
    with pytest.raises(ValueError):
        reciprocal_rank_fusion([], [], rrf_k=0)


def test_invalid_rrf_k_bool() -> None:
    with pytest.raises(ValueError):
        reciprocal_rank_fusion([], [], rrf_k=True)  # type: ignore[arg-type]


def test_invalid_limit_zero() -> None:
    with pytest.raises(ValueError):
        reciprocal_rank_fusion([], [], limit=0)


def test_invalid_limit_bool() -> None:
    with pytest.raises(ValueError):
        reciprocal_rank_fusion([], [], limit=True)  # type: ignore[arg-type]


def test_duplicate_chunk_id_in_same_list_rejected() -> None:
    pid, did, vid, cid = _uuids()
    sc = _scored(cid, pid, did, vid)
    with pytest.raises(ValidationError):
        reciprocal_rank_fusion([sc, sc], [])


def test_metadata_conflict_rejected() -> None:
    pid, did, vid, cid = _uuids()
    a = _scored(cid, pid, did, vid, text="aaa")
    b = _scored(cid, pid, did, vid, text="bbb")
    with pytest.raises(ValidationError):
        reciprocal_rank_fusion([a], [b])


def test_input_not_mutated() -> None:
    pid, did, vid, cid = _uuids()
    sc = _scored(cid, pid, did, vid, score=0.95)
    original_score = sc.score
    reciprocal_rank_fusion([sc], [])
    assert sc.score == original_score


def test_deterministic_tie_break() -> None:
    pid, did, vid, cid1, cid2 = (
        uuid4(),
        uuid4(),
        uuid4(),
        UUID("00000000-0000-0000-0000-000000000001"),
        UUID("00000000-0000-0000-0000-000000000002"),
    )
    # Two chunks with same score in same rank position → tie-break by chunk_id
    sc1 = _scored(cid1, pid, did, vid, text="a", score=0.5)
    sc2 = _scored(cid2, pid, did, vid, text="b", score=0.5)
    out = reciprocal_rank_fusion([sc1, sc2], [], limit=10)
    assert out[0].chunk_id == cid1  # smaller UUID string
