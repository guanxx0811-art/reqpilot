"""TextParser：同时服务 TXT 与 pasted_text。"""

from __future__ import annotations

from reqpilot.application.ingestion.models import ParsedBlock, ParsedDocument
from reqpilot.application.ports.document_parser import ParseError, ParseErrorCode


def _decode_text(data: bytes) -> str:
    """编码顺序：UTF-8 BOM / UTF-8-sig → 严格 UTF-8 → 严格 GB18030 → 拒绝。"""
    if data.startswith(b"\xef\xbb\xbf"):
        try:
            return data[3:].decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ParseError(ParseErrorCode.ENCODING_UNSUPPORTED, "utf-8 bom") from exc
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        pass
    try:
        return data.decode("gb18030")
    except UnicodeDecodeError as exc:
        raise ParseError(ParseErrorCode.ENCODING_UNSUPPORTED, "unsupported encoding") from exc


class TextParser:
    """纯文本解析器，不使用 latin-1 fallback。"""

    def parse(self, data: bytes) -> ParsedDocument:
        text = _decode_text(data)
        # CRLF / CR 规范化为 LF，不 trim 整篇正文。
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        if not text.strip():
            raise ParseError(ParseErrorCode.EMPTY, "empty text")

        # 按空白行分段：仅含空格/Tab 的行与空行同为段落边界，分隔行不进入正文，
        # 也不生成空 Block；段落内前导缩进、尾随空格、内部单换行原样保留。
        blocks: list[ParsedBlock] = []
        current: list[str] = []
        for line in text.split("\n"):
            if line.strip():
                current.append(line)
            elif current:
                blocks.append(ParsedBlock(text="\n".join(current), source_type="paragraph"))
                current = []
        if current:
            blocks.append(ParsedBlock(text="\n".join(current), source_type="paragraph"))
        if not blocks:
            raise ParseError(ParseErrorCode.EMPTY, "empty text")
        return ParsedDocument(blocks=tuple(blocks))
