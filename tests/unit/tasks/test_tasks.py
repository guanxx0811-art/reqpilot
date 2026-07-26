"""BackgroundTasks 入口与应用启动测试。"""

from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from apps.api.main import app
from apps.api.tasks import (
    delete_document_index_task,
    process_version_task,
    retry_index_task,
)


def test_app_starts_without_qdrant_connection() -> None:
    """FastAPI app 启动与 /health 不触发 Qdrant 连接。"""
    with TestClient(app) as client:
        resp = client.get("/health")
    assert resp.status_code == 200


def test_process_version_task_invokes_own_service(monkeypatch: pytest.MonkeyPatch) -> None:
    recorded: list[object] = []

    class _FakeSvc:
        def process_version(self, document_version_id: object) -> None:
            recorded.append(("process", document_version_id))

    monkeypatch.setattr("apps.api.tasks.build_ingestion_service", lambda: _FakeSvc())
    vid = uuid4()
    process_version_task(vid)
    assert recorded == [("process", vid)]


def test_retry_index_task_invokes_own_service(monkeypatch: pytest.MonkeyPatch) -> None:
    recorded: list[object] = []

    class _FakeSvc:
        def retry_index(self, document_version_id: object) -> None:
            recorded.append(("retry", document_version_id))

    monkeypatch.setattr("apps.api.tasks.build_ingestion_service", lambda: _FakeSvc())
    retry_index_task(uuid4())
    assert len(recorded) == 1


def test_delete_document_index_task_invokes_own_chunk_index(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recorded: list[tuple[object, object]] = []

    class _FakeIdx:
        def delete_document(self, project_id: object, document_id: object) -> None:
            recorded.append((project_id, document_id))

    monkeypatch.setattr("apps.api.tasks.build_chunk_index", lambda: _FakeIdx())
    pid, did = uuid4(), uuid4()
    delete_document_index_task(pid, did)
    assert recorded == [(pid, did)]


def test_qdrant_client_not_constructed_on_startup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """构造 QdrantClient 会抛异常；/health 不应触发任何构造。"""
    calls: list[object] = []

    def _boom(*args: object, **kwargs: object) -> None:
        calls.append(args)
        raise RuntimeError("QdrantClient must not be constructed at startup")

    monkeypatch.setattr("apps.api.dependencies.QdrantClient", _boom)
    with TestClient(app) as client:
        resp = client.get("/health")
    assert resp.status_code == 200
    assert calls == []
