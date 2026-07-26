"""IngestionService：编排文档版本的解析、切分与索引。

文件读取、Parser、Chunker、Embedding、Qdrant 全部在数据库事务外执行；
PostgreSQL chunk replace 与状态转换使用短事务；
Embedding/Qdrant 失败保留 PostgreSQL chunks，仅标记 index 失败。
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from reqpilot.application.ingestion.models import Chunk
from reqpilot.application.ports.chunk_index import ChunkIndex
from reqpilot.application.ports.chunker import Chunker, ChunkingError
from reqpilot.application.ports.document_parser import DocumentParser, ParseError
from reqpilot.application.ports.embedding_gateway import EmbeddingGateway
from reqpilot.application.ports.file_storage import FileStorage
from reqpilot.application.ports.sparse_encoder import SparseEncoder
from reqpilot.application.ports.sparse_vector_writer import SparseVectorWriter
from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.domain.enums import DocumentType
from reqpilot.domain.errors import (
    ChunkIndexError,
    EmbeddingError,
    NotFoundError,
    SparseEncodingError,
    StaleProcessingConflictError,
    StorageError,
)


def _error_message(exc: Exception) -> str:
    """稳定短错误描述，不含密钥/路径/内容/向量/原文。"""
    if isinstance(exc, ParseError):
        return f"parse:{exc.code.value}"
    return exc.__class__.__name__


class IngestionService:
    """文档摄入编排服务。"""

    def __init__(
        self,
        *,
        uow_factory: Callable[[], UnitOfWork],
        file_storage: FileStorage,
        parser_provider: Callable[[DocumentType], DocumentParser],
        chunker: Chunker,
        embedding_gateway: EmbeddingGateway,
        chunk_index: ChunkIndex,
        stale_timeout: timedelta,
        sparse_encoder: SparseEncoder,
        sparse_vector_writer: SparseVectorWriter,
    ) -> None:
        if stale_timeout <= timedelta(0):
            raise ValueError("stale_timeout 必须 > 0")
        self._uow_factory = uow_factory
        self._file_storage = file_storage
        self._parser_provider = parser_provider
        self._chunker = chunker
        self._embedding_gateway = embedding_gateway
        self._chunk_index = chunk_index
        self._stale_timeout = stale_timeout
        self._sparse_encoder = sparse_encoder
        self._sparse_vector_writer = sparse_vector_writer

    def process_version(self, document_version_id: UUID) -> None:
        token = uuid4()
        stale_before = datetime.now(UTC) - self._stale_timeout

        with self._uow_factory() as uow:
            version = uow.document_versions.get_by_version_id(document_version_id)
            if version is None:
                raise NotFoundError(f"version {document_version_id} 不存在")
            if version.storage_path is None:
                raise NotFoundError("version 缺少 storage_path")
            project_id = version.project_id
            document_id = version.document_id
            document_type = version.document_type
            storage_path = version.storage_path
            if not uow.document_versions.claim_for_ingestion(
                project_id, document_id, document_version_id, token, stale_before
            ):
                return
            uow.commit()

        try:
            source_bytes = self._file_storage.read_bytes(storage_path)
            parsed = self._parser_provider(document_type).parse(source_bytes)
            if parsed.needs_ocr:
                self._complete_needs_ocr(project_id, document_id, document_version_id, token)
                return
            chunks = self._chunker.chunk(
                parsed,
                project_id=project_id,
                document_id=document_id,
                document_version_id=document_version_id,
            )
        except (StorageError, ParseError, ChunkingError) as exc:
            self._fail_parse(project_id, document_id, document_version_id, token, exc)
            return

        with self._uow_factory() as uow:
            if not uow.document_versions.complete_parse_and_begin_index(
                project_id, document_id, document_version_id, token
            ):
                return
            uow.chunks.replace_for_version(document_version_id, chunks)
            uow.commit()

        if not self._index_chunks(project_id, document_id, document_version_id, token, chunks):
            return

        with self._uow_factory() as uow:
            try:
                uow.document_versions.complete_index(
                    project_id, document_id, document_version_id, token
                )
                uow.commit()
            except StaleProcessingConflictError:
                return

    def retry_index(self, document_version_id: UUID) -> None:
        token = uuid4()
        stale_before = datetime.now(UTC) - self._stale_timeout

        with self._uow_factory() as uow:
            version = uow.document_versions.get_by_version_id(document_version_id)
            if version is None:
                raise NotFoundError(f"version {document_version_id} 不存在")
            project_id = version.project_id
            document_id = version.document_id
            if not uow.document_versions.claim_for_index_retry(
                project_id, document_id, document_version_id, token, stale_before
            ):
                return
            chunks = uow.chunks.list_by_version(document_version_id)
            uow.commit()

        if not self._index_chunks(project_id, document_id, document_version_id, token, chunks):
            return

        with self._uow_factory() as uow:
            try:
                uow.document_versions.complete_index(
                    project_id, document_id, document_version_id, token
                )
                uow.commit()
            except StaleProcessingConflictError:
                return

    def _index_chunks(
        self,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        token: UUID,
        chunks: list[Chunk],
    ) -> bool:
        """事务外执行 embedding + sparse encoding + Qdrant 完整重建；失败标记 index 失败。

        dense 与 sparse 均在 Qdrant delete/upsert 之前计算完成；任一失败均不进 Qdrant。
        """
        if not chunks:
            self._fail_index(project_id, document_id, version_id, token, ValueError("no chunks"))
            return False
        try:
            # 1. 计算 dense 与 sparse（均在修改 Qdrant 之前）
            texts = [c.text for c in chunks]
            vectors = self._embedding_gateway.embed(texts)
            if len(vectors) != len(chunks):
                raise EmbeddingError(
                    f"dense embedding 数量异常: 期望 {len(chunks)}，实际 {len(vectors)}"
                )
            sparse_vectors = self._sparse_encoder.encode_documents(texts)
            if len(sparse_vectors) != len(chunks):
                raise SparseEncodingError(
                    f"sparse encoding 数量异常: 期望 {len(chunks)}，实际 {len(sparse_vectors)}"
                )
            # 验证无空 sparse vector
            for c, sv in zip(chunks, sparse_vectors, strict=True):
                if sv.is_empty:
                    raise SparseEncodingError(f"chunk {c.id} 产生空 sparse vector，拒绝写入")
            # 2. 修改 Qdrant
            self._chunk_index.ensure_collection()
            self._chunk_index.delete_document_version(project_id, version_id)
            self._chunk_index.upsert_chunks(chunks, vectors)
            self._sparse_vector_writer.upsert_sparse_vectors([c.id for c in chunks], sparse_vectors)
        except (EmbeddingError, ChunkIndexError, SparseEncodingError) as exc:
            self._fail_index(project_id, document_id, version_id, token, exc)
            return False
        return True

    def _complete_needs_ocr(
        self,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        token: UUID,
    ) -> None:
        with self._uow_factory() as uow:
            try:
                uow.document_versions.complete_parse_needs_ocr(
                    project_id, document_id, version_id, token
                )
                uow.chunks.delete_by_version(version_id)
                uow.commit()
            except StaleProcessingConflictError:
                return

    def _fail_parse(
        self,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        token: UUID,
        exc: Exception,
    ) -> None:
        with self._uow_factory() as uow:
            try:
                uow.document_versions.fail_parse(
                    project_id, document_id, version_id, token, _error_message(exc)
                )
                uow.commit()
            except StaleProcessingConflictError:
                return

    def _fail_index(
        self,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        token: UUID,
        exc: Exception,
    ) -> None:
        with self._uow_factory() as uow:
            try:
                uow.document_versions.fail_index(
                    project_id, document_id, version_id, token, _error_message(exc)
                )
                uow.commit()
            except StaleProcessingConflictError:
                return
