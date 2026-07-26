"""BackgroundTasks 入口：每次执行自行组装依赖，不捕获吞掉 BaseException。

任务只接收 UUID/标量 ID；不复用请求 Session；IngestionService/ChunkIndex
在数据库事务外执行；Qdrant/Embedding client 构造不发生网络调用。
"""

from __future__ import annotations

from uuid import UUID

from apps.api.dependencies import build_chunk_index, build_ingestion_service


def process_version_task(document_version_id: UUID) -> None:
    build_ingestion_service().process_version(document_version_id)


def retry_index_task(document_version_id: UUID) -> None:
    build_ingestion_service().retry_index(document_version_id)


def delete_document_index_task(project_id: UUID, document_id: UUID) -> None:
    build_chunk_index().delete_document(project_id, document_id)
