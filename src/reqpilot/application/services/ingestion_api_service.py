"""IngestionApiService：上传/粘贴的同步版本创建与 Storage 补偿。

创建 DocumentVersion 并提交后执行同步 Storage 写入；成功用条件 CAS 保存
storage_path，失败时用独立短事务补偿为 parse_status=FAILED。
set_storage_path 与 mark_storage_write_failed 的返回值均被检查，不静默忽略。
"""

from __future__ import annotations

from collections.abc import Callable
from uuid import UUID, uuid4

from reqpilot.application.ports.file_storage import FileStorage
from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.domain.document_versions.entity import DocumentVersion
from reqpilot.domain.enums import DocumentType, SourceKind
from reqpilot.domain.errors import NotFoundError, StorageError, ValidationError

_EXT_MAP: dict[str, DocumentType] = {
    "pdf": DocumentType.PDF,
    "docx": DocumentType.DOCX,
    "pptx": DocumentType.PPTX,
    "xlsx": DocumentType.XLSX,
    "txt": DocumentType.TXT,
}


class IngestionApiService:
    """同步创建 DocumentVersion 并持久化源快照。"""

    def __init__(
        self,
        *,
        uow_factory: Callable[[], UnitOfWork],
        file_storage: FileStorage,
    ) -> None:
        self._uow_factory = uow_factory
        self._file_storage = file_storage

    def create_file_version(
        self,
        *,
        project_id: UUID,
        document_id: UUID,
        filename: str,
        data: bytes,
    ) -> DocumentVersion:
        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        document_type = _EXT_MAP.get(ext)
        if document_type is None:
            raise ValidationError("不支持的文件类型")
        version = self._create_version(
            project_id, document_id, document_type, SourceKind.FILE, filename
        )
        try:
            stored = self._file_storage.store_file(
                project_id=project_id,
                document_id=document_id,
                version_id=version.id,
                ext=ext,
                data=data,
            )
        except StorageError:
            self._mark_storage_failed(project_id, document_id, version.id)
            raise StorageError("storage_write_failed") from None
        if not self._set_storage_path(
            project_id, document_id, version.id, stored.relative_path, stored.content_hash
        ):
            self._mark_storage_failed(project_id, document_id, version.id)
            raise StorageError("storage_write_failed") from None
        version.storage_path = stored.relative_path
        version.content_hash = stored.content_hash
        return version

    def create_pasted_version(
        self,
        *,
        project_id: UUID,
        document_id: UUID,
        text: str,
    ) -> DocumentVersion:
        if not text or not text.strip():
            raise ValidationError("文本不能为空白")
        version = self._create_version(
            project_id, document_id, DocumentType.PASTED, SourceKind.PASTED_TEXT, None
        )
        try:
            stored = self._file_storage.store_pasted_text(
                project_id=project_id,
                document_id=document_id,
                version_id=version.id,
                text=text,
            )
        except StorageError:
            self._mark_storage_failed(project_id, document_id, version.id)
            raise StorageError("storage_write_failed") from None
        if not self._set_storage_path(
            project_id, document_id, version.id, stored.relative_path, stored.content_hash
        ):
            self._mark_storage_failed(project_id, document_id, version.id)
            raise StorageError("storage_write_failed") from None
        version.storage_path = stored.relative_path
        version.content_hash = stored.content_hash
        return version

    def _create_version(
        self,
        project_id: UUID,
        document_id: UUID,
        document_type: DocumentType,
        source_kind: SourceKind,
        filename: str | None,
    ) -> DocumentVersion:
        with self._uow_factory() as uow:
            project = uow.projects.get_by_id(project_id)
            if project is None or project.is_deleted:
                raise NotFoundError(f"Project {project_id} 不存在")
            document = uow.documents.get_for_update(project_id, document_id)
            if document is None or document.is_deleted:
                raise NotFoundError(f"Document {document_id} 不存在")
            max_version = uow.document_versions.max_version_number(project_id, document_id)
            version = DocumentVersion(
                id=uuid4(),
                project_id=project_id,
                document_id=document_id,
                document_type=document_type,
                source_kind=source_kind,
                version_number=max_version + 1,
                filename=filename,
            )
            created = uow.document_versions.create(version)
            uow.commit()
            return created

    def _set_storage_path(
        self,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        storage_path: str,
        content_hash: str,
    ) -> bool:
        with self._uow_factory() as uow:
            ok = uow.document_versions.set_storage_path(
                project_id, document_id, version_id, storage_path, content_hash
            )
            uow.commit()
            return ok

    def _mark_storage_failed(self, project_id: UUID, document_id: UUID, version_id: UUID) -> None:
        with self._uow_factory() as uow:
            ok = uow.document_versions.mark_storage_write_failed(
                project_id, document_id, version_id
            )
            uow.commit()
        if not ok:
            raise StorageError("storage_write_failed_compensation_conflict") from None
