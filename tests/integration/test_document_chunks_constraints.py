"""document_chunks 表约束与复合外键集成测试。"""

from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from reqpilot.domain.document_versions.entity import DocumentVersion
from reqpilot.domain.documents.entity import Document
from reqpilot.domain.enums import DocumentType, SourceKind
from reqpilot.domain.projects.entity import Project
from reqpilot.infrastructure.database.models.document_chunk import DocumentChunkRecord
from reqpilot.infrastructure.database.repositories.document_repository import (
    SqlAlchemyDocumentRepository,
)
from reqpilot.infrastructure.database.repositories.document_version_repository import (
    SqlAlchemyDocumentVersionRepository,
)
from reqpilot.infrastructure.database.repositories.project_repository import (
    SqlAlchemyProjectRepository,
)


def _seed_version(db_session: object) -> tuple[Project, Document, DocumentVersion]:
    project_repo = SqlAlchemyProjectRepository(db_session)  # type: ignore[arg-type]
    doc_repo = SqlAlchemyDocumentRepository(db_session)  # type: ignore[arg-type]
    version_repo = SqlAlchemyDocumentVersionRepository(db_session)  # type: ignore[arg-type]
    p = project_repo.create(Project(name="p"))
    d = doc_repo.create(Document(project_id=p.id, title="d"))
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
    return p, d, v


def _chunk(p: Project, d: Document, v: DocumentVersion, **kw: object) -> DocumentChunkRecord:
    base: dict[str, object] = {
        "id": uuid4(),
        "project_id": p.id,
        "document_id": d.id,
        "document_version_id": v.id,
        "chunk_index": 0,
        "text": "hello",
        "char_count": 5,
        "source_type": "paragraph",
    }
    base.update(kw)
    return DocumentChunkRecord(**base)


def test_chunk_insert_ok(db_session: object) -> None:
    p, d, v = _seed_version(db_session)
    db_session.add(_chunk(p, d, v))  # type: ignore[attr-defined]
    db_session.flush()  # type: ignore[attr-defined]


def test_chunk_unique_version_chunk(db_session: object) -> None:
    p, d, v = _seed_version(db_session)
    db_session.add(_chunk(p, d, v, id=uuid4()))  # type: ignore[attr-defined]
    db_session.flush()  # type: ignore[attr-defined]
    db_session.add(_chunk(p, d, v, id=uuid4(), chunk_index=0))  # type: ignore[attr-defined]
    with pytest.raises(IntegrityError):
        db_session.flush()  # type: ignore[attr-defined]


def test_chunk_char_count_must_be_positive(db_session: object) -> None:
    p, d, v = _seed_version(db_session)
    db_session.add(_chunk(p, d, v, char_count=0))  # type: ignore[attr-defined]
    with pytest.raises(IntegrityError):
        db_session.flush()  # type: ignore[attr-defined]


def test_chunk_page_number_must_be_positive(db_session: object) -> None:
    p, d, v = _seed_version(db_session)
    db_session.add(_chunk(p, d, v, page_number=0))  # type: ignore[attr-defined]
    with pytest.raises(IntegrityError):
        db_session.flush()  # type: ignore[attr-defined]


def test_chunk_slide_number_must_be_positive(db_session: object) -> None:
    p, d, v = _seed_version(db_session)
    db_session.add(_chunk(p, d, v, slide_number=0))  # type: ignore[attr-defined]
    with pytest.raises(IntegrityError):
        db_session.flush()  # type: ignore[attr-defined]


def test_chunk_composite_fk_cross_project_rejected(db_session: object) -> None:
    project_repo = SqlAlchemyProjectRepository(db_session)  # type: ignore[arg-type]
    doc_repo = SqlAlchemyDocumentRepository(db_session)  # type: ignore[arg-type]
    version_repo = SqlAlchemyDocumentVersionRepository(db_session)  # type: ignore[arg-type]
    p1 = project_repo.create(Project(name="p1"))
    p2 = project_repo.create(Project(name="p2"))
    d1 = doc_repo.create(Document(project_id=p1.id, title="d1"))
    v1 = version_repo.create(
        DocumentVersion(
            project_id=p1.id,
            document_id=d1.id,
            document_type=DocumentType.PDF,
            source_kind=SourceKind.FILE,
            version_number=1,
            filename="a.pdf",
        )
    )
    # chunk 声称属于 p2 但 version 属于 p1，复合外键应拒绝。
    db_session.add(  # type: ignore[attr-defined]
        DocumentChunkRecord(
            id=uuid4(),
            project_id=p2.id,
            document_id=d1.id,
            document_version_id=v1.id,
            chunk_index=0,
            text="x",
            char_count=1,
            source_type="paragraph",
        )
    )
    with pytest.raises(IntegrityError):
        db_session.flush()  # type: ignore[attr-defined]
