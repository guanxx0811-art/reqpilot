"""DocumentDeletionService：软删除显式短事务，提交后才由 Router 注册 Qdrant 清理。"""

from __future__ import annotations

from collections.abc import Callable
from uuid import UUID

from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.domain.errors import NotFoundError


class DocumentDeletionService:
    """在 UnitOfWork 内校验并软删除文档，显式 commit 后返回。"""

    def __init__(self, *, uow_factory: Callable[[], UnitOfWork]) -> None:
        self._uow_factory = uow_factory

    def delete_document(self, project_id: UUID, document_id: UUID) -> None:
        with self._uow_factory() as uow:
            project = uow.projects.get_by_id(project_id)
            if project is None or project.is_deleted:
                raise NotFoundError(f"Project {project_id} 不存在")
            document = uow.documents.get_for_update(project_id, document_id)
            if document is None or document.is_deleted:
                raise NotFoundError(f"Document {document_id} 不存在")
            if not uow.documents.soft_delete(project_id, document_id):
                raise NotFoundError(f"Document {document_id} 不存在")
            uow.commit()
