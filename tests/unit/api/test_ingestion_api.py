"""摄入 API 单元测试，使用 fake service 与 TestClient，不连接数据库/Qdrant。"""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from apps.api.dependencies import (
    get_document_deletion_service,
    get_document_version_service,
    get_ingestion_api_service,
)
from apps.api.main import app
from apps.api.routers import documents as documents_router
from apps.api.routers import ingestion as ingestion_router
from reqpilot.domain.document_versions.entity import DocumentVersion
from reqpilot.domain.enums import DocumentType, SourceKind
from reqpilot.domain.errors import NotFoundError, StorageWriteFailedError, ValidationError


def _make_version() -> DocumentVersion:
    v = DocumentVersion(
        project_id=uuid4(),
        document_id=uuid4(),
        document_type=DocumentType.TXT,
        source_kind=SourceKind.FILE,
        version_number=1,
        id=uuid4(),
        filename="a.txt",
        storage_path="p/d/v/v.txt",
        content_hash="abc",
    )
    v.created_at = datetime.now(UTC)
    return v


class _FakeIngestionApiService:
    def __init__(
        self,
        *,
        version: DocumentVersion | None = None,
        storage_error: Exception | None = None,
        validation_error: Exception | None = None,
        not_found: bool = False,
    ) -> None:
        self._version = version or _make_version()
        self._storage_error = storage_error
        self._validation_error = validation_error
        self._not_found = not_found
        self.file_calls = 0
        self.paste_calls = 0

    def create_file_version(
        self, *, project_id: UUID, document_id: UUID, filename: str, data: bytes
    ) -> DocumentVersion:
        self.file_calls += 1
        if self._not_found:
            raise NotFoundError("Document 不存在")
        if self._validation_error:
            raise self._validation_error
        if self._storage_error:
            raise self._storage_error
        return self._version

    def create_pasted_version(
        self, *, project_id: UUID, document_id: UUID, text: str
    ) -> DocumentVersion:
        self.paste_calls += 1
        if self._not_found:
            raise NotFoundError("Document 不存在")
        if self._validation_error:
            raise self._validation_error
        if self._storage_error:
            raise self._storage_error
        return self._version


class _FakeVersionService:
    def __init__(self, version: DocumentVersion | None) -> None:
        self._version = version

    def get_version(self, project_id: UUID, document_id: UUID, version_id: UUID) -> DocumentVersion:
        if self._version is None:
            raise NotFoundError("Version 不存在")
        return self._version


@pytest.fixture
def client() -> TestClient:
    with TestClient(app) as c:
        yield c


def _override(
    service: _FakeIngestionApiService, version_service: _FakeVersionService | None = None
) -> None:
    app.dependency_overrides[get_ingestion_api_service] = lambda: service
    if version_service is not None:
        app.dependency_overrides[get_document_version_service] = lambda: version_service


def _clear() -> None:
    app.dependency_overrides.pop(get_ingestion_api_service, None)
    app.dependency_overrides.pop(get_document_version_service, None)
    app.dependency_overrides.pop(get_document_deletion_service, None)


def test_upload_success_registers_version_id_task(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    version = _make_version()
    svc = _FakeIngestionApiService(version=version)
    _override(svc)
    recorded: list[UUID] = []
    monkeypatch.setattr(ingestion_router, "process_version_task", lambda vid: recorded.append(vid))
    try:
        resp = client.post(
            f"/projects/{version.project_id}/documents/{version.document_id}/versions/upload",
            files={"file": ("a.txt", b"hello", "text/plain")},
        )
    finally:
        _clear()
    assert resp.status_code == 202
    assert recorded == [version.id]
    assert svc.file_calls == 1


def test_paste_success_registers_version_id_task(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    version = _make_version()
    svc = _FakeIngestionApiService(version=version)
    _override(svc)
    recorded: list[UUID] = []
    monkeypatch.setattr(ingestion_router, "process_version_task", lambda vid: recorded.append(vid))
    try:
        resp = client.post(
            f"/projects/{version.project_id}/documents/{version.document_id}/versions/paste",
            json={"text": "你好世界"},
        )
    finally:
        _clear()
    assert resp.status_code == 202
    assert recorded == [version.id]
    assert svc.paste_calls == 1


def test_upload_oversize_returns_413_no_task(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    svc = _FakeIngestionApiService()
    _override(svc)
    monkeypatch.setattr(
        ingestion_router, "get_settings", lambda: SimpleNamespace(max_upload_size=4)
    )
    recorded: list[UUID] = []
    monkeypatch.setattr(ingestion_router, "process_version_task", lambda vid: recorded.append(vid))
    try:
        resp = client.post(
            f"/projects/{uuid4()}/documents/{uuid4()}/versions/upload",
            files={"file": ("a.txt", b"12345", "text/plain")},
        )
    finally:
        _clear()
    assert resp.status_code == 413
    assert svc.file_calls == 0
    assert recorded == []


def test_blank_paste_rejected(client: TestClient) -> None:
    svc = _FakeIngestionApiService(validation_error=ValidationError("文本不能为空白"))
    _override(svc)
    try:
        resp = client.post(
            f"/projects/{uuid4()}/documents/{uuid4()}/versions/paste",
            json={"text": "   "},
        )
    finally:
        _clear()
    assert resp.status_code == 422
    assert svc.paste_calls == 1


def test_storage_failure_marks_failed_no_task(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    svc = _FakeIngestionApiService(storage_error=StorageWriteFailedError("x"))
    _override(svc)
    recorded: list[UUID] = []
    monkeypatch.setattr(ingestion_router, "process_version_task", lambda vid: recorded.append(vid))
    try:
        resp = client.post(
            f"/projects/{uuid4()}/documents/{uuid4()}/versions/upload",
            files={"file": ("a.txt", b"hello", "text/plain")},
        )
    finally:
        _clear()
    assert resp.status_code == 500
    assert resp.json()["detail"] == "storage_write_failed"
    assert recorded == []


def test_retry_index_registers_version_id_task(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    version = _make_version()
    svc = _FakeVersionService(version)
    _override(_FakeIngestionApiService(), version_service=svc)
    recorded: list[UUID] = []
    monkeypatch.setattr(ingestion_router, "retry_index_task", lambda vid: recorded.append(vid))
    try:
        resp = client.post(
            f"/projects/{version.project_id}/documents/{version.document_id}"
            f"/versions/{version.id}/retry-index"
        )
    finally:
        _clear()
    assert resp.status_code == 202
    assert recorded == [version.id]


def test_retry_index_not_found(client: TestClient) -> None:
    svc = _FakeVersionService(None)
    _override(_FakeIngestionApiService(), version_service=svc)
    try:
        resp = client.post(
            f"/projects/{uuid4()}/documents/{uuid4()}/versions/{uuid4()}/retry-index"
        )
    finally:
        _clear()
    assert resp.status_code == 404


def test_soft_delete_commit_before_cleanup_task(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    events: list[str] = []

    class _FakeDeletionService:
        def delete_document(self, project_id: UUID, document_id: UUID) -> None:
            events.append("soft_delete")
            events.append("commit")

    app.dependency_overrides[get_document_deletion_service] = lambda: _FakeDeletionService()
    monkeypatch.setattr(
        documents_router,
        "delete_document_index_task",
        lambda pid, did: events.append("task"),
    )
    pid, did = uuid4(), uuid4()
    try:
        resp = client.delete(f"/projects/{pid}/documents/{did}")
    finally:
        _clear()
    assert resp.status_code == 204
    assert events == ["soft_delete", "commit", "task"]


def test_soft_delete_commit_failure_no_task(monkeypatch: pytest.MonkeyPatch) -> None:
    events: list[str] = []

    class _FakeDeletionService:
        def delete_document(self, project_id: UUID, document_id: UUID) -> None:
            events.append("soft_delete")
            raise RuntimeError("commit failed")

    app.dependency_overrides[get_document_deletion_service] = lambda: _FakeDeletionService()
    monkeypatch.setattr(
        documents_router,
        "delete_document_index_task",
        lambda pid, did: events.append("task"),
    )
    pid, did = uuid4(), uuid4()
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            resp = client.delete(f"/projects/{pid}/documents/{did}")
    finally:
        _clear()
    assert resp.status_code == 500
    assert events == ["soft_delete"]


def test_soft_delete_not_found_no_task(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    class _FakeDeletionService:
        def delete_document(self, project_id: UUID, document_id: UUID) -> None:
            raise NotFoundError("Document 不存在")

    app.dependency_overrides[get_document_deletion_service] = lambda: _FakeDeletionService()
    recorded: list[tuple[UUID, UUID]] = []
    monkeypatch.setattr(
        documents_router,
        "delete_document_index_task",
        lambda pid, did: recorded.append((pid, did)),
    )
    pid, did = uuid4(), uuid4()
    try:
        resp = client.delete(f"/projects/{pid}/documents/{did}")
    finally:
        _clear()
    assert resp.status_code == 404
    assert recorded == []
