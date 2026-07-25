"""DocumentVersionRepository 真实约束与异常分类集成测试。

使用随机测试库（db_session fixture 的事务回滚隔离），不使用 reqpilot 开发库。
Repository 不自行 commit 或 rollback，测试结束由 fixture rollback。
"""

from __future__ import annotations

from typing import cast
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from reqpilot.domain.document_versions.entity import DocumentVersion
from reqpilot.domain.documents.entity import Document
from reqpilot.domain.enums import DocumentType, SourceKind
from reqpilot.domain.errors import ConflictError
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

_UNIQUE = "document_versions_document_id_version_number_unique"
_FKEY = "document_versions_project_document_fkey"
_CHECK = "document_versions_file_filename_check"


def _seed(session: Session) -> tuple[Project, Document]:
    project_repo = SqlAlchemyProjectRepository(session)
    doc_repo = SqlAlchemyDocumentRepository(session)
    project = project_repo.create(Project(name="p"))
    document = doc_repo.create(Document(project_id=project.id, title="d"))
    return project, document


def test_unique_constraint_raises_conflict_error(db_session: object) -> None:
    session = cast(Session, db_session)
    project, document = _seed(session)
    version_repo = SqlAlchemyDocumentVersionRepository(session)

    first = DocumentVersion(
        project_id=project.id,
        document_id=document.id,
        document_type=DocumentType.PASTED,
        source_kind=SourceKind.PASTED_TEXT,
        version_number=1,
    )
    version_repo.create(first)

    duplicate = DocumentVersion(
        project_id=project.id,
        document_id=document.id,
        document_type=DocumentType.PASTED,
        source_kind=SourceKind.PASTED_TEXT,
        version_number=1,
    )
    with pytest.raises(ConflictError) as ei:
        version_repo.create(duplicate)

    cause = ei.value.__cause__
    assert isinstance(cause, IntegrityError)
    assert cause.orig.diag.constraint_name == _UNIQUE


def test_composite_fk_raises_integrity_error_not_conflict(db_session: object) -> None:
    session = cast(Session, db_session)
    project_repo = SqlAlchemyProjectRepository(session)
    doc_repo = SqlAlchemyDocumentRepository(session)
    version_repo = SqlAlchemyDocumentVersionRepository(session)

    project_a = project_repo.create(Project(name="a"))
    project_b = project_repo.create(Project(name="b"))
    document_a = doc_repo.create(Document(project_id=project_a.id, title="d"))

    version = DocumentVersion(
        project_id=project_b.id,
        document_id=document_a.id,
        document_type=DocumentType.PASTED,
        source_kind=SourceKind.PASTED_TEXT,
        version_number=1,
    )
    with pytest.raises(IntegrityError) as ei:
        version_repo.create(version)

    assert ei.value.orig.diag.constraint_name == _FKEY


def test_check_constraint_raises_integrity_error(db_session: object) -> None:
    session = cast(Session, db_session)
    project, document = _seed(session)

    # 直接写 ORM Record 绕过 Domain 校验，触发 DB CHECK：source_kind=file 且 filename=NULL
    record = DocumentVersionRecord(
        id=uuid4(),
        project_id=project.id,
        document_id=document.id,
        version_number=1,
        filename=None,
        document_type="pdf",
        source_kind="file",
        parse_status="pending",
    )
    session.add(record)
    with pytest.raises(IntegrityError) as ei:
        session.flush()

    assert ei.value.orig.diag.constraint_name == _CHECK
