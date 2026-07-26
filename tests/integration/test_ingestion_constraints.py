"""index_status 与 chunk_index CHECK 约束名集成测试。"""

from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy import text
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


def _constraint_name(exc: IntegrityError) -> str | None:
    diag = getattr(exc.orig, "diag", None)
    if diag is None:
        return None
    name = getattr(diag, "constraint_name", None)
    return name if isinstance(name, str) else None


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
            document_type=DocumentType.PDF,
            source_kind=SourceKind.FILE,
            version_number=1,
            filename="a.pdf",
        )
    )
    return p, d, v


def test_index_status_check_constraint_name(db_session: object) -> None:
    p, d, v = _seed(db_session)
    db_session.flush()  # type: ignore[attr-defined]
    with pytest.raises(IntegrityError) as exc:
        db_session.execute(  # type: ignore[attr-defined]
            text("UPDATE document_versions SET index_status = 'bogus' WHERE id = :id"),
            {"id": v.id},
        )
    assert _constraint_name(exc.value) == "document_versions_index_status_check"


def test_chunk_index_check_constraint_name(db_session: object) -> None:
    p, d, v = _seed(db_session)
    db_session.add(  # type: ignore[attr-defined]
        DocumentChunkRecord(
            id=uuid4(),
            project_id=p.id,
            document_id=d.id,
            document_version_id=v.id,
            chunk_index=-1,
            text="x",
            char_count=1,
            source_type="paragraph",
        )
    )
    with pytest.raises(IntegrityError) as exc:
        db_session.flush()  # type: ignore[attr-defined]
    assert _constraint_name(exc.value) == "document_chunks_chunk_index_check"
