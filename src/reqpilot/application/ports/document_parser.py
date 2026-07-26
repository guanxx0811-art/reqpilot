"""DocumentParser Port 与稳定解析错误类型。

Port 不依赖 FastAPI、SQLAlchemy、Qdrant、文件系统路径或 UploadFile。
输入为 bytes，输出为 ParsedDocument。
"""

from __future__ import annotations

from enum import StrEnum
from typing import Protocol

from reqpilot.application.ingestion.models import ParsedDocument


class ParseErrorCode(StrEnum):
    """稳定解析错误码。"""

    CORRUPT = "parse_corrupt"
    EMPTY = "parse_empty"
    LIMIT_EXCEEDED = "parse_limit_exceeded"
    OOXML_UNSAFE = "parse_ooxml_unsafe"
    ENCODING_UNSUPPORTED = "parse_encoding_unsupported"
    UNSUPPORTED = "parse_unsupported"


class ParseError(Exception):
    """解析错误：只携带稳定错误码与短描述。

    不得保存文件原文、完整二进制、密钥、绝对路径或 traceback。
    message 经清洗：strip、CR/LF/TAB 等空白折叠为单个空格、截断到 256 字符。
    Exception.args 与 str(error) 也只使用清洗后文本。
    """

    def __init__(self, code: ParseErrorCode, message: str = "") -> None:
        self.code = code
        cleaned = _clean_message(message)
        self.message = cleaned
        super().__init__(f"{code.value}: {cleaned}" if cleaned else code.value)


def _clean_message(message: str) -> str:
    """strip、折叠所有空白为单个空格、截断到 256 字符。"""
    if not message:
        return ""
    return " ".join(message.split())[:256]


class DocumentParser(Protocol):
    """文档解析器 Port：具体实现对应固定格式。"""

    def parse(self, data: bytes) -> ParsedDocument: ...
