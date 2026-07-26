"""EvidenceSelector 单元测试与组合测试。

纯 Python，不访问 PostgreSQL、Qdrant 或外部服务。
"""

from __future__ import annotations

import math
from uuid import UUID, uuid4

import pytest

from reqpilot.application.retrieval.evidence_selector import (
    DEFAULT_EVIDENCE_MAX_CHARS,
    DEFAULT_EVIDENCE_MAX_ITEMS,
    EvidenceSelector,
    build_evidence_reference,
)
from reqpilot.application.retrieval.fusion import reciprocal_rank_fusion
from reqpilot.domain.errors import ValidationError
from reqpilot.domain.retrieval import EvidenceCandidate, ScoredChunk


def _uuids(n: int = 4) -> tuple[UUID, ...]:
    return tuple(uuid4() for _ in range(n))


def _scored(
    chunk_id: UUID | None = None,
    project_id: UUID | None = None,
    document_id: UUID | None = None,
    document_version_id: UUID | None = None,
    chunk_index: int = 0,
    text: str = "hello world",
    char_count: int | None = None,
    score: float = 0.02,
    source_type: str = "paragraph",
    page_number: int | None = None,
    slide_number: int | None = None,
    sheet_name: str | None = None,
    cell_range: str | None = None,
    heading_path: tuple[str, ...] = (),
    source_metadata: dict[str, object] | None = None,
) -> ScoredChunk:
    return ScoredChunk(
        project_id=project_id or uuid4(),
        document_id=document_id or uuid4(),
        document_version_id=document_version_id or uuid4(),
        chunk_id=chunk_id or uuid4(),
        chunk_index=chunk_index,
        text=text,
        source_type=source_type,
        char_count=char_count if char_count is not None else len(text),
        score=score,
        page_number=page_number,
        slide_number=slide_number,
        sheet_name=sheet_name,
        cell_range=cell_range,
        heading_path=heading_path,
        source_metadata=source_metadata or {},
    )


# ==================================================================
# 构造参数校验
# ==================================================================


class TestConstructor:
    def test_defaults_are_valid(self) -> None:
        sel = EvidenceSelector()
        assert sel.max_items == DEFAULT_EVIDENCE_MAX_ITEMS
        assert sel.max_chars == DEFAULT_EVIDENCE_MAX_CHARS
        assert sel.min_score is None

    def test_custom_params_are_valid(self) -> None:
        sel = EvidenceSelector(max_items=5, max_chars=2000, min_score=0.005)
        assert sel.max_items == 5
        assert sel.max_chars == 2000
        assert sel.min_score == 0.005

    def test_min_score_none_is_valid(self) -> None:
        sel = EvidenceSelector(min_score=None)
        assert sel.min_score is None

    def test_min_score_zero_is_valid(self) -> None:
        sel = EvidenceSelector(min_score=0.0)
        assert sel.min_score == 0.0

    # --- max_items ---

    def test_max_items_zero_rejected(self) -> None:
        with pytest.raises(ValueError, match="max_items"):
            EvidenceSelector(max_items=0)

    def test_max_items_negative_rejected(self) -> None:
        with pytest.raises(ValueError, match="max_items"):
            EvidenceSelector(max_items=-1)

    def test_max_items_bool_rejected(self) -> None:
        with pytest.raises(ValueError, match="max_items"):
            EvidenceSelector(max_items=True)  # type: ignore[arg-type]

    def test_max_items_float_rejected(self) -> None:
        with pytest.raises(ValueError, match="max_items"):
            EvidenceSelector(max_items=3.5)  # type: ignore[arg-type]

    # --- max_chars ---

    def test_max_chars_zero_rejected(self) -> None:
        with pytest.raises(ValueError, match="max_chars"):
            EvidenceSelector(max_chars=0)

    def test_max_chars_negative_rejected(self) -> None:
        with pytest.raises(ValueError, match="max_chars"):
            EvidenceSelector(max_chars=-100)

    def test_max_chars_bool_rejected(self) -> None:
        with pytest.raises(ValueError, match="max_chars"):
            EvidenceSelector(max_chars=True)  # type: ignore[arg-type]

    def test_max_chars_float_rejected(self) -> None:
        with pytest.raises(ValueError, match="max_chars"):
            EvidenceSelector(max_chars=100.5)  # type: ignore[arg-type]

    # --- min_score ---

    def test_min_score_negative_rejected(self) -> None:
        with pytest.raises(ValueError, match="min_score"):
            EvidenceSelector(min_score=-0.1)

    def test_min_score_bool_rejected(self) -> None:
        with pytest.raises(ValueError, match="min_score"):
            EvidenceSelector(min_score=True)  # type: ignore[arg-type]

    def test_min_score_nan_rejected(self) -> None:
        with pytest.raises(ValueError, match="min_score"):
            EvidenceSelector(min_score=math.nan)

    def test_min_score_infinity_rejected(self) -> None:
        with pytest.raises(ValueError, match="min_score"):
            EvidenceSelector(min_score=math.inf)

    def test_min_score_string_rejected(self) -> None:
        with pytest.raises(ValueError, match="min_score"):
            EvidenceSelector(min_score="0.5")  # type: ignore[arg-type]


# ==================================================================
# 基础选择
# ==================================================================


class TestBasicSelection:
    def test_empty_input_returns_empty_list(self) -> None:
        sel = EvidenceSelector()
        assert sel.select([]) == []

    def test_single_candidate_returns_one_evidence(self) -> None:
        sel = EvidenceSelector()
        sc = _scored(text="hello world")
        result = sel.select([sc])
        assert len(result) == 1
        assert isinstance(result[0], EvidenceCandidate)

    def test_output_chunk_is_original_scored_chunk(self) -> None:
        sel = EvidenceSelector()
        sc = _scored(text="hello world")
        result = sel.select([sc])
        assert result[0].chunk is sc

    def test_unsorted_input_sorted_by_score_desc(self) -> None:
        sel = EvidenceSelector(max_items=5)
        a = _scored(score=0.01, text="low")
        b = _scored(score=0.03, text="high")
        c = _scored(score=0.02, text="mid")
        result = sel.select([a, b, c])
        scores = [r.chunk.score for r in result]
        assert scores == [0.03, 0.02, 0.01]

    def test_tie_break_by_chunk_id_string_asc(self) -> None:
        sel = EvidenceSelector(max_items=5)
        cid_a = UUID("00000000-0000-0000-0000-000000000001")
        cid_b = UUID("00000000-0000-0000-0000-000000000002")
        a = _scored(chunk_id=cid_a, score=0.02, text="a")
        b = _scored(chunk_id=cid_b, score=0.02, text="b")
        result = sel.select([b, a])
        assert result[0].chunk.chunk_id == cid_a
        assert result[1].chunk.chunk_id == cid_b

    def test_input_objects_not_mutated(self) -> None:
        sel = EvidenceSelector()
        sc = _scored(score=0.02, text="original")
        original_score = sc.score
        original_text = sc.text
        sel.select([sc])
        assert sc.score == original_score
        assert sc.text == original_text

    def test_same_input_deterministic_output(self) -> None:
        sel = EvidenceSelector(max_items=3)
        scs = [_scored(score=0.01 + i * 0.005, text=f"t{i}") for i in range(5)]
        result1 = sel.select(scs)
        result2 = sel.select(scs)
        assert [r.chunk.chunk_id for r in result1] == [r.chunk.chunk_id for r in result2]
        assert [r.reference for r in result1] == [r.reference for r in result2]


# ==================================================================
# 输入校验（数据损坏）
# ==================================================================


class TestInputValidation:
    def test_non_scored_chunk_element_rejected(self) -> None:
        sel = EvidenceSelector()
        with pytest.raises(ValidationError, match="ScoredChunk"):
            sel.select(["not a chunk"])  # type: ignore[list-item]

    def test_duplicate_chunk_id_rejected(self) -> None:
        sel = EvidenceSelector()
        cid = uuid4()
        a = _scored(chunk_id=cid, text="first")
        b = _scored(chunk_id=cid, text="second")
        with pytest.raises(ValidationError, match="重复"):
            sel.select([a, b])

    def test_string_input_rejected(self) -> None:
        sel = EvidenceSelector()
        with pytest.raises(ValidationError, match="序列"):
            sel.select("not a list")  # type: ignore[arg-type]


# ==================================================================
# Threshold
# ==================================================================


class TestThreshold:
    def test_score_above_threshold_kept(self) -> None:
        sel = EvidenceSelector(min_score=0.01, max_items=10)
        sc = _scored(score=0.02, text="good")
        result = sel.select([sc])
        assert len(result) == 1

    def test_score_equal_to_threshold_kept(self) -> None:
        sel = EvidenceSelector(min_score=0.02, max_items=10)
        sc = _scored(score=0.02, text="exact")
        result = sel.select([sc])
        assert len(result) == 1

    def test_score_below_threshold_excluded(self) -> None:
        sel = EvidenceSelector(min_score=0.03, max_items=10)
        sc = _scored(score=0.02, text="low")
        result = sel.select([sc])
        assert len(result) == 0

    def test_threshold_filters_all_returns_empty(self) -> None:
        sel = EvidenceSelector(min_score=0.99, max_items=10)
        scs = [_scored(score=0.01 + i * 0.001, text=f"t{i}") for i in range(3)]
        result = sel.select(scs)
        assert result == []

    def test_min_score_none_no_filtering(self) -> None:
        sel = EvidenceSelector(min_score=None, max_items=10)
        scs = [_scored(score=0.0001, text=f"t{i}") for i in range(3)]
        result = sel.select(scs)
        assert len(result) == 3

    def test_min_score_zero_no_effect_on_positive_scores(self) -> None:
        sel = EvidenceSelector(min_score=0.0, max_items=10)
        sc = _scored(score=0.001, text="low")
        result = sel.select([sc])
        assert len(result) == 1


# ==================================================================
# 去重
# ==================================================================


class TestDedup:
    def test_same_source_and_text_dedup_keeps_highest_score(self) -> None:
        sel = EvidenceSelector(max_items=10)
        pid, did, vid = uuid4(), uuid4(), uuid4()
        a = _scored(
            project_id=pid,
            document_id=did,
            document_version_id=vid,
            text="hello world",
            score=0.02,
            page_number=1,
        )
        b = _scored(
            project_id=pid,
            document_id=did,
            document_version_id=vid,
            text="hello world",
            score=0.03,
            page_number=1,
        )
        result = sel.select([a, b])
        assert len(result) == 1
        assert result[0].chunk.score == 0.03

    def test_case_difference_treated_as_duplicate(self) -> None:
        sel = EvidenceSelector(max_items=10)
        pid, did, vid = uuid4(), uuid4(), uuid4()
        a = _scored(
            project_id=pid,
            document_id=did,
            document_version_id=vid,
            text="Hello World",
            score=0.03,
            page_number=1,
        )
        b = _scored(
            project_id=pid,
            document_id=did,
            document_version_id=vid,
            text="hello world",
            score=0.02,
            page_number=1,
        )
        result = sel.select([a, b])
        assert len(result) == 1
        assert result[0].chunk.score == 0.03

    def test_fullwidth_halfwidth_difference_treated_as_duplicate(self) -> None:
        sel = EvidenceSelector(max_items=10)
        pid, did, vid = uuid4(), uuid4(), uuid4()
        a = _scored(
            project_id=pid,
            document_id=did,
            document_version_id=vid,
            text="ＡＢＣ",
            score=0.03,
            page_number=1,
        )
        b = _scored(
            project_id=pid,
            document_id=did,
            document_version_id=vid,
            text="ABC",
            score=0.02,
            page_number=1,
        )
        result = sel.select([a, b])
        assert len(result) == 1

    def test_whitespace_difference_treated_as_duplicate(self) -> None:
        sel = EvidenceSelector(max_items=10)
        pid, did, vid = uuid4(), uuid4(), uuid4()
        a = _scored(
            project_id=pid,
            document_id=did,
            document_version_id=vid,
            text="hello   world",
            score=0.03,
            page_number=1,
        )
        b = _scored(
            project_id=pid,
            document_id=did,
            document_version_id=vid,
            text="hello world",
            score=0.02,
            page_number=1,
        )
        result = sel.select([a, b])
        assert len(result) == 1

    def test_punctuation_difference_not_deduped(self) -> None:
        sel = EvidenceSelector(max_items=10)
        pid, did, vid = uuid4(), uuid4(), uuid4()
        a = _scored(
            project_id=pid,
            document_id=did,
            document_version_id=vid,
            text="hello, world!",
            score=0.03,
            page_number=1,
        )
        b = _scored(
            project_id=pid,
            document_id=did,
            document_version_id=vid,
            text="hello world",
            score=0.02,
            page_number=1,
        )
        result = sel.select([a, b])
        assert len(result) == 2

    def test_same_document_different_page_not_deduped(self) -> None:
        sel = EvidenceSelector(max_items=10)
        pid, did, vid = uuid4(), uuid4(), uuid4()
        a = _scored(
            project_id=pid,
            document_id=did,
            document_version_id=vid,
            text="hello world",
            page_number=1,
            score=0.03,
        )
        b = _scored(
            project_id=pid,
            document_id=did,
            document_version_id=vid,
            text="hello world",
            page_number=2,
            score=0.02,
        )
        result = sel.select([a, b])
        assert len(result) == 2

    def test_same_document_different_slide_not_deduped(self) -> None:
        sel = EvidenceSelector(max_items=10)
        pid, did, vid = uuid4(), uuid4(), uuid4()
        a = _scored(
            project_id=pid,
            document_id=did,
            document_version_id=vid,
            text="hello",
            slide_number=1,
            score=0.03,
        )
        b = _scored(
            project_id=pid,
            document_id=did,
            document_version_id=vid,
            text="hello",
            slide_number=3,
            score=0.02,
        )
        result = sel.select([a, b])
        assert len(result) == 2

    def test_same_document_different_sheet_not_deduped(self) -> None:
        sel = EvidenceSelector(max_items=10)
        pid, did, vid = uuid4(), uuid4(), uuid4()
        a = _scored(
            project_id=pid,
            document_id=did,
            document_version_id=vid,
            text="data",
            sheet_name="Sheet1",
            score=0.03,
        )
        b = _scored(
            project_id=pid,
            document_id=did,
            document_version_id=vid,
            text="data",
            sheet_name="Sheet2",
            score=0.02,
        )
        result = sel.select([a, b])
        assert len(result) == 2

    def test_different_version_same_text_not_deduped(self) -> None:
        sel = EvidenceSelector(max_items=10)
        pid, did = uuid4(), uuid4()
        vid_a = uuid4()
        vid_b = uuid4()
        a = _scored(
            project_id=pid,
            document_id=did,
            document_version_id=vid_a,
            text="hello world",
            page_number=1,
            score=0.03,
        )
        b = _scored(
            project_id=pid,
            document_id=did,
            document_version_id=vid_b,
            text="hello world",
            page_number=1,
            score=0.02,
        )
        result = sel.select([a, b])
        assert len(result) == 2

    def test_different_document_same_text_not_deduped(self) -> None:
        sel = EvidenceSelector(max_items=10)
        pid = uuid4()
        did_a = uuid4()
        did_b = uuid4()
        vid_a = uuid4()
        vid_b = uuid4()
        # 不同 document → 应有不同 document_version_id
        a = _scored(
            project_id=pid,
            document_id=did_a,
            document_version_id=vid_a,
            text="hello",
            page_number=1,
            score=0.03,
        )
        b = _scored(
            project_id=pid,
            document_id=did_b,
            document_version_id=vid_b,
            text="hello",
            page_number=1,
            score=0.02,
        )
        result = sel.select([a, b])
        assert len(result) == 2

    def test_dedup_keeps_highest_score(self) -> None:
        sel = EvidenceSelector(max_items=10)
        pid, did, vid = uuid4(), uuid4(), uuid4()
        a = _scored(
            project_id=pid,
            document_id=did,
            document_version_id=vid,
            text="same",
            page_number=1,
            score=0.01,
        )
        b = _scored(
            project_id=pid,
            document_id=did,
            document_version_id=vid,
            text="same",
            page_number=1,
            score=0.05,
        )
        c = _scored(
            project_id=pid,
            document_id=did,
            document_version_id=vid,
            text="same",
            page_number=1,
            score=0.03,
        )
        result = sel.select([a, b, c])
        assert len(result) == 1
        assert result[0].chunk.score == 0.05

    def test_dedup_same_score_keeps_smaller_chunk_id(self) -> None:
        sel = EvidenceSelector(max_items=10)
        pid, did, vid = uuid4(), uuid4(), uuid4()
        cid_a = UUID("00000000-0000-0000-0000-000000000002")
        cid_b = UUID("00000000-0000-0000-0000-000000000001")
        a = _scored(
            project_id=pid,
            document_id=did,
            chunk_id=cid_a,
            document_version_id=vid,
            text="same",
            page_number=1,
            score=0.02,
        )
        b = _scored(
            project_id=pid,
            document_id=did,
            chunk_id=cid_b,
            document_version_id=vid,
            text="same",
            page_number=1,
            score=0.02,
        )
        result = sel.select([a, b])
        assert len(result) == 1
        assert result[0].chunk.chunk_id == cid_b

    def test_dedup_key_same_but_project_id_conflict_raises(self) -> None:
        sel = EvidenceSelector(max_items=10)
        vid = uuid4()
        a = _scored(
            project_id=uuid4(), document_version_id=vid, text="same", page_number=1, score=0.03
        )
        b = _scored(
            project_id=uuid4(), document_version_id=vid, text="same", page_number=1, score=0.02
        )
        with pytest.raises(ValidationError, match="project_id"):
            sel.select([a, b])

    def test_dedup_key_same_but_document_id_conflict_raises(self) -> None:
        sel = EvidenceSelector(max_items=10)
        pid = uuid4()
        vid = uuid4()
        a = _scored(
            project_id=pid,
            document_id=uuid4(),
            document_version_id=vid,
            text="same",
            page_number=1,
            score=0.03,
        )
        b = _scored(
            project_id=pid,
            document_id=uuid4(),
            document_version_id=vid,
            text="same",
            page_number=1,
            score=0.02,
        )
        with pytest.raises(ValidationError, match="document_id"):
            sel.select([a, b])


# ==================================================================
# Top-K / max_items
# ==================================================================


class TestMaxItems:
    def test_more_candidates_than_max_items_truncates(self) -> None:
        sel = EvidenceSelector(max_items=2)
        scs = [_scored(score=0.02, text=f"t{i}") for i in range(5)]
        result = sel.select(scs)
        assert len(result) == 2

    def test_fewer_candidates_than_max_items_returns_all(self) -> None:
        sel = EvidenceSelector(max_items=10)
        scs = [_scored(score=0.02, text=f"t{i}") for i in range(3)]
        result = sel.select(scs)
        assert len(result) == 3

    def test_max_items_applied_after_dedup(self) -> None:
        sel = EvidenceSelector(max_items=1)
        pid, did, vid = uuid4(), uuid4(), uuid4()
        a = _scored(
            project_id=pid,
            document_id=did,
            document_version_id=vid,
            text="same",
            page_number=1,
            score=0.03,
        )
        b = _scored(
            project_id=pid,
            document_id=did,
            document_version_id=vid,
            text="same",
            page_number=1,
            score=0.02,
        )
        c = _scored(
            project_id=pid,
            document_id=did,
            document_version_id=vid,
            text="other",
            page_number=1,
            score=0.01,
        )
        result = sel.select([a, b, c])
        assert len(result) == 1
        assert result[0].chunk.text == "same"

    def test_max_items_applied_after_threshold(self) -> None:
        sel = EvidenceSelector(min_score=0.02, max_items=1)
        scs = [_scored(score=0.01 + i * 0.01, text=f"t{i}") for i in range(5)]
        result = sel.select(scs)
        assert len(result) == 1
        assert result[0].chunk.score >= 0.02


# ==================================================================
# Character budget
# ==================================================================


class TestCharBudget:
    def test_single_candidate_exactly_equals_max_chars(self) -> None:
        sel = EvidenceSelector(max_chars=5, max_items=10)
        sc = _scored(text="hello", char_count=5)
        result = sel.select([sc])
        assert len(result) == 1

    def test_single_candidate_one_char_over_budget_returns_empty(self) -> None:
        sel = EvidenceSelector(max_chars=5, max_items=10)
        sc = _scored(text="hello!", char_count=6)
        result = sel.select([sc])
        assert result == []

    def test_multi_candidate_cumulative_exactly_equals_budget(self) -> None:
        sel = EvidenceSelector(max_chars=10, max_items=10)
        a = _scored(text="hello", char_count=5, score=0.03)
        b = _scored(text="world", char_count=5, score=0.02)
        result = sel.select([a, b])
        assert len(result) == 2

    def test_multi_candidate_cumulative_exceeds_budget_skips_last(self) -> None:
        sel = EvidenceSelector(max_chars=10, max_items=10)
        a = _scored(text="hello", char_count=5, score=0.03)
        b = _scored(text="world!", char_count=6, score=0.02)
        result = sel.select([a, b])
        assert len(result) == 1
        assert result[0].chunk.text == "hello"

    def test_high_score_long_skipped_low_score_short_accepted(self) -> None:
        sel = EvidenceSelector(max_chars=10, max_items=10)
        long_text = _scored(text="a" * 15, char_count=15, score=0.05)
        short_text = _scored(text="bb", char_count=2, score=0.01)
        result = sel.select([long_text, short_text])
        assert len(result) == 1
        assert result[0].chunk.text == "bb"

    def test_all_candidates_over_budget_returns_empty(self) -> None:
        sel = EvidenceSelector(max_chars=3, max_items=10)
        scs = [_scored(text=f"long{i}", char_count=5, score=0.02) for i in range(3)]
        result = sel.select(scs)
        assert result == []

    def test_total_char_count_never_exceeds_max_chars(self) -> None:
        sel = EvidenceSelector(max_chars=50, max_items=100)
        scs = [_scored(text=f"chunk-{i:02d}", char_count=8, score=0.02) for i in range(20)]
        result = sel.select(scs)
        total = sum(r.chunk.char_count for r in result)
        assert total <= 50

    def test_stops_when_max_items_reached_even_if_budget_remains(self) -> None:
        sel = EvidenceSelector(max_items=2, max_chars=1000)
        scs = [_scored(text=f"t{i}", char_count=2, score=0.02) for i in range(10)]
        result = sel.select(scs)
        assert len(result) == 2

    def test_no_text_truncation(self) -> None:
        sel = EvidenceSelector(max_chars=5, max_items=10)
        sc = _scored(text="hello", char_count=5)
        result = sel.select([sc])
        assert result[0].chunk.text == "hello"
        assert len(result[0].chunk.text) == 5

    def test_budget_skip_does_not_modify_score(self) -> None:
        sel = EvidenceSelector(max_chars=10, max_items=10)
        long_text = _scored(text="a" * 15, char_count=15, score=0.05)
        short_text = _scored(text="bb", char_count=2, score=0.01)
        sel.select([long_text, short_text])
        assert long_text.score == 0.05
        assert short_text.score == 0.01


# ==================================================================
# Reference 生成
# ==================================================================


class TestReference:
    def test_uses_filename_from_source_metadata(self) -> None:
        sc = _scored(source_metadata={"filename": "requirements.pdf"})
        ref = build_evidence_reference(sc)
        assert "requirements.pdf" in ref
        assert f"version:{sc.document_version_id}" in ref

    def test_no_filename_falls_back_to_document_uuid(self) -> None:
        sc = _scored(source_metadata={})
        ref = build_evidence_reference(sc)
        assert f"document:{sc.document_id}" in ref

    def test_blank_filename_falls_back(self) -> None:
        sc = _scored(source_metadata={"filename": "   "})
        ref = build_evidence_reference(sc)
        assert f"document:{sc.document_id}" in ref

    def test_filename_not_string_falls_back(self) -> None:
        sc = _scored(source_metadata={"filename": 123})  # type: ignore[dict-item]
        ref = build_evidence_reference(sc)
        assert f"document:{sc.document_id}" in ref

    def test_page_number_in_reference(self) -> None:
        sc = _scored(page_number=3)
        ref = build_evidence_reference(sc)
        assert "page:3" in ref

    def test_slide_number_in_reference(self) -> None:
        sc = _scored(slide_number=7)
        ref = build_evidence_reference(sc)
        assert "slide:7" in ref

    def test_sheet_and_cell_in_reference(self) -> None:
        sc = _scored(sheet_name="Requirements", cell_range="A1:D12")
        ref = build_evidence_reference(sc)
        assert "sheet:Requirements" in ref
        assert "cell:A1:D12" in ref

    def test_heading_path_in_reference(self) -> None:
        sc = _scored(heading_path=("intro", "scope"))
        ref = build_evidence_reference(sc)
        assert "heading:intro > scope" in ref

    def test_fallback_to_chunk_index_when_no_position_fields(self) -> None:
        sc = _scored(chunk_index=5)
        ref = build_evidence_reference(sc)
        assert "chunk:5" in ref

    def test_reference_contains_document_version_id(self) -> None:
        sc = _scored()
        ref = build_evidence_reference(sc)
        assert f"version:{sc.document_version_id}" in ref

    def test_multiple_positions_all_included(self) -> None:
        sc = _scored(page_number=2, heading_path=("ch1",))
        ref = build_evidence_reference(sc)
        assert "page:2" in ref
        assert "heading:ch1" in ref

    def test_reference_does_not_contain_score(self) -> None:
        sc = _scored(score=0.99)
        ref = build_evidence_reference(sc)
        assert "0.99" not in ref

    def test_reference_does_not_contain_char_count_or_budget(self) -> None:
        sc = _scored(text="sample evidence here", char_count=20)
        ref = build_evidence_reference(sc)
        # reference 仅包含文档标识和位置，不暴露 budget/char_count 语义
        assert "budget" not in ref.lower()

    def test_reference_is_deterministic(self) -> None:
        sc = _scored(page_number=1)
        ref1 = build_evidence_reference(sc)
        ref2 = build_evidence_reference(sc)
        assert ref1 == ref2

    def test_source_metadata_not_mutated_by_reference(self) -> None:
        meta = {"filename": "doc.pdf"}
        sc = _scored(source_metadata=meta)
        build_evidence_reference(sc)
        assert sc.source_metadata["filename"] == "doc.pdf"


# ==================================================================
# 组合测试：RRF → EvidenceSelector
# ==================================================================


class TestIntegrationWithRRF:
    def test_rrf_output_feeds_into_selector(self) -> None:
        """RRF 融合后的 ScoredChunk 直接传入 EvidenceSelector，端到端验证。"""
        pid = uuid4()
        did = uuid4()
        vid = uuid4()

        def _rrf_chunk(cid: UUID, idx: int, text: str, score: float = 0.9) -> ScoredChunk:
            return ScoredChunk(
                project_id=pid,
                document_id=did,
                document_version_id=vid,
                chunk_id=cid,
                chunk_index=idx,
                text=text,
                source_type="paragraph",
                char_count=len(text),
                score=score,
            )

        cid1, cid2, cid3 = uuid4(), uuid4(), uuid4()
        dense_results = [
            _rrf_chunk(cid1, 0, "系统应支持上传 PDF 文档", 0.95),
            _rrf_chunk(cid2, 1, "检索必须按 project_id 隔离", 0.85),
            _rrf_chunk(cid3, 2, "删除文档时同步清理 Qdrant", 0.80),
        ]
        sparse_results = [
            _rrf_chunk(cid1, 0, "系统应支持上传 PDF 文档", 0.90),
        ]

        # RRF 融合
        fused = reciprocal_rank_fusion(dense_results, sparse_results, rrf_k=60, limit=10)

        # cid1 出现在两路中，已按 chunk_id 去重且分数累加
        assert len(fused) == 3
        # cid1 应排第一（双路贡献）
        assert fused[0].chunk_id == cid1

        # 传入 EvidenceSelector
        sel = EvidenceSelector(max_items=5, max_chars=500)
        evidence = sel.select(fused)

        assert len(evidence) == 3
        # 顺序稳定（按 fused score 降序）
        assert evidence[0].chunk.chunk_id == cid1

        for ev, sc in zip(evidence, fused, strict=True):
            assert ev.chunk is sc
            assert isinstance(ev.reference, str)
            assert len(ev.reference) > 0

    def test_selector_with_rrf_dedup_and_budget(self) -> None:
        """RRF 输出中的重复 chunk（同 version + 同位置 + 同文本）被 Selector 二次去重。"""
        pid = uuid4()
        did = uuid4()
        vid = uuid4()

        def _rrf_chunk(cid: UUID, idx: int, text: str, score: float) -> ScoredChunk:
            return ScoredChunk(
                project_id=pid,
                document_id=did,
                document_version_id=vid,
                chunk_id=cid,
                chunk_index=idx,
                text=text,
                source_type="paragraph",
                char_count=len(text),
                score=score,
                page_number=1,
            )

        # 使用固定 UUID 确保 tie-break 确定性：str(cid_a) < str(cid_b)
        cid_a = UUID("00000000-0000-0000-0000-000000000001")
        cid_b = UUID("00000000-0000-0000-0000-000000000002")
        cid_c = UUID("00000000-0000-0000-0000-000000000003")
        # RRF 已按 chunk_id 去重，所以这里不会有同一 chunk_id 出现两次
        # 但 Selector 的二次去重处理相同 (version + position + text) 的不同 chunk
        dense = [_rrf_chunk(cid_a, 0, "hello world", 0.95)]
        sparse = [_rrf_chunk(cid_b, 0, "hello world", 0.85), _rrf_chunk(cid_c, 1, "unique", 0.80)]

        fused = reciprocal_rank_fusion(dense, sparse, rrf_k=60, limit=10)

        # cid_a 和 cid_b 有相同 version + position + text → Selector 应去重
        # 两者 RRF score 相同，tie-break 按 chunk_id 字符串升序 → cid_a 保留
        sel = EvidenceSelector(max_items=5, max_chars=500)
        evidence = sel.select(fused)
        assert len(evidence) == 2  # hello world 只保留一个 + unique
        assert {ev.chunk.chunk_id for ev in evidence} == {cid_a, cid_c}
