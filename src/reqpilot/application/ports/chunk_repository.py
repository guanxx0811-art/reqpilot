"""ChunkRepository Port：PostgreSQL Chunk 事实源访问。

不依赖 Qdrant、Embedding、FastAPI 或文件系统。
"""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from reqpilot.application.ingestion.models import Chunk


class ChunkRepository(Protocol):
    """文档切片在 PostgreSQL 的事实源仓储。"""

    def replace_for_version(self, document_version_id: UUID, chunks: list[Chunk]) -> None:
        """原子替换某 version 的全部 chunks（delete + insert），空列表也执行删除。"""
        ...

    def list_by_version(self, document_version_id: UUID) -> list[Chunk]:
        """按 chunk_index 升序返回某 version 的全部 chunks。"""
        ...

    def delete_by_version(self, document_version_id: UUID) -> None:
        """删除某 version 的全部 chunks。"""
        ...
