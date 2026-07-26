"""FileStorage Port：原始来源持久化抽象。

Port 不得依赖 FastAPI UploadFile、SQLAlchemy、Qdrant 或 parser 库。
调用方负责从 UploadFile 读取 bytes 后再传入。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID


@dataclass(slots=True, frozen=True)
class StoredSource:
    """落盘结果。

    relative_path 为相对 storage_root 的 POSIX 风格路径；
    content_hash 为最终持久化字节的 SHA-256 hex。
    """

    relative_path: str
    content_hash: str
    size_bytes: int


class FileStorage(Protocol):
    """原始来源（上传文件或 pasted_text）不可变本地快照存储。"""

    def store_file(
        self,
        *,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        ext: str,
        data: bytes,
    ) -> StoredSource:
        """落盘上传文件，返回相对路径、SHA-256 与字节数。"""
        ...

    def store_pasted_text(
        self,
        *,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        text: str,
    ) -> StoredSource:
        """规范化 pasted_text 并落盘为 {version_id}.txt。"""
        ...

    def read_bytes(self, storage_path: str) -> bytes:
        """按数据库保存的不透明 locator 读取源快照 bytes。

        storage_path 为相对 storage_root 的 locator，不得为绝对路径或含 ``..``。
        """
        ...
