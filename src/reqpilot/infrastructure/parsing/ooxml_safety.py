"""OOXML (ZIP) 安全检查，使用标准库 zipfile，不解压到文件系统。"""

from __future__ import annotations

import zipfile
from io import BytesIO

from reqpilot.application.ports.document_parser import ParseError, ParseErrorCode
from reqpilot.infrastructure.parsing.limits import ParserLimits

_CONTENT_TYPES = "[Content_Types].xml"


def check_ooxml(data: bytes, expected_dir: str, limits: ParserLimits) -> None:
    """校验 OOXML 容器安全性，失败抛 parse_ooxml_unsafe。

    expected_dir 为格式对应目录：word/ / ppt/ / xl/。
    """
    try:
        zf = zipfile.ZipFile(BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise ParseError(ParseErrorCode.OOXML_UNSAFE, "invalid zip") from exc

    try:
        infos = zf.infolist()
        if len(infos) > limits.max_archive_entries:
            raise ParseError(ParseErrorCode.OOXML_UNSAFE, "too many entries")

        total_uncompressed = 0
        names: set[str] = set()
        for info in infos:
            names.add(info.filename)
            total_uncompressed += info.file_size

            if info.file_size > limits.max_archive_single_entry_bytes:
                raise ParseError(ParseErrorCode.OOXML_UNSAFE, "entry too large")

            # 加密 entry
            if info.flag_bits & 0x1:
                raise ParseError(ParseErrorCode.OOXML_UNSAFE, "encrypted entry")

            _check_entry_path(info.filename)

            # 压缩比
            if info.file_size == 0:
                continue
            if info.compress_size == 0:
                raise ParseError(ParseErrorCode.OOXML_UNSAFE, "zero compressed size")
            if info.file_size / info.compress_size > limits.max_archive_compression_ratio:
                raise ParseError(ParseErrorCode.OOXML_UNSAFE, "compression ratio exceeded")

        if total_uncompressed > limits.max_archive_uncompressed_bytes:
            raise ParseError(ParseErrorCode.OOXML_UNSAFE, "total uncompressed too large")

        if _CONTENT_TYPES not in names:
            raise ParseError(ParseErrorCode.OOXML_UNSAFE, "missing content types")

        if not any(n.startswith(expected_dir) for n in names):
            raise ParseError(ParseErrorCode.OOXML_UNSAFE, f"missing {expected_dir}")
    finally:
        zf.close()


def _check_entry_path(name: str) -> None:
    """拒绝绝对路径、盘符与 .. 路径穿越。"""
    if name.startswith("/") or name.startswith("\\"):
        raise ParseError(ParseErrorCode.OOXML_UNSAFE, "absolute entry path")
    if len(name) >= 2 and name[1] == ":":
        raise ParseError(ParseErrorCode.OOXML_UNSAFE, "drive entry path")
    parts = name.replace("\\", "/").split("/")
    if ".." in parts:
        raise ParseError(ParseErrorCode.OOXML_UNSAFE, "traversal entry path")
