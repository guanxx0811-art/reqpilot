"""ChunkIndex Port：Chunk 向量检索索引的应用层接口。

不依赖 Qdrant、FastAPI、SQLAlchemy 或文件系统。
"""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from reqpilot.application.ingestion.models import Chunk


class ChunkIndex(Protocol):
    """Chunk 向量索引。"""

    def ensure_collection(self) -> None:
        """确保索引集合存在且配置一致；已存在且匹配时幂等。"""
        ...

    def upsert_chunks(self, chunks: list[Chunk], vectors: list[list[float]]) -> None:
        """写入 Chunk 与对应向量；chunks 与 vectors 数量必须一致。"""
        ...

    def delete_document_version(self, project_id: UUID, document_version_id: UUID) -> None:
        """删除指定版本的全部 Chunk，必须同时按 project_id 过滤。"""
        ...

    def delete_document(self, project_id: UUID, document_id: UUID) -> None:
        """删除指定文档全部版本的全部 Chunk，必须同时按 project_id 过滤。"""
        ...

    def search(self, project_id: UUID, query_vector: list[float], limit: int) -> list[Chunk]:
        """按 project_id 过滤的向量检索，返回命中的 Chunk。"""
        ...
