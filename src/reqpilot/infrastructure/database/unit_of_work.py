"""SqlAlchemyUnitOfWork：每实例一个 Session，commit/rollback 在此完成。"""

from __future__ import annotations

from types import TracebackType

from sqlalchemy.orm import Session, sessionmaker

from reqpilot.infrastructure.database.repositories.document_chunk_repository import (
    SqlAlchemyChunkRepository,
)
from reqpilot.infrastructure.database.repositories.document_repository import (
    SqlAlchemyDocumentRepository,
)
from reqpilot.infrastructure.database.repositories.document_version_repository import (
    SqlAlchemyDocumentVersionRepository,
)
from reqpilot.infrastructure.database.repositories.evidence_repository import (
    SqlAlchemyEvidenceRepository,
)
from reqpilot.infrastructure.database.repositories.project_repository import (
    SqlAlchemyProjectRepository,
)
from reqpilot.infrastructure.database.repositories.requirement_repository import (
    SqlAlchemyRequirementRepository,
)
from reqpilot.infrastructure.database.repositories.review_decision_repository import (
    SqlAlchemyReviewDecisionRepository,
)
from reqpilot.infrastructure.database.repositories.review_run_repository import (
    SqlAlchemyReviewRunRepository,
)
from reqpilot.infrastructure.database.repositories.workflow_execution_repository import (
    SqlAlchemyWorkflowExecutionRepository,
)


class SqlAlchemyUnitOfWork:
    """同步短事务工作单元；Repository 共享同一 Session。"""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory
        self._session: Session | None = None
        self._document_versions: SqlAlchemyDocumentVersionRepository | None = None
        self._chunks: SqlAlchemyChunkRepository | None = None
        self._documents: SqlAlchemyDocumentRepository | None = None
        self._projects: SqlAlchemyProjectRepository | None = None
        self._review_runs: SqlAlchemyReviewRunRepository | None = None
        self._requirements: SqlAlchemyRequirementRepository | None = None
        self._evidence: SqlAlchemyEvidenceRepository | None = None
        self._workflow_executions: SqlAlchemyWorkflowExecutionRepository | None = None
        self._review_decisions: SqlAlchemyReviewDecisionRepository | None = None

    def __enter__(self) -> SqlAlchemyUnitOfWork:
        self._session = self._session_factory()
        assert self._session is not None
        self._document_versions = SqlAlchemyDocumentVersionRepository(self._session)
        self._chunks = SqlAlchemyChunkRepository(self._session)
        self._documents = SqlAlchemyDocumentRepository(self._session)
        self._projects = SqlAlchemyProjectRepository(self._session)
        self._review_runs = SqlAlchemyReviewRunRepository(self._session)
        self._requirements = SqlAlchemyRequirementRepository(self._session)
        self._evidence = SqlAlchemyEvidenceRepository(self._session)
        self._workflow_executions = SqlAlchemyWorkflowExecutionRepository(self._session)
        self._review_decisions = SqlAlchemyReviewDecisionRepository(self._session)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        if self._session is not None:
            self._session.rollback()
            self._session.close()
            self._session = None
            self._document_versions = None
            self._chunks = None
            self._documents = None
            self._projects = None
            self._review_runs = None
            self._requirements = None
            self._evidence = None
            self._workflow_executions = None
            self._review_decisions = None

    @property
    def document_versions(self) -> SqlAlchemyDocumentVersionRepository:
        assert self._document_versions is not None
        return self._document_versions

    @property
    def chunks(self) -> SqlAlchemyChunkRepository:
        assert self._chunks is not None
        return self._chunks

    @property
    def documents(self) -> SqlAlchemyDocumentRepository:
        assert self._documents is not None
        return self._documents

    @property
    def projects(self) -> SqlAlchemyProjectRepository:
        assert self._projects is not None
        return self._projects

    @property
    def review_runs(self) -> SqlAlchemyReviewRunRepository:
        assert self._review_runs is not None
        return self._review_runs

    @property
    def requirements(self) -> SqlAlchemyRequirementRepository:
        assert self._requirements is not None
        return self._requirements

    @property
    def evidence(self) -> SqlAlchemyEvidenceRepository:
        assert self._evidence is not None
        return self._evidence

    @property
    def workflow_executions(self) -> SqlAlchemyWorkflowExecutionRepository:
        assert self._workflow_executions is not None
        return self._workflow_executions

    @property
    def review_decisions(self) -> SqlAlchemyReviewDecisionRepository:
        assert self._review_decisions is not None
        return self._review_decisions

    def commit(self) -> None:
        assert self._session is not None
        self._session.commit()

    def rollback(self) -> None:
        assert self._session is not None
        self._session.rollback()
