"""DocumentVersion 双状态机与 processing_token 规则。

纯 Domain 规则，不依赖数据库或任何基础设施。
parse 与 index 不得同时处于活动状态（parsing / indexing）。
"""

from __future__ import annotations

from reqpilot.domain.enums import IndexStatus, ParseStatus
from reqpilot.domain.errors import IllegalStateTransitionError

_PARSE_TRANSITIONS: frozenset[tuple[ParseStatus, ParseStatus]] = frozenset(
    {
        (ParseStatus.PENDING, ParseStatus.PARSING),
        (ParseStatus.PENDING, ParseStatus.FAILED),
        (ParseStatus.FAILED, ParseStatus.PARSING),
        (ParseStatus.NEEDS_OCR, ParseStatus.PARSING),
        (ParseStatus.READY, ParseStatus.PARSING),
        (ParseStatus.PARSING, ParseStatus.READY),
        (ParseStatus.PARSING, ParseStatus.FAILED),
        (ParseStatus.PARSING, ParseStatus.NEEDS_OCR),
    }
)

_INDEX_TRANSITIONS: frozenset[tuple[IndexStatus, IndexStatus]] = frozenset(
    {
        (IndexStatus.NOT_INDEXED, IndexStatus.INDEXING),
        (IndexStatus.FAILED, IndexStatus.INDEXING),
        (IndexStatus.READY, IndexStatus.INDEXING),
        (IndexStatus.INDEXING, IndexStatus.READY),
        (IndexStatus.INDEXING, IndexStatus.FAILED),
        (IndexStatus.INDEXING, IndexStatus.NOT_INDEXED),
        (IndexStatus.READY, IndexStatus.NOT_INDEXED),
        (IndexStatus.FAILED, IndexStatus.NOT_INDEXED),
    }
)


def assert_parse_transition(current: ParseStatus, target: ParseStatus) -> None:
    """校验 parse 状态转换合法，否则抛 IllegalStateTransitionError。"""
    if (current, target) not in _PARSE_TRANSITIONS:
        raise IllegalStateTransitionError(f"非法 parse 转换: {current} -> {target}")


def assert_index_transition(current: IndexStatus, target: IndexStatus) -> None:
    """校验 index 状态转换合法，否则抛 IllegalStateTransitionError。"""
    if (current, target) not in _INDEX_TRANSITIONS:
        raise IllegalStateTransitionError(f"非法 index 转换: {current} -> {target}")


def assert_can_begin_parse(parse_status: ParseStatus, index_status: IndexStatus) -> None:
    """开始 parse：parse 可转入 parsing，且 index 必须为 not_indexed。

    reparse 前必须先完成旧 Qdrant 索引删除并 reset_index 回到 not_indexed。
    """
    assert_parse_transition(parse_status, ParseStatus.PARSING)
    if index_status is not IndexStatus.NOT_INDEXED:
        raise IllegalStateTransitionError(f"index 非 not_indexed，不能开始 parse: {index_status}")


def assert_can_begin_index(parse_status: ParseStatus, index_status: IndexStatus) -> None:
    """开始 index：parse 必须 ready，且 index 可合法转入 indexing。"""
    if parse_status is not ParseStatus.READY:
        raise IllegalStateTransitionError(f"parse 未 ready，不能开始 index: {parse_status}")
    assert_index_transition(index_status, IndexStatus.INDEXING)
