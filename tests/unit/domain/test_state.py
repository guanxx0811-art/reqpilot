"""双状态机转换规则单元测试。"""

from __future__ import annotations

import pytest

from reqpilot.domain.document_versions.state import (
    assert_can_begin_index,
    assert_can_begin_parse,
    assert_index_transition,
    assert_parse_transition,
)
from reqpilot.domain.enums import IndexStatus, ParseStatus
from reqpilot.domain.errors import IllegalStateTransitionError


def test_parse_legal_transitions() -> None:
    for cur, tgt in [
        (ParseStatus.PENDING, ParseStatus.PARSING),
        (ParseStatus.FAILED, ParseStatus.PARSING),
        (ParseStatus.NEEDS_OCR, ParseStatus.PARSING),
        (ParseStatus.READY, ParseStatus.PARSING),
        (ParseStatus.PARSING, ParseStatus.READY),
        (ParseStatus.PARSING, ParseStatus.FAILED),
        (ParseStatus.PARSING, ParseStatus.NEEDS_OCR),
    ]:
        assert_parse_transition(cur, tgt)


def test_parse_illegal_transitions() -> None:
    for cur, tgt in [
        (ParseStatus.PENDING, ParseStatus.READY),
        (ParseStatus.READY, ParseStatus.FAILED),
        (ParseStatus.NEEDS_OCR, ParseStatus.READY),
        (ParseStatus.FAILED, ParseStatus.READY),
        (ParseStatus.PENDING, ParseStatus.NEEDS_OCR),
        (ParseStatus.PENDING, ParseStatus.FAILED),
    ]:
        with pytest.raises(IllegalStateTransitionError):
            assert_parse_transition(cur, tgt)


def test_index_legal_transitions() -> None:
    for cur, tgt in [
        (IndexStatus.NOT_INDEXED, IndexStatus.INDEXING),
        (IndexStatus.FAILED, IndexStatus.INDEXING),
        (IndexStatus.READY, IndexStatus.INDEXING),
        (IndexStatus.INDEXING, IndexStatus.READY),
        (IndexStatus.INDEXING, IndexStatus.FAILED),
        (IndexStatus.INDEXING, IndexStatus.NOT_INDEXED),
        (IndexStatus.READY, IndexStatus.NOT_INDEXED),
        (IndexStatus.FAILED, IndexStatus.NOT_INDEXED),
    ]:
        assert_index_transition(cur, tgt)


def test_index_illegal_transitions() -> None:
    for cur, tgt in [
        (IndexStatus.NOT_INDEXED, IndexStatus.READY),
        (IndexStatus.READY, IndexStatus.FAILED),
        (IndexStatus.FAILED, IndexStatus.READY),
        (IndexStatus.NOT_INDEXED, IndexStatus.FAILED),
    ]:
        with pytest.raises(IllegalStateTransitionError):
            assert_index_transition(cur, tgt)


def test_begin_parse_requires_index_not_indexed() -> None:
    # index 非 not_indexed 一律拒绝（含 pending 这种合法 parse 转换前提）。
    for idx in (IndexStatus.INDEXING, IndexStatus.READY, IndexStatus.FAILED):
        with pytest.raises(IllegalStateTransitionError):
            assert_can_begin_parse(ParseStatus.PENDING, idx)
    # not_indexed 时各合法 parse 状态可 begin_parse。
    assert_can_begin_parse(ParseStatus.PENDING, IndexStatus.NOT_INDEXED)
    assert_can_begin_parse(ParseStatus.FAILED, IndexStatus.NOT_INDEXED)
    assert_can_begin_parse(ParseStatus.NEEDS_OCR, IndexStatus.NOT_INDEXED)
    assert_can_begin_parse(ParseStatus.READY, IndexStatus.NOT_INDEXED)


def test_begin_index_requires_parse_ready() -> None:
    # parse 非 ready 一律拒绝。
    for ps in (
        ParseStatus.PENDING,
        ParseStatus.PARSING,
        ParseStatus.FAILED,
        ParseStatus.NEEDS_OCR,
    ):
        with pytest.raises(IllegalStateTransitionError):
            assert_can_begin_index(ps, IndexStatus.NOT_INDEXED)
    # parse ready 时各合法 index 状态可 begin_index。
    assert_can_begin_index(ParseStatus.READY, IndexStatus.NOT_INDEXED)
    assert_can_begin_index(ParseStatus.READY, IndexStatus.FAILED)
    assert_can_begin_index(ParseStatus.READY, IndexStatus.READY)
