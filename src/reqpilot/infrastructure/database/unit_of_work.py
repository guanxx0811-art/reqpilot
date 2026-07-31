"""SqlAlchemyUnitOfWork：每实例一个 Session，commit/rollback 在此完成。"""

from __future__ import annotations

from types import TracebackType

from sqlalchemy.orm import Session, sessionmaker

from reqpilot.infrastructure.database.repositories.action_item_repository import (
    SqlAlchemyActionItemRepository,
)
from reqpilot.infrastructure.database.repositories.analysis_decision_repository import (
    SqlAlchemyAnalysisDecisionRepository,
)
from reqpilot.infrastructure.database.repositories.brainstorm_message_repository import (
    SqlAlchemyBrainstormMessageRepository,
)
from reqpilot.infrastructure.database.repositories.brainstorm_session_repository import (
    SqlAlchemyBrainstormSessionRepository,
)
from reqpilot.infrastructure.database.repositories.conclusion_item_repository import (
    SqlAlchemyConclusionItemRepository,
)
from reqpilot.infrastructure.database.repositories.conclusion_revision_repository import (
    SqlAlchemyConclusionRevisionRepository,
)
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
from reqpilot.infrastructure.database.repositories.generation_batch_repository import (
    SqlAlchemyGenerationBatchRepository,
)
from reqpilot.infrastructure.database.repositories.issue_repository import (
    SqlAlchemyIssueRepository,
)
from reqpilot.infrastructure.database.repositories.model_call_repository import (
    SqlAlchemyModelCallRepository,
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
from reqpilot.infrastructure.database.repositories.session_context_selection_repository import (
    SqlAlchemySessionContextSelectionRepository,
)
from reqpilot.infrastructure.database.repositories.skill_run_repository import (
    SqlAlchemySkillRunRepository,
)
from reqpilot.infrastructure.database.repositories.user_story_repository import (
    SqlAlchemyUserStoryRepository,
)
from reqpilot.infrastructure.database.repositories.user_story_source_ref_repository import (
    SqlAlchemyUserStorySourceRefRepository,
)
from reqpilot.infrastructure.database.repositories.user_story_version_repository import (
    SqlAlchemyUserStoryVersionRepository,
)
from reqpilot.infrastructure.database.repositories.work_order_edit_lock_repository import (
    SqlAlchemyWorkOrderEditLockRepository,
)
from reqpilot.infrastructure.database.repositories.work_order_repository import (
    SqlAlchemyWorkOrderRepository,
)
from reqpilot.infrastructure.database.repositories.work_order_review_decision_repository import (
    SqlAlchemyWorkOrderReviewDecisionRepository,
)
from reqpilot.infrastructure.database.repositories.work_order_review_submission_repository import (
    SqlAlchemyWorkOrderReviewSubmissionRepository,
)
from reqpilot.infrastructure.database.repositories.work_order_story_snapshot_repository import (
    SqlAlchemyWorkOrderStorySnapshotRepository,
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
        self._issues: SqlAlchemyIssueRepository | None = None
        self._analysis_decisions: SqlAlchemyAnalysisDecisionRepository | None = None
        self._action_items: SqlAlchemyActionItemRepository | None = None
        self._work_orders: SqlAlchemyWorkOrderRepository | None = None
        self._model_calls: SqlAlchemyModelCallRepository | None = None
        self._work_order_review_decisions: SqlAlchemyWorkOrderReviewDecisionRepository | None = None
        self._work_order_review_submissions: (
            SqlAlchemyWorkOrderReviewSubmissionRepository | None
        ) = None
        self._work_order_edit_locks: SqlAlchemyWorkOrderEditLockRepository | None = None
        self._brainstorm_sessions: SqlAlchemyBrainstormSessionRepository | None = None
        self._brainstorm_messages: SqlAlchemyBrainstormMessageRepository | None = None
        self._skill_runs: SqlAlchemySkillRunRepository | None = None
        self._conclusion_items: SqlAlchemyConclusionItemRepository | None = None
        self._conclusion_revisions: SqlAlchemyConclusionRevisionRepository | None = None
        self._session_context_selections: SqlAlchemySessionContextSelectionRepository | None = None
        self._generation_batches: SqlAlchemyGenerationBatchRepository | None = None
        self._user_stories: SqlAlchemyUserStoryRepository | None = None
        self._user_story_versions: SqlAlchemyUserStoryVersionRepository | None = None
        self._user_story_source_refs: SqlAlchemyUserStorySourceRefRepository | None = None
        self._work_order_story_snapshots: SqlAlchemyWorkOrderStorySnapshotRepository | None = None

    def __enter__(self) -> SqlAlchemyUnitOfWork:
        self._session = self._session_factory()
        assert self._session is not None
        self._work_orders = SqlAlchemyWorkOrderRepository(self._session)
        self._document_versions = SqlAlchemyDocumentVersionRepository(self._session)
        self._chunks = SqlAlchemyChunkRepository(self._session)
        self._documents = SqlAlchemyDocumentRepository(self._session)
        self._projects = SqlAlchemyProjectRepository(self._session)
        self._review_runs = SqlAlchemyReviewRunRepository(self._session)
        self._requirements = SqlAlchemyRequirementRepository(self._session)
        self._evidence = SqlAlchemyEvidenceRepository(self._session)
        self._workflow_executions = SqlAlchemyWorkflowExecutionRepository(self._session)
        self._review_decisions = SqlAlchemyReviewDecisionRepository(self._session)
        self._issues = SqlAlchemyIssueRepository(self._session)
        self._analysis_decisions = SqlAlchemyAnalysisDecisionRepository(self._session)
        self._action_items = SqlAlchemyActionItemRepository(self._session)
        self._model_calls = SqlAlchemyModelCallRepository(self._session)
        self._work_order_review_decisions = SqlAlchemyWorkOrderReviewDecisionRepository(
            self._session
        )
        self._work_order_review_submissions = SqlAlchemyWorkOrderReviewSubmissionRepository(
            self._session
        )
        self._work_order_edit_locks = SqlAlchemyWorkOrderEditLockRepository(self._session)
        self._brainstorm_sessions = SqlAlchemyBrainstormSessionRepository(self._session)
        self._brainstorm_messages = SqlAlchemyBrainstormMessageRepository(self._session)
        self._skill_runs = SqlAlchemySkillRunRepository(self._session)
        self._conclusion_items = SqlAlchemyConclusionItemRepository(self._session)
        self._conclusion_revisions = SqlAlchemyConclusionRevisionRepository(self._session)
        self._session_context_selections = SqlAlchemySessionContextSelectionRepository(
            self._session
        )
        self._generation_batches = SqlAlchemyGenerationBatchRepository(self._session)
        self._user_stories = SqlAlchemyUserStoryRepository(self._session)
        self._user_story_versions = SqlAlchemyUserStoryVersionRepository(self._session)
        self._user_story_source_refs = SqlAlchemyUserStorySourceRefRepository(self._session)
        self._work_order_story_snapshots = SqlAlchemyWorkOrderStorySnapshotRepository(
            self._session
        )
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
            self._work_orders = None
            self._document_versions = None
            self._chunks = None
            self._documents = None
            self._projects = None
            self._review_runs = None
            self._requirements = None
            self._evidence = None
            self._workflow_executions = None
            self._review_decisions = None
            self._issues = None
            self._analysis_decisions = None
            self._action_items = None
            self._work_orders = None
            self._model_calls = None
            self._work_order_review_decisions = None
            self._work_order_review_submissions = None
            self._work_order_edit_locks = None
            self._brainstorm_sessions = None
            self._brainstorm_messages = None
            self._skill_runs = None
            self._conclusion_items = None
            self._conclusion_revisions = None
            self._session_context_selections = None
            self._generation_batches = None
            self._user_stories = None
            self._user_story_versions = None
            self._user_story_source_refs = None
            self._work_order_story_snapshots = None

    @property
    def work_orders(self) -> SqlAlchemyWorkOrderRepository:
        assert self._work_orders is not None
        return self._work_orders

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

    @property
    def issues(self) -> SqlAlchemyIssueRepository:
        assert self._issues is not None
        return self._issues

    @property
    def analysis_decisions(self) -> SqlAlchemyAnalysisDecisionRepository:
        assert self._analysis_decisions is not None
        return self._analysis_decisions

    @property
    def action_items(self) -> SqlAlchemyActionItemRepository:
        assert self._action_items is not None
        return self._action_items

    @property
    def model_calls(self) -> SqlAlchemyModelCallRepository:
        assert self._model_calls is not None
        return self._model_calls

    @property
    def work_order_review_decisions(self) -> SqlAlchemyWorkOrderReviewDecisionRepository:
        assert self._work_order_review_decisions is not None
        return self._work_order_review_decisions

    @property
    def work_order_review_submissions(self) -> SqlAlchemyWorkOrderReviewSubmissionRepository:
        assert self._work_order_review_submissions is not None
        return self._work_order_review_submissions

    @property
    def work_order_edit_locks(self) -> SqlAlchemyWorkOrderEditLockRepository:
        assert self._work_order_edit_locks is not None
        return self._work_order_edit_locks

    @property
    def brainstorm_sessions(self) -> SqlAlchemyBrainstormSessionRepository:
        assert self._brainstorm_sessions is not None
        return self._brainstorm_sessions

    @property
    def brainstorm_messages(self) -> SqlAlchemyBrainstormMessageRepository:
        assert self._brainstorm_messages is not None
        return self._brainstorm_messages

    @property
    def skill_runs(self) -> SqlAlchemySkillRunRepository:
        assert self._skill_runs is not None
        return self._skill_runs

    @property
    def conclusion_items(self) -> SqlAlchemyConclusionItemRepository:
        assert self._conclusion_items is not None
        return self._conclusion_items

    @property
    def conclusion_revisions(self) -> SqlAlchemyConclusionRevisionRepository:
        assert self._conclusion_revisions is not None
        return self._conclusion_revisions

    @property
    def session_context_selections(self) -> SqlAlchemySessionContextSelectionRepository:
        assert self._session_context_selections is not None
        return self._session_context_selections

    @property
    def generation_batches(self) -> SqlAlchemyGenerationBatchRepository:
        assert self._generation_batches is not None
        return self._generation_batches

    @property
    def user_stories(self) -> SqlAlchemyUserStoryRepository:
        assert self._user_stories is not None
        return self._user_stories

    @property
    def user_story_versions(self) -> SqlAlchemyUserStoryVersionRepository:
        assert self._user_story_versions is not None
        return self._user_story_versions

    @property
    def user_story_source_refs(self) -> SqlAlchemyUserStorySourceRefRepository:
        assert self._user_story_source_refs is not None
        return self._user_story_source_refs

    @property
    def work_order_story_snapshots(self) -> SqlAlchemyWorkOrderStorySnapshotRepository:
        assert self._work_order_story_snapshots is not None
        return self._work_order_story_snapshots

    def commit(self) -> None:
        assert self._session is not None
        self._session.commit()

    def rollback(self) -> None:
        assert self._session is not None
        self._session.rollback()
