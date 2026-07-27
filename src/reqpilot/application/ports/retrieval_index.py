"""RetrievalIndex Port：项目隔离的混合检索应用层接口。

不依赖 Qdrant、FastAPI、SQLAlchemy 或模型供应商 SDK。
dense 与 sparse 分别检索；融合、rerank 与 Evidence 筛选不在本端口定义。
"""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from reqpilot.domain.retrieval import ScoredChunk, SparseVector


class RetrievalIndex(Protocol):
    """项目隔离的检索索引。"""

    def dense_search(
        self,
        project_id: UUID,
        query_vector: list[float],
        limit: int,
        *,
        document_version_ids: tuple[UUID, ...] | None = None,
    ) -> list[ScoredChunk]:
        """按 project_id 过滤的稠密向量检索。

        document_version_ids 为 None 或空时不做版本限制（project-wide）。
        """
        ...

    def sparse_search(
        self,
        project_id: UUID,
        query_vector: SparseVector,
        limit: int,
        *,
        document_version_ids: tuple[UUID, ...] | None = None,
    ) -> list[ScoredChunk]:
        """按 project_id 过滤的稀疏向量（BM25）检索。

        document_version_ids 为 None 或空时不做版本限制（project-wide）。
        """
        ...
