"""LocalFileStorage：本地文件系统不可变来源快照。"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from uuid import UUID, uuid4

from reqpilot.application.ports.file_storage import StoredSource
from reqpilot.domain.errors import (
    StorageConflictError,
    StoragePathViolationError,
    StorageWriteFailedError,
    ValidationError,
)

_BOM = "\ufeff"


def normalize_pasted_text(text: str) -> str:
    """规范化 pasted_text：去开头 BOM，CRLF/CR 统一为 LF。

    不 trim 正文，不增删末尾换行。
    """
    if text.startswith(_BOM):
        text = text.removeprefix(_BOM)
    return text.replace("\r\n", "\n").replace("\r", "\n")


class LocalFileStorage:
    """本地文件存储，物理文件名使用 version_id，不信任用户 filename。"""

    def __init__(
        self,
        storage_root: Path,
        allowed_extensions: frozenset[str],
        max_upload_size: int,
    ) -> None:
        self._root = storage_root.resolve()
        self._allowed = allowed_extensions
        self._max_size = max_upload_size

    def store_file(
        self,
        *,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        ext: str,
        data: bytes,
    ) -> StoredSource:
        ext = ext.strip().lower().lstrip(".")
        self._validate_ext(ext)
        if len(data) > self._max_size:
            raise ValidationError("文件超过最大上传限制")
        target = self._target_path(project_id, document_id, version_id, ext)
        return self._atomic_write(target, data)

    def store_pasted_text(
        self,
        *,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        text: str,
    ) -> StoredSource:
        data = normalize_pasted_text(text).encode("utf-8")
        if len(data) > self._max_size:
            raise ValidationError("pasted_text 超过最大上传限制")
        target = self._target_path(project_id, document_id, version_id, "txt")
        return self._atomic_write(target, data)

    def read_bytes(self, storage_path: str) -> bytes:
        """按 locator 读取源快照 bytes，拒绝绝对路径与路径穿越。"""
        target = self._resolve_locator(storage_path)
        try:
            return target.read_bytes()
        except FileNotFoundError:
            raise StorageWriteFailedError("来源快照不存在") from None
        except OSError:
            raise StorageWriteFailedError("来源快照读取失败") from None

    def _resolve_locator(self, storage_path: str) -> Path:
        """校验 locator 并解析为 storage_root 内的绝对路径。"""
        if not storage_path or not storage_path.strip() or os.path.isabs(storage_path):
            raise StoragePathViolationError("非法 storage locator")
        target = (self._root / storage_path).resolve()
        if os.path.commonpath([self._root, target]) != str(self._root):
            raise StoragePathViolationError("非法 storage locator")
        return target

    def _validate_ext(self, ext: str) -> None:
        """校验扩展名：非空、不含路径片段、在白名单内。"""
        if (
            not ext
            or "/" in ext
            or "\\" in ext
            or os.sep in ext
            or (os.altsep is not None and os.altsep in ext)
        ):
            raise ValidationError("不允许的扩展名")
        if ext not in self._allowed:
            raise ValidationError("不允许的扩展名")

    def _target_path(
        self,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        ext: str,
    ) -> Path:
        """构造目标路径并做路径穿越校验。"""
        target = (
            self._root
            / str(project_id)
            / str(document_id)
            / str(version_id)
            / f"{version_id}.{ext}"
        ).resolve()
        # commonpath 防路径穿越：目标必须仍在 storage_root 内。
        if os.path.commonpath([self._root, target]) != str(self._root):
            raise StoragePathViolationError("解析后的路径越出 storage_root")
        return target

    def _atomic_write(self, target: Path, data: bytes) -> StoredSource:
        """原子不覆盖发布：os.link 在目标已存在时抛 FileExistsError，不覆盖。

        两个并发调用写同一 version_id、不同内容时，恰好一个 os.link 成功，
        另一个收到 FileExistsError 后比较 hash，hash 不同抛 StorageConflictError。
        最终文件只能是成功者的完整内容，不会发生后写覆盖。
        """
        content_hash = hashlib.sha256(data).hexdigest()

        # 快速路径：目标已存在，幂等或冲突（绝不覆盖）。
        if target.exists():
            existing = self._read_existing(target)
            if hashlib.sha256(existing).hexdigest() == content_hash:
                return StoredSource(
                    relative_path=self._relative(target),
                    content_hash=content_hash,
                    size_bytes=len(existing),
                )
            raise StorageConflictError("不可变版本文件已存在且内容不同")

        try:
            target.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise StorageWriteFailedError("创建存储目录失败") from exc

        # Short tmp name to stay within Windows MAX_PATH (260 chars).
        # Full target path can be ~200+ chars with UUID components; the
        # previous format (.name.pid.uuid_hex.tmp) pushed past the limit.
        tmp = target.parent / f".tmp.{os.getpid()}.{uuid4().hex[:12]}"
        try:
            try:
                with open(tmp, "wb") as f:
                    f.write(data)
                    f.flush()
                    os.fsync(f.fileno())
            except OSError as exc:
                raise StorageWriteFailedError("文件落盘失败") from exc

            # 原子不覆盖发布：os.link 对已存在目标抛 FileExistsError。
            try:
                os.link(tmp, target)
            except FileExistsError:
                # 并发：目标已被另一调用创建。比较 hash 决定幂等或冲突。
                existing = self._read_existing(target)
                if hashlib.sha256(existing).hexdigest() == content_hash:
                    return StoredSource(
                        relative_path=self._relative(target),
                        content_hash=content_hash,
                        size_bytes=len(existing),
                    )
                raise StorageConflictError("不可变版本文件已存在且内容不同") from None
            except OSError as exc:
                raise StorageWriteFailedError("文件发布失败") from exc

            return StoredSource(
                relative_path=self._relative(target),
                content_hash=content_hash,
                size_bytes=len(data),
            )
        finally:
            # 仅清理本次临时文件；os.link 成功后 tmp 与 target 同 inode，
            # unlink tmp 只减引用计数，不影响已发布的 target。
            if tmp.exists():
                try:
                    tmp.unlink()
                except OSError:
                    pass

    def _read_existing(self, target: Path) -> bytes:
        try:
            return target.read_bytes()
        except OSError as exc:
            raise StorageWriteFailedError("读取已有版本文件失败") from exc

    def _relative(self, target: Path) -> str:
        return target.relative_to(self._root).as_posix()
