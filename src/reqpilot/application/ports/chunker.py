"""Chunker Port：ParsedDocument 切分为 Chunk 的应用层接口。"""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from reqpilot.application.ingestion.models import Chunk, ParsedDocument


class ChunkingError(Exception):
    """切分过程遇到无法生成非空片段的纯空白区间。"""


class Chunker(Protocol):
    """切分器：不跨 block/page/slide/sheet。"""

    def chunk(
        self,
        parsed: ParsedDocument,
        *,
        project_id: UUID,
        document_id: UUID,
        document_version_id: UUID,
    ) -> list[Chunk]: ...
