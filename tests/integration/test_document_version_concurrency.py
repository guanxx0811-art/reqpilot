"""DocumentVersionService 并发版本号集成测试。

使用独立随机测试库，真实执行 Alembic upgrade head。两个线程同时为同一 Document
创建版本，验证 SELECT FOR UPDATE + max(version_number)+1 + UNIQUE 约束兜底
保证版本号严格为 [1, 2]。
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from uuid import UUID

from alembic.config import Config as AlembicConfig
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from reqpilot.application.services.document_version_service import DocumentVersionService
from reqpilot.domain.documents.entity import Document
from reqpilot.domain.enums import DocumentType, SourceKind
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


def _create_one(session: Session, project_id: UUID, document_id: UUID) -> int:
    version_repo = SqlAlchemyDocumentVersionRepository(session)
    doc_repo = SqlAlchemyDocumentRepository(session)
    project_repo = SqlAlchemyProjectRepository(session)
    service = DocumentVersionService(version_repo, doc_repo, project_repo)
    try:
        version = service.create_version(
            project_id=project_id,
            document_id=document_id,
            document_type=DocumentType.PASTED,
            source_kind=SourceKind.PASTED_TEXT,
        )
        session.commit()
        return version.version_number
    except Exception:
        session.rollback()
        raise


def test_concurrent_create_version_serializes_to_1_and_2(
    isolated_database_url: str,
) -> None:
    cfg = AlembicConfig("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", isolated_database_url)
    command.upgrade(cfg, "head")

    engine = create_engine(isolated_database_url, future=True)
    factory = sessionmaker(bind=engine, class_=Session, expire_on_commit=False, future=True)
    sessions: list[Session] = []
    try:
        seed_session = factory()
        sessions.append(seed_session)
        project_repo = SqlAlchemyProjectRepository(seed_session)
        doc_repo = SqlAlchemyDocumentRepository(seed_session)
        project = project_repo.create(Project(name="p"))
        document = doc_repo.create(Document(project_id=project.id, title="d"))
        project_id = project.id
        document_id = document.id
        seed_session.commit()

        worker_sessions = [factory(), factory()]
        sessions.extend(worker_sessions)

        executor = ThreadPoolExecutor(max_workers=2)
        futures = [
            executor.submit(_create_one, s, project_id, document_id) for s in worker_sessions
        ]
        try:
            results = [f.result(timeout=10) for f in futures]
        finally:
            executor.shutdown(wait=False, cancel_futures=True)

        assert sorted(results) == [1, 2]

        verify_session = factory()
        sessions.append(verify_session)
        version_repo = SqlAlchemyDocumentVersionRepository(verify_session)
        versions = sorted(
            v.version_number for v in version_repo.list_by_document(project_id, document_id)
        )
        assert versions == [1, 2]
    finally:
        for s in sessions:
            try:
                s.close()
            except Exception:
                pass
        engine.dispose()
