"""Chunker：结构优先切分，不跨 block/page/slide/sheet。"""

from __future__ import annotations

from uuid import UUID

from reqpilot.application.ingestion.models import Chunk, ParsedDocument, make_chunk_id

#: 边界字符优先级：换行、句号、问号、感叹号、分号、空格。
_BOUNDARY_CHARS = frozenset("\n。？！；; ")


class ChunkingError(Exception):
    """切分过程遇到无法生成非空片段的纯空白区间。"""


class Chunker:
    """按 chunk_size/overlap 切分 ParsedDocument，生成确定性 Chunk 序列。"""

    def __init__(self, chunk_size: int = 800, chunk_overlap: int = 100) -> None:
        if chunk_size <= 0:
            raise ValueError("chunk_size 必须 > 0")
        if chunk_overlap < 0:
            raise ValueError("chunk_overlap 必须 >= 0")
        if chunk_overlap >= chunk_size:
            raise ValueError("chunk_overlap 必须小于 chunk_size")
        self._size = chunk_size
        self._overlap = chunk_overlap

    def chunk(
        self,
        parsed: ParsedDocument,
        *,
        project_id: UUID,
        document_id: UUID,
        document_version_id: UUID,
    ) -> list[Chunk]:
        """切分整个 ParsedDocument，chunk_index 从 0 连续递增。"""
        chunks: list[Chunk] = []
        chunk_index = 0
        for block in parsed.blocks:
            for piece in _split_text(block.text, self._size, self._overlap):
                chunks.append(
                    Chunk(
                        id=make_chunk_id(document_version_id, chunk_index),
                        project_id=project_id,
                        document_id=document_id,
                        document_version_id=document_version_id,
                        chunk_index=chunk_index,
                        text=piece,
                        source_type=block.source_type,
                        char_count=len(piece),
                        page_number=block.page_number,
                        slide_number=block.slide_number,
                        sheet_name=block.sheet_name,
                        cell_range=block.cell_range,
                        heading_path=block.heading_path,
                        source_metadata=block.source_metadata,
                    )
                )
                chunk_index += 1
        return chunks


def _split_text(text: str, size: int, overlap: int) -> list[str]:
    """切分单个 block 文本。

    - 每片 text 非空白、len <= size。
    - 非末尾片 len > overlap。
    - next_start 严格大于 start。
    - 纯空白区间抛 ChunkingError，不返回部分结果、不静默丢字符。
    """
    pieces: list[str] = []
    n = len(text)
    if n == 0:
        return pieces
    start = 0
    while start < n:
        hard_end = min(start + size, n)
        end = hard_end
        if hard_end < n:
            boundary = _find_boundary(text, start, hard_end, overlap)
            if boundary is not None:
                end = boundary
        piece = text[start:end]
        if not piece.strip():
            raise ChunkingError("blank region cannot form non-empty chunk")
        pieces.append(piece)
        if end >= n:
            break
        next_start = end - overlap
        if next_start <= start:
            # 非末尾片保证 end - start > overlap，故 next_start > start；
            # 触发说明算法错误，显式报错而非静默前进 1。
            raise ChunkingError("chunk cursor stuck")
        start = next_start
    return pieces


def _find_boundary(text: str, start: int, hard_end: int, overlap: int) -> int | None:
    """在 [start+overlap, hard_end-1] 找最后一个边界字符，返回其位置 +1。

    保证返回的 end 满足 end - start > overlap；找不到返回 None。
    """
    lo = start + overlap
    for j in range(hard_end - 1, lo - 1, -1):
        if j < start:
            break
        if text[j] in _BOUNDARY_CHARS:
            return j + 1
    return None
