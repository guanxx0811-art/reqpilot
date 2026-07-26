"""PptxParser 单元测试。"""

from __future__ import annotations

import pytest

from reqpilot.application.ports.document_parser import ParseError, ParseErrorCode
from reqpilot.infrastructure.parsing.limits import ParserLimits
from reqpilot.infrastructure.parsing.pptx_parser import PptxParser
from tests.unit.parsing._helpers import make_pptx


def test_slide_title_and_text() -> None:
    data = make_pptx([{"title": "标题一", "body": "正文内容"}])
    doc = PptxParser().parse(data)
    types = [b.source_type for b in doc.blocks]
    assert "slide_title" in types
    assert "slide_text" in types
    title = next(b for b in doc.blocks if b.source_type == "slide_title")
    assert title.text == "标题一"
    assert title.slide_number == 1


def test_multi_slide_number() -> None:
    data = make_pptx([{"title": "s1"}, {"title": "s2"}, {"title": "s3"}])
    doc = PptxParser().parse(data)
    titles = [b for b in doc.blocks if b.source_type == "slide_title"]
    assert [b.slide_number for b in titles] == [1, 2, 3]


def test_table() -> None:
    data = make_pptx([{"title": "s1", "table": [["a", "b"], ["c", "d"]]}])
    doc = PptxParser().parse(data)
    rows = [b for b in doc.blocks if b.source_type == "table_row"]
    assert len(rows) == 2
    assert rows[0].slide_number == 1


def test_empty_pptx() -> None:
    data = make_pptx([])
    with pytest.raises(ParseError) as exc:
        PptxParser().parse(data)
    assert exc.value.code is ParseErrorCode.EMPTY


def test_slide_limit_exceeded() -> None:
    data = make_pptx([{"title": f"s{i}"} for i in range(3)])
    with pytest.raises(ParseError) as exc:
        PptxParser(ParserLimits(max_pptx_slides=2)).parse(data)
    assert exc.value.code is ParseErrorCode.LIMIT_EXCEEDED


def test_pptx_iter_corrupt(monkeypatch: pytest.MonkeyPatch) -> None:
    import reqpilot.infrastructure.parsing.pptx_parser as pp

    data = make_pptx([{"title": "s1"}])

    class _BoomShape:
        @property
        def has_text_frame(self) -> bool:
            raise RuntimeError("boom")

    class _BoomSlide:
        def __init__(self) -> None:
            self.shapes = [_BoomShape()]

    class _BoomPrs:
        @property
        def slides(self) -> list:
            return [_BoomSlide()]

    monkeypatch.setattr(pp, "Presentation", lambda stream: _BoomPrs())
    with pytest.raises(ParseError) as exc:
        PptxParser().parse(data)
    assert exc.value.code is ParseErrorCode.CORRUPT
