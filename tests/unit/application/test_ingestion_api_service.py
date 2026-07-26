"""IngestionApiService 单元测试，使用 fake UoW/Repository/Storage，记录事件顺序。"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from reqpilot.application.ports.file_storage import StoredSource
from reqpilot.application.services.ingestion_api_service import IngestionApiService
from reqpilot.domain.document_versions.entity import DocumentVersion
from reqpilot.domain.documents.entity import Document
from reqpilot.domain.enums import DocumentType, IndexStatus, ParseStatus, SourceKind
from reqpilot.domain.errors import NotFoundError, StorageError, StorageWriteFailedError
from reqpilot.domain.projects.entity import Project


def _make_version() -> DocumentVersion:
    return DocumentVersion(
        project_id=uuid4(),
        document_id=uuid4(),
        document_type=DocumentType.TXT,
        source_kind=SourceKind.FILE,
        version_number=1,
        id=uuid4(),
        filename="a.txt",
    )


def _make_project() -> Project:
    return Project(name="p")


def _make_document() -> Document:
    return Document(project_id=uuid4(), title="d")


class _FakeVersionRepo:
    def __init__(
        self,
        version: DocumentVersion,
        events: list[str],
        *,
        set_storage_ok: bool = True,
        mark_ok: bool = True,
    ) -> None:
        self.version = version
        self._events = events
        self.set_storage_ok = set_storage_ok
        self.mark_ok = mark_ok
        self.set_storage_calls = 0
        self.mark_calls = 0

    def create(self, version: DocumentVersion) -> DocumentVersion:
        self._events.append("version_create")
        self.version = version
        return version

    def max_version_number(self, project_id: UUID, document_id: UUID) -> int:
        return 0

    def set_storage_path(
        self,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        storage_path: str,
        content_hash: str,
    ) -> bool:
        self._events.append("set_storage_path")
        self.set_storage_calls += 1
        if self.set_storage_ok:
            self.version.storage_path = storage_path
            self.version.content_hash = content_hash
            return True
        return False

    def mark_storage_write_failed(
        self, project_id: UUID, document_id: UUID, version_id: UUID
    ) -> bool:
        self._events.append("mark_failed")
        self.mark_calls += 1
        if self.mark_ok:
            self.version.parse_status = ParseStatus.FAILED
            self.version.parse_error = "storage_write_failed"
            self.version.processing_token = None
            return True
        return False


class _FakeDocRepo:
    def __init__(self, document: Document | None, events: list[str]) -> None:
        self._document = document
        self._events = events

    def get_for_update(self, project_id: UUID, document_id: UUID) -> Document | None:
        self._events.append("doc_get_for_update")
        return self._document


class _FakeProjectRepo:
    def __init__(self, project: Project | None, events: list[str]) -> None:
        self._project = project
        self._events = events

    def get_by_id(self, project_id: UUID) -> Project | None:
        self._events.append("project_get_by_id")
        return self._project


class _FakeChunkRepo:
    def __init__(self, events: list[str]) -> None:
        self._events = events


class _FakeUoW:
    def __init__(
        self,
        version_repo: _FakeVersionRepo,
        doc_repo: _FakeDocRepo,
        project_repo: _FakeProjectRepo,
        chunk_repo: _FakeChunkRepo,
        events: list[str],
    ) -> None:
        self.document_versions = version_repo
        self.documents = doc_repo
        self.projects = project_repo
        self.chunks = chunk_repo
        self._events = events

    def __enter__(self) -> _FakeUoW:
        self._events.append("uow_enter")
        return self

    def __exit__(self, *args: object) -> None:
        self._events.append("uow_exit")

    def commit(self) -> None:
        self._events.append("uow_commit")

    def rollback(self) -> None: ...


class _FakeFileStorage:
    def __init__(self, events: list[str], *, error: Exception | None = None) -> None:
        self._events = events
        self._error = error
        self.store_file_data: bytes | None = None
        self.store_paste_text: str | None = None

    def store_file(
        self, *, project_id: UUID, document_id: UUID, version_id: UUID, ext: str, data: bytes
    ) -> StoredSource:
        self._events.append("store_file")
        self.store_file_data = data
        if self._error is not None:
            raise self._error
        return StoredSource(relative_path="p/d/v/v.txt", content_hash="abc", size_bytes=len(data))

    def store_pasted_text(
        self, *, project_id: UUID, document_id: UUID, version_id: UUID, text: str
    ) -> StoredSource:
        self._events.append("store_paste")
        self.store_paste_text = text
        if self._error is not None:
            raise self._error
        return StoredSource(
            relative_path="p/d/v/v.txt", content_hash="abc", size_bytes=len(text.encode())
        )


class _FakeUoWFactory:
    def __init__(self, uow: _FakeUoW) -> None:
        self._uow = uow

    def __call__(self) -> _FakeUoW:
        return self._uow


class _Deps:
    def __init__(
        self,
        *,
        project: Project | None = None,
        document: Document | None = None,
        version: DocumentVersion | None = None,
        set_storage_ok: bool = True,
        mark_ok: bool = True,
        storage_error: Exception | None = None,
    ) -> None:
        self.events: list[str] = []
        self.version_repo = _FakeVersionRepo(
            version or _make_version(), self.events, set_storage_ok=set_storage_ok, mark_ok=mark_ok
        )
        self.uow = _FakeUoW(
            self.version_repo,
            _FakeDocRepo(document, self.events),
            _FakeProjectRepo(project, self.events),
            _FakeChunkRepo(self.events),
            self.events,
        )
        self.storage = _FakeFileStorage(self.events, error=storage_error)
        self.svc = IngestionApiService(
            uow_factory=_FakeUoWFactory(self.uow), file_storage=self.storage
        )


def test_file_success_sequence() -> None:
    d = _Deps(project=_make_project(), document=_make_document())
    result = d.svc.create_file_version(
        project_id=uuid4(), document_id=uuid4(), filename="a.txt", data=b"hello"
    )
    assert result.storage_path == "p/d/v/v.txt"
    assert result.content_hash == "abc"
    assert result.parse_status is ParseStatus.PENDING
    assert d.events == [
        "uow_enter",
        "project_get_by_id",
        "doc_get_for_update",
        "version_create",
        "uow_commit",
        "uow_exit",
        "store_file",
        "uow_enter",
        "set_storage_path",
        "uow_commit",
        "uow_exit",
    ]


def test_paste_success_keeps_original_text() -> None:
    d = _Deps(project=_make_project(), document=_make_document())
    result = d.svc.create_pasted_version(project_id=uuid4(), document_id=uuid4(), text="你好世界")
    assert d.storage.store_paste_text == "你好世界"
    assert result.storage_path == "p/d/v/v.txt"
    assert result.parse_status is ParseStatus.PENDING
    assert result.index_status is IndexStatus.NOT_INDEXED
    assert "store_paste" in d.events


def test_storage_error_marks_failed_and_reraises() -> None:
    d = _Deps(
        project=_make_project(),
        document=_make_document(),
        storage_error=StorageWriteFailedError("x"),
    )
    with pytest.raises(StorageError):
        d.svc.create_file_version(
            project_id=uuid4(), document_id=uuid4(), filename="a.txt", data=b"hello"
        )
    v = d.version_repo.version
    assert v.parse_status is ParseStatus.FAILED
    assert v.parse_error == "storage_write_failed"
    assert v.index_status is IndexStatus.NOT_INDEXED
    assert v.processing_token is None
    assert d.version_repo.mark_calls == 1
    assert "store_file" in d.events
    assert "mark_failed" in d.events


def test_set_storage_path_false_mark_true_marks_failed() -> None:
    d = _Deps(
        project=_make_project(),
        document=_make_document(),
        set_storage_ok=False,
        mark_ok=True,
    )
    with pytest.raises(StorageError):
        d.svc.create_file_version(
            project_id=uuid4(), document_id=uuid4(), filename="a.txt", data=b"hello"
        )
    assert d.version_repo.set_storage_calls == 1
    assert d.version_repo.mark_calls == 1
    assert d.version_repo.version.parse_status is ParseStatus.FAILED


def test_set_storage_path_false_mark_false_raises_compensation_conflict() -> None:
    d = _Deps(
        project=_make_project(),
        document=_make_document(),
        set_storage_ok=False,
        mark_ok=False,
    )
    with pytest.raises(StorageError, match="storage_write_failed_compensation_conflict"):
        d.svc.create_file_version(
            project_id=uuid4(), document_id=uuid4(), filename="a.txt", data=b"hello"
        )
    assert d.version_repo.version.parse_status is ParseStatus.PENDING


def test_storage_error_mark_false_raises_compensation_conflict() -> None:
    d = _Deps(
        project=_make_project(),
        document=_make_document(),
        storage_error=StorageWriteFailedError("x"),
        mark_ok=False,
    )
    with pytest.raises(StorageError, match="storage_write_failed_compensation_conflict"):
        d.svc.create_file_version(
            project_id=uuid4(), document_id=uuid4(), filename="a.txt", data=b"hello"
        )
    assert d.version_repo.version.parse_status is ParseStatus.PENDING


def test_missing_project_raises_not_found_no_storage() -> None:
    d = _Deps(project=None, document=_make_document())
    with pytest.raises(NotFoundError):
        d.svc.create_file_version(
            project_id=uuid4(), document_id=uuid4(), filename="a.txt", data=b"hello"
        )
    assert "store_file" not in d.events


def test_missing_document_raises_not_found_no_storage() -> None:
    d = _Deps(project=_make_project(), document=None)
    with pytest.raises(NotFoundError):
        d.svc.create_pasted_version(project_id=uuid4(), document_id=uuid4(), text="hello")
    assert "store_paste" not in d.events


def test_deleted_project_no_storage() -> None:
    project = _make_project()
    project.deleted_at = datetime.now(UTC)
    d = _Deps(project=project, document=_make_document())
    with pytest.raises(NotFoundError):
        d.svc.create_file_version(
            project_id=uuid4(), document_id=uuid4(), filename="a.txt", data=b"hello"
        )
    assert "store_file" not in d.events


def test_deleted_document_no_storage() -> None:
    document = _make_document()
    document.deleted_at = datetime.now(UTC)
    d = _Deps(project=_make_project(), document=document)
    with pytest.raises(NotFoundError):
        d.svc.create_pasted_version(project_id=uuid4(), document_id=uuid4(), text="hello")
    assert "store_paste" not in d.events
