"""SparseVectorWriter Port：为已存在的 chunk point 写入稀疏向量的应用层接口。

B2 仅承担「接收已编码好的 SparseVector 并写入既有 point」；生产 SparseEncoder
（tokenizer/BM25）由 B3 实现，不在本端口范围。不依赖 Qdrant、FastAPI、SQLAlchemy
或模型供应商 SDK。
"""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from reqpilot.domain.retrieval import SparseVector


class SparseVectorWriter(Protocol):
    """为已存在的 chunk point 写入或更新 named sparse vector。

    实现必须：
    - 使用 wait=True 保证写入后立即可见。
    - 仅更新 sparse vector，不覆盖既有 dense vector 与 payload。
    - 输入使用领域 SparseVector，不暴露 Qdrant SDK 类型。
    """

    def upsert_sparse_vectors(self, chunk_ids: list[UUID], vectors: list[SparseVector]) -> None:
        """按 chunk_id（point ID）批量写入 sparse vector；两列表等长。

        - chunk_ids 与 vectors 数量必须一致。
        - 空 sparse vector 不允许写入，由实现抛错。
        - point 必须已存在；不存在时由实现抛 ChunkIndexError。
        """
        ...
