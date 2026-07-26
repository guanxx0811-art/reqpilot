"""IngestionApiService PostgreSQL 集成测试：pasted 成功与 Storage 失败补偿。"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from uuid import UUID

import pytest
from sqlalchemy.orm import Session, sessionmaker

from reqpilot.application.ports.file_storage import FileStorage, StoredSource
from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.application.services.ingestion_api_service import IngestionApiService
from reqpilot.domain.documents.entity import Document
from reqpilot.domain.enums import IndexStatus, ParseStatus
from reqpilot.domain.errors import StorageError, StorageWriteFailedError
from reqpilot.domain.projects.entity import Project
from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from reqpilot.infrastructure.storage.local_file_storage import LocalFileStorage

_ALLOWED = frozenset({"pdf", "docx", "pptx", "xlsx", "txt"})


@pytest.fixture
def uow_factory(test_engine: object) -> Callable[[], UnitOfWork]:
    factory = sessionmaker(bind=test_engine, class_=Session, future=True)  # type: ignore[arg-type]
    return lambda: SqlAlchemyUnitOfWork(factory)


def _seed(uow_factory: Callable[[], UnitOfWork]) -> tuple[UUID, UUID]:
    with uow_factory() as uow:
        project = uow.projects.create(Project(name="p"))
        document = uow.documents.create(Document(project_id=project.id, title="d"))
        uow.commit()
        return project.id, document.id


def test_pasted_success_persists_version_and_storage(
    uow_factory: Callable[[], UnitOfWork], tmp_path: Path
) -> None:
    pid, did = _seed(uow_factory)
    storage: FileStorage = LocalFileStorage(tmp_path / "storage", _ALLOWED, 1_048_576)
    svc = IngestionApiService(uow_factory=uow_factory, file_storage=storage)
    version = svc.create_pasted_version(project_id=pid, document_id=did, text="hello world")
    with uow_factory() as uow:
        fetched = uow.document_versions.get_by_id(pid, did, version.id)
        assert fetched is not None
        assert fetched.parse_status is ParseStatus.PENDING
        assert fetched.index_status is IndexStatus.NOT_INDEXED
        assert fetched.storage_path is not None
        assert fetched.content_hash is not None
        assert (tmp_path / "storage" / fetched.storage_path).read_bytes() == b"hello world"


class _FailingStorage:
    def store_file(
        self, *, project_id: UUID, document_id: UUID, version_id: UUID, ext: str, data: bytes
    ) -> StoredSource:
        raise StorageWriteFailedError("disk full")

    def store_pasted_text(
        self, *, project_id: UUID, document_id: UUID, version_id: UUID, text: str
    ) -> StoredSource:
        raise StorageWriteFailedError("disk full")

    def read_bytes(self, storage_path: str) -> bytes:
        raise StorageWriteFailedError("disk full")


def test_storage_failure_marks_version_failed(uow_factory: Callable[[], UnitOfWork]) -> None:
    pid, did = _seed(uow_factory)
    svc = IngestionApiService(uow_factory=uow_factory, file_storage=_FailingStorage())
    with pytest.raises(StorageError):
        svc.create_pasted_version(project_id=pid, document_id=did, text="hello")
    with uow_factory() as uow:
        versions = uow.document_versions.list_by_document(pid, did)
        assert len(versions) == 1
        v = versions[0]
        assert v.parse_status is ParseStatus.FAILED
        assert v.parse_error == "storage_write_failed"
        assert v.index_status is IndexStatus.NOT_INDEXED
        assert v.processing_token is None
