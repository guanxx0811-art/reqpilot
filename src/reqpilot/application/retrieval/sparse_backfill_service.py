"""SparseBackfillService：为既有 dense-only Chunk 补充 sparse vector。

不重算 dense、不修改 PostgreSQL chunks、不重新解析原始文件、不调用 embedding。
"""

from __future__ import annotations

from collections.abc import Callable
from uuid import UUID

from reqpilot.application.ports.sparse_encoder import SparseEncoder
from reqpilot.application.ports.sparse_vector_writer import SparseVectorWriter
from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.domain.errors import NotFoundError, SparseEncodingError


class SparseBackfillService:
    """既有 Chunk sparse backfill 服务。

    Session 在事务内读取 chunks 后关闭，然后在事务外做 encoding 和 Qdrant 写入。
    不修改 ParseStatus、IndexStatus 或 PG chunks。
    """

    def __init__(
        self,
        *,
        uow_factory: Callable[[], UnitOfWork],
        sparse_encoder: SparseEncoder,
        sparse_vector_writer: SparseVectorWriter,
    ) -> None:
        self._uow_factory = uow_factory
        self._sparse_encoder = sparse_encoder
        self._sparse_vector_writer = sparse_vector_writer

    def backfill_version(
        self,
        project_id: UUID,
        document_version_id: UUID,
    ) -> int:
        """对指定 version 的全部 chunks 补写 sparse vector，返回成功写入的 chunk 数。

        - 验证 version 存在且属于 project_id。
        - 事务内读取 chunks，事务外 encoding + 写入。
        - 任一 chunk 产生空 sparse vector 时整批失败，不部分写入。
        - 重复执行幂等（覆盖写入相同 sparse vector）。
        """
        # --- 事务内：读取并验证 ---
        with self._uow_factory() as uow:
            version = uow.document_versions.get_by_version_id(document_version_id)
            if version is None:
                raise NotFoundError(f"version {document_version_id} 不存在")
            if version.project_id != project_id:
                raise NotFoundError(f"version {document_version_id} 不属于 project {project_id}")
            chunks = uow.chunks.list_by_version(document_version_id)
            # 复制需要的数据到事务外
            chunk_ids = [c.id for c in chunks]
            chunk_texts = [c.text for c in chunks]
            uow.commit()

        if not chunk_ids:
            raise NotFoundError(f"version {document_version_id} 无 chunks，无法回填")

        # --- 事务外：encoding ---
        sparse_vectors = self._sparse_encoder.encode_documents(chunk_texts)
        if len(sparse_vectors) != len(chunk_ids):
            raise SparseEncodingError(
                f"sparse encoding 数量异常: 期望 {len(chunk_ids)}，实际 {len(sparse_vectors)}"
            )

        # 整批验证：任一空向量则整批失败
        for cid, sv in zip(chunk_ids, sparse_vectors, strict=True):
            if sv.is_empty:
                raise SparseEncodingError(f"chunk {cid} 产生空 sparse vector，拒绝写入")

        # --- 事务外：写入 Qdrant ---
        self._sparse_vector_writer.upsert_sparse_vectors(chunk_ids, sparse_vectors)
        return len(chunk_ids)
