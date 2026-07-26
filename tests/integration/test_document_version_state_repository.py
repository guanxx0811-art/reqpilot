"""DocumentVersionRepository 状态方法与 processing_token 集成测试。"""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from reqpilot.domain.document_versions.entity import DocumentVersion
from reqpilot.domain.documents.entity import Document
from reqpilot.domain.enums import (
    DocumentType,
    IndexStatus,
    ParseStatus,
    SourceKind,
)
from reqpilot.domain.errors import (
    IllegalStateTransitionError,
    NotFoundError,
    StaleProcessingConflictError,
)
from reqpilot.domain.projects.entity import Project
from reqpilot.infrastructure.database.repositories.document_repository import (
    SqlAlchemyDocumentRepository,
)
from reqpilot.infrastructure.database.repositories.document_version_repository import (
    SqlAlchemyDocumentVersionRepository,
)
from reqpilot.infrastructure.database.repositories.project_repository import (
    SqlAlchemyProjectRepository,
)


def _seed(db_session: object) -> tuple[Project, Document, DocumentVersion, object]:
    project_repo = SqlAlchemyProjectRepository(db_session)  # type: ignore[arg-type]
    doc_repo = SqlAlchemyDocumentRepository(db_session)  # type: ignore[arg-type]
    p = project_repo.create(Project(name="p"))
    d = doc_repo.create(Document(project_id=p.id, title="d"))
    version_repo = SqlAlchemyDocumentVersionRepository(db_session)  # type: ignore[arg-type]
    v = version_repo.create(
        DocumentVersion(
            project_id=p.id,
            document_id=d.id,
            document_type=DocumentType.PDF,
            source_kind=SourceKind.FILE,
            version_number=1,
            filename="a.pdf",
        )
    )
    return p, d, v, version_repo


def _to_parse_ready(repo: object, p: Project, d: Document, v: DocumentVersion) -> None:
    begun = repo.begin_parse(p.id, d.id, v.id)  # type: ignore[attr-defined]
    token: UUID = begun.processing_token  # type: ignore[assignment]
    repo.complete_parse(p.id, d.id, v.id, token)  # type: ignore[attr-defined]


def test_begin_parse_sets_token_and_started(db_session: object) -> None:
    p, d, v, repo = _seed(db_session)
    updated = repo.begin_parse(p.id, d.id, v.id)  # type: ignore[attr-defined]
    assert updated.parse_status is ParseStatus.PARSING
    assert updated.processing_token is not None
    assert updated.processing_started_at is not None
    assert updated.parse_error is None


def test_complete_parse_clears_token(db_session: object) -> None:
    p, d, v, repo = _seed(db_session)
    begun = repo.begin_parse(p.id, d.id, v.id)  # type: ignore[attr-defined]
    token: UUID = begun.processing_token  # type: ignore[assignment]
    completed = repo.complete_parse(p.id, d.id, v.id, token)  # type: ignore[attr-defined]
    assert completed.parse_status is ParseStatus.READY
    assert completed.processing_token is None
    assert completed.processing_started_at is None


def test_complete_parse_stale_token_rejected(db_session: object) -> None:
    p, d, v, repo = _seed(db_session)
    begun = repo.begin_parse(p.id, d.id, v.id)  # type: ignore[attr-defined]
    with pytest.raises(StaleProcessingConflictError):
        repo.complete_parse(p.id, d.id, v.id, uuid4())  # type: ignore[attr-defined]
    cur = repo.get_by_id(p.id, d.id, v.id)  # type: ignore[attr-defined]
    assert cur is not None
    assert cur.parse_status is ParseStatus.PARSING
    assert cur.processing_token == begun.processing_token


def test_fail_parse_sets_error(db_session: object) -> None:
    p, d, v, repo = _seed(db_session)
    begun = repo.begin_parse(p.id, d.id, v.id)  # type: ignore[attr-defined]
    token: UUID = begun.processing_token  # type: ignore[assignment]
    failed = repo.fail_parse(p.id, d.id, v.id, token, "parse_corrupt")  # type: ignore[attr-defined]
    assert failed.parse_status is ParseStatus.FAILED
    assert failed.parse_error == "parse_corrupt"
    assert failed.processing_token is None


def test_mark_needs_ocr(db_session: object) -> None:
    p, d, v, repo = _seed(db_session)
    begun = repo.begin_parse(p.id, d.id, v.id)  # type: ignore[attr-defined]
    token: UUID = begun.processing_token  # type: ignore[assignment]
    result = repo.mark_needs_ocr(p.id, d.id, v.id, token)  # type: ignore[attr-defined]
    assert result.parse_status is ParseStatus.NEEDS_OCR
    assert result.processing_token is None


# ---- begin_index 前置：parse 必须 READY ----


@pytest.mark.parametrize(
    "pre_parse_status",
    [
        ParseStatus.PENDING,
        ParseStatus.PARSING,
        ParseStatus.FAILED,
        ParseStatus.NEEDS_OCR,
    ],
)
def test_begin_index_requires_parse_ready(
    db_session: object, pre_parse_status: ParseStatus
) -> None:
    p, d, v, repo = _seed(db_session)
    if pre_parse_status is ParseStatus.PARSING:
        repo.begin_parse(p.id, d.id, v.id)  # type: ignore[attr-defined]
    elif pre_parse_status is ParseStatus.FAILED:
        begun = repo.begin_parse(p.id, d.id, v.id)  # type: ignore[attr-defined]
        repo.fail_parse(p.id, d.id, v.id, begun.processing_token, "e")  # type: ignore[attr-defined]
    elif pre_parse_status is ParseStatus.NEEDS_OCR:
        begun = repo.begin_parse(p.id, d.id, v.id)  # type: ignore[attr-defined]
        repo.mark_needs_ocr(p.id, d.id, v.id, begun.processing_token)  # type: ignore[attr-defined]
    # PENDING 为初始状态
    with pytest.raises(IllegalStateTransitionError):
        repo.begin_index(p.id, d.id, v.id)  # type: ignore[attr-defined]


def test_begin_index_ok_when_parse_ready(db_session: object) -> None:
    p, d, v, repo = _seed(db_session)
    _to_parse_ready(repo, p, d, v)
    ib = repo.begin_index(p.id, d.id, v.id)  # type: ignore[attr-defined]
    assert ib.index_status is IndexStatus.INDEXING
    assert ib.processing_token is not None


# ---- begin_parse 前置：index 必须 NOT_INDEXED ----


def test_begin_parse_blocked_while_indexing(db_session: object) -> None:
    p, d, v, repo = _seed(db_session)
    _to_parse_ready(repo, p, d, v)
    repo.begin_index(p.id, d.id, v.id)  # type: ignore[attr-defined]
    with pytest.raises(IllegalStateTransitionError):
        repo.begin_parse(p.id, d.id, v.id)  # type: ignore[attr-defined]


def test_begin_parse_blocked_when_index_ready(db_session: object) -> None:
    p, d, v, repo = _seed(db_session)
    _to_parse_ready(repo, p, d, v)
    ib = repo.begin_index(p.id, d.id, v.id)  # type: ignore[attr-defined]
    repo.complete_index(p.id, d.id, v.id, ib.processing_token)  # type: ignore[attr-defined]
    with pytest.raises(IllegalStateTransitionError):
        repo.begin_parse(p.id, d.id, v.id)  # type: ignore[attr-defined]


def test_begin_parse_blocked_when_index_failed(db_session: object) -> None:
    p, d, v, repo = _seed(db_session)
    _to_parse_ready(repo, p, d, v)
    ib = repo.begin_index(p.id, d.id, v.id)  # type: ignore[attr-defined]
    repo.fail_index(p.id, d.id, v.id, ib.processing_token, "e")  # type: ignore[attr-defined]
    with pytest.raises(IllegalStateTransitionError):
        repo.begin_parse(p.id, d.id, v.id)  # type: ignore[attr-defined]


def test_begin_parse_ok_after_reset_index(db_session: object) -> None:
    p, d, v, repo = _seed(db_session)
    _to_parse_ready(repo, p, d, v)
    ib = repo.begin_index(p.id, d.id, v.id)  # type: ignore[attr-defined]
    repo.complete_index(p.id, d.id, v.id, ib.processing_token)  # type: ignore[attr-defined]
    repo.reset_index(p.id, d.id, v.id)  # type: ignore[attr-defined]
    begun = repo.begin_parse(p.id, d.id, v.id)  # type: ignore[attr-defined]
    assert begun.parse_status is ParseStatus.PARSING


# ---- index 生命周期 ----


def test_index_lifecycle(db_session: object) -> None:
    p, d, v, repo = _seed(db_session)
    _to_parse_ready(repo, p, d, v)
    ib = repo.begin_index(p.id, d.id, v.id)  # type: ignore[attr-defined]
    assert ib.index_status is IndexStatus.INDEXING
    itoken: UUID = ib.processing_token  # type: ignore[assignment]
    completed = repo.complete_index(p.id, d.id, v.id, itoken)  # type: ignore[attr-defined]
    assert completed.index_status is IndexStatus.READY
    assert completed.processing_token is None


def test_fail_index_sets_error(db_session: object) -> None:
    p, d, v, repo = _seed(db_session)
    _to_parse_ready(repo, p, d, v)
    ib = repo.begin_index(p.id, d.id, v.id)  # type: ignore[attr-defined]
    itoken: UUID = ib.processing_token  # type: ignore[assignment]
    failed = repo.fail_index(p.id, d.id, v.id, itoken, "qdrant_unavailable")  # type: ignore[attr-defined]
    assert failed.index_status is IndexStatus.FAILED
    assert failed.index_error == "qdrant_unavailable"


# ---- reset_index token 规则 ----


def test_reset_index_with_correct_token_when_indexing(db_session: object) -> None:
    p, d, v, repo = _seed(db_session)
    _to_parse_ready(repo, p, d, v)
    ib = repo.begin_index(p.id, d.id, v.id)  # type: ignore[attr-defined]
    itoken: UUID = ib.processing_token  # type: ignore[assignment]
    result = repo.reset_index(p.id, d.id, v.id, itoken)  # type: ignore[attr-defined]
    assert result.index_status is IndexStatus.NOT_INDEXED
    assert result.processing_token is None
    assert result.processing_started_at is None
    assert result.index_error is None


def test_reset_index_wrong_token_rejected_state_unchanged(db_session: object) -> None:
    p, d, v, repo = _seed(db_session)
    _to_parse_ready(repo, p, d, v)
    ib = repo.begin_index(p.id, d.id, v.id)  # type: ignore[attr-defined]
    with pytest.raises(StaleProcessingConflictError):
        repo.reset_index(p.id, d.id, v.id, uuid4())  # type: ignore[attr-defined]
    cur = repo.get_by_id(p.id, d.id, v.id)  # type: ignore[attr-defined]
    assert cur is not None
    assert cur.index_status is IndexStatus.INDEXING
    assert cur.processing_token == ib.processing_token


def test_reset_index_missing_token_rejected_when_indexing(db_session: object) -> None:
    p, d, v, repo = _seed(db_session)
    _to_parse_ready(repo, p, d, v)
    repo.begin_index(p.id, d.id, v.id)  # type: ignore[attr-defined]
    with pytest.raises(StaleProcessingConflictError):
        repo.reset_index(p.id, d.id, v.id)  # type: ignore[attr-defined]


def test_reset_index_ready_without_token(db_session: object) -> None:
    p, d, v, repo = _seed(db_session)
    _to_parse_ready(repo, p, d, v)
    ib = repo.begin_index(p.id, d.id, v.id)  # type: ignore[attr-defined]
    repo.complete_index(p.id, d.id, v.id, ib.processing_token)  # type: ignore[attr-defined]
    result = repo.reset_index(p.id, d.id, v.id)  # type: ignore[attr-defined]
    assert result.index_status is IndexStatus.NOT_INDEXED
    assert result.processing_token is None


def test_reset_index_failed_without_token(db_session: object) -> None:
    p, d, v, repo = _seed(db_session)
    _to_parse_ready(repo, p, d, v)
    ib = repo.begin_index(p.id, d.id, v.id)  # type: ignore[attr-defined]
    repo.fail_index(p.id, d.id, v.id, ib.processing_token, "e")  # type: ignore[attr-defined]
    result = repo.reset_index(p.id, d.id, v.id)  # type: ignore[attr-defined]
    assert result.index_status is IndexStatus.NOT_INDEXED
    assert result.processing_token is None


def test_reset_index_ready_rejects_non_empty_token(db_session: object) -> None:
    p, d, v, repo = _seed(db_session)
    _to_parse_ready(repo, p, d, v)
    ib = repo.begin_index(p.id, d.id, v.id)  # type: ignore[attr-defined]
    repo.complete_index(p.id, d.id, v.id, ib.processing_token)  # type: ignore[attr-defined]
    with pytest.raises(StaleProcessingConflictError):
        repo.reset_index(p.id, d.id, v.id, uuid4())  # type: ignore[attr-defined]


def test_reset_index_blocked_while_parsing(db_session: object) -> None:
    p, d, v, repo = _seed(db_session)
    repo.begin_parse(p.id, d.id, v.id)  # type: ignore[attr-defined]
    with pytest.raises(IllegalStateTransitionError):
        repo.reset_index(p.id, d.id, v.id)  # type: ignore[attr-defined]


# ---- 其他 ----


def test_begin_parse_not_found(db_session: object) -> None:
    p, d, v, repo = _seed(db_session)
    with pytest.raises(NotFoundError):
        repo.begin_parse(p.id, d.id, uuid4())  # type: ignore[attr-defined]


def test_error_truncated_to_max_len(db_session: object) -> None:
    p, d, v, repo = _seed(db_session)
    begun = repo.begin_parse(p.id, d.id, v.id)  # type: ignore[attr-defined]
    token: UUID = begun.processing_token  # type: ignore[assignment]
    long_err = "x" * 1024
    failed = repo.fail_parse(p.id, d.id, v.id, token, long_err)  # type: ignore[attr-defined]
    assert failed.parse_error is not None
    assert len(failed.parse_error) == 512
