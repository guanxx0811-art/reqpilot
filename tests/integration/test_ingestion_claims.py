"""Ingestion claim CAS 与 token 条件更新集成测试。"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import update

from reqpilot.domain.document_versions.entity import DocumentVersion
from reqpilot.domain.documents.entity import Document
from reqpilot.domain.enums import DocumentType, IndexStatus, ParseStatus, SourceKind
from reqpilot.domain.errors import StaleProcessingConflictError
from reqpilot.domain.projects.entity import Project
from reqpilot.infrastructure.database.models.document_version import DocumentVersionRecord
from reqpilot.infrastructure.database.repositories.document_repository import (
    SqlAlchemyDocumentRepository,
)
from reqpilot.infrastructure.database.repositories.document_version_repository import (
    SqlAlchemyDocumentVersionRepository,
)
from reqpilot.infrastructure.database.repositories.project_repository import (
    SqlAlchemyProjectRepository,
)

_STALE = timedelta(minutes=5)


def _seed(db_session: object) -> tuple[Project, Document, DocumentVersion]:
    project_repo = SqlAlchemyProjectRepository(db_session)  # type: ignore[arg-type]
    doc_repo = SqlAlchemyDocumentRepository(db_session)  # type: ignore[arg-type]
    version_repo = SqlAlchemyDocumentVersionRepository(db_session)  # type: ignore[arg-type]
    p = project_repo.create(Project(name="p"))
    d = doc_repo.create(Document(project_id=p.id, title="d"))
    v = version_repo.create(
        DocumentVersion(
            project_id=p.id,
            document_id=d.id,
            document_type=DocumentType.TXT,
            source_kind=SourceKind.FILE,
            version_number=1,
            filename="a.txt",
        )
    )
    return p, d, v


def _stale_before() -> datetime:
    return datetime.now(UTC) - _STALE


def _set_started(db_session: object, version_id: object, delta: timedelta) -> None:
    db_session.execute(  # type: ignore[attr-defined]
        update(DocumentVersionRecord)
        .where(DocumentVersionRecord.id == version_id)
        .values(processing_started_at=datetime.now(UTC) + delta)
    )
    db_session.flush()  # type: ignore[attr-defined]


def test_claim_for_ingestion_pending_then_blocks(db_session: object) -> None:
    p, d, v = _seed(db_session)
    repo = SqlAlchemyDocumentVersionRepository(db_session)  # type: ignore[arg-type]
    token = uuid4()
    assert repo.claim_for_ingestion(p.id, d.id, v.id, token, _stale_before()) is True
    assert repo.claim_for_ingestion(p.id, d.id, v.id, uuid4(), _stale_before()) is False


def test_claim_stale_takeover_replaces_token(db_session: object) -> None:
    p, d, v = _seed(db_session)
    repo = SqlAlchemyDocumentVersionRepository(db_session)  # type: ignore[arg-type]
    old_token = uuid4()
    assert repo.claim_for_ingestion(p.id, d.id, v.id, old_token, _stale_before()) is True
    _set_started(db_session, v.id, -timedelta(minutes=10))
    new_token = uuid4()
    assert repo.claim_for_ingestion(p.id, d.id, v.id, new_token, _stale_before()) is True
    assert repo.complete_parse_and_begin_index(p.id, d.id, v.id, old_token) is False
    assert repo.complete_parse_and_begin_index(p.id, d.id, v.id, new_token) is True


def test_complete_parse_and_begin_index_wrong_token_no_mutation(db_session: object) -> None:
    p, d, v = _seed(db_session)
    repo = SqlAlchemyDocumentVersionRepository(db_session)  # type: ignore[arg-type]
    token = uuid4()
    repo.claim_for_ingestion(p.id, d.id, v.id, token, _stale_before())
    assert repo.complete_parse_and_begin_index(p.id, d.id, v.id, uuid4()) is False
    updated = repo.get_by_version_id(v.id)
    assert updated is not None
    assert updated.parse_status is ParseStatus.PARSING


def test_complete_parse_and_begin_index_keeps_token(db_session: object) -> None:
    p, d, v = _seed(db_session)
    repo = SqlAlchemyDocumentVersionRepository(db_session)  # type: ignore[arg-type]
    token = uuid4()
    repo.claim_for_ingestion(p.id, d.id, v.id, token, _stale_before())
    assert repo.complete_parse_and_begin_index(p.id, d.id, v.id, token) is True
    updated = repo.get_by_version_id(v.id)
    assert updated is not None
    assert updated.parse_status is ParseStatus.READY
    assert updated.processing_token == token


def test_complete_index_wrong_token_raises_stale(db_session: object) -> None:
    p, d, v = _seed(db_session)
    repo = SqlAlchemyDocumentVersionRepository(db_session)  # type: ignore[arg-type]
    token = uuid4()
    repo.claim_for_ingestion(p.id, d.id, v.id, token, _stale_before())
    repo.complete_parse_and_begin_index(p.id, d.id, v.id, token)
    with pytest.raises(StaleProcessingConflictError):
        repo.complete_index(p.id, d.id, v.id, uuid4())


def test_claim_for_index_retry_after_fail(db_session: object) -> None:
    p, d, v = _seed(db_session)
    repo = SqlAlchemyDocumentVersionRepository(db_session)  # type: ignore[arg-type]
    token = uuid4()
    repo.claim_for_ingestion(p.id, d.id, v.id, token, _stale_before())
    repo.complete_parse_and_begin_index(p.id, d.id, v.id, token)
    repo.fail_index(p.id, d.id, v.id, token, "err")
    new_token = uuid4()
    assert repo.claim_for_index_retry(p.id, d.id, v.id, new_token, _stale_before()) is True
    updated = repo.get_by_version_id(v.id)
    assert updated is not None
    assert updated.processing_token == new_token


def test_complete_parse_needs_ocr_token_guarded(db_session: object) -> None:
    p, d, v = _seed(db_session)
    repo = SqlAlchemyDocumentVersionRepository(db_session)  # type: ignore[arg-type]
    token = uuid4()
    repo.claim_for_ingestion(p.id, d.id, v.id, token, _stale_before())
    with pytest.raises(StaleProcessingConflictError):
        repo.complete_parse_needs_ocr(p.id, d.id, v.id, uuid4())
    updated = repo.get_by_version_id(v.id)
    assert updated is not None
    assert updated.parse_status is ParseStatus.PARSING


def test_complete_parse_needs_ocr_success(db_session: object) -> None:
    p, d, v = _seed(db_session)
    repo = SqlAlchemyDocumentVersionRepository(db_session)  # type: ignore[arg-type]
    token = uuid4()
    repo.claim_for_ingestion(p.id, d.id, v.id, token, _stale_before())
    repo.complete_parse_needs_ocr(p.id, d.id, v.id, token)
    updated = repo.get_by_version_id(v.id)
    assert updated is not None
    assert updated.parse_status is ParseStatus.NEEDS_OCR
    assert updated.index_status is IndexStatus.NOT_INDEXED
    assert updated.processing_token is None


def test_mark_storage_write_failed_writes_fixed_error(db_session: object) -> None:
    p, d, v = _seed(db_session)
    repo = SqlAlchemyDocumentVersionRepository(db_session)  # type: ignore[arg-type]
    assert repo.mark_storage_write_failed(p.id, d.id, v.id) is True
    updated = repo.get_by_version_id(v.id)
    assert updated is not None
    assert updated.parse_status is ParseStatus.FAILED
    assert updated.parse_error == "storage_write_failed"
    assert updated.index_status is IndexStatus.NOT_INDEXED
    assert updated.processing_token is None


def test_mark_storage_write_failed_rejects_non_pending(db_session: object) -> None:
    p, d, v = _seed(db_session)
    repo = SqlAlchemyDocumentVersionRepository(db_session)  # type: ignore[arg-type]
    token = uuid4()
    repo.claim_for_ingestion(p.id, d.id, v.id, token, _stale_before())
    assert repo.mark_storage_write_failed(p.id, d.id, v.id) is False
    updated = repo.get_by_version_id(v.id)
    assert updated is not None
    assert updated.parse_status is ParseStatus.PARSING


def test_mark_storage_write_failed_rejects_wrong_project(db_session: object) -> None:
    p, d, v = _seed(db_session)
    repo = SqlAlchemyDocumentVersionRepository(db_session)  # type: ignore[arg-type]
    assert repo.mark_storage_write_failed(uuid4(), d.id, v.id) is False
    updated = repo.get_by_version_id(v.id)
    assert updated is not None
    assert updated.parse_status is ParseStatus.PENDING


def test_mark_storage_write_failed_rejects_non_null_storage_path(db_session: object) -> None:
    p, d, v = _seed(db_session)
    repo = SqlAlchemyDocumentVersionRepository(db_session)  # type: ignore[arg-type]
    assert repo.set_storage_path(p.id, d.id, v.id, "p/d/v/v.txt", "hash") is True
    assert repo.mark_storage_write_failed(p.id, d.id, v.id) is False
    updated = repo.get_by_version_id(v.id)
    assert updated is not None
    assert updated.parse_status is ParseStatus.PENDING
    assert updated.storage_path == "p/d/v/v.txt"
