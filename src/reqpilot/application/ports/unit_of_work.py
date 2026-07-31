"""UnitOfWork Port：短事务边界与 Repository 聚合。

Application 通过 UnitOfWork 访问 Repository，事务提交由 UnitOfWork 负责，
Repository 自身不得 commit/rollback。
"""

from __future__ import annotations

from types import TracebackType
from typing import Protocol

from reqpilot.application.ports.chunk_repository import ChunkRepository
from reqpilot.domain.action_items.repository import ActionItemRepository
from reqpilot.domain.analysis_decisions.repository import AnalysisDecisionRepository
from reqpilot.domain.brainstorm.conclusion_repository import (
    ConclusionItemRepository,
    ConclusionRevisionRepository,
)
from reqpilot.domain.brainstorm.context_repository import (
    SessionContextSelectionRepository,
)
from reqpilot.domain.brainstorm.repository import (
    BrainstormMessageRepository,
    BrainstormSessionRepository,
    SkillRunRepository,
)
from reqpilot.domain.brainstorm.story_repository import (
    GenerationBatchRepository,
    UserStoryRepository,
    UserStorySourceRefRepository,
    UserStoryVersionRepository,
)
from reqpilot.domain.document_versions.repository import DocumentVersionRepository
from reqpilot.domain.documents.repository import DocumentRepository
from reqpilot.domain.evidence.repository import EvidenceRepository
from reqpilot.domain.issues.repository import IssueRepository
from reqpilot.domain.model_calls.repository import ModelCallRepository
from reqpilot.domain.projects.repository import ProjectRepository
from reqpilot.domain.requirements.repository import RequirementRepository
from reqpilot.domain.reviews.repository import ReviewRunRepository
from reqpilot.domain.reviews.review_decision_repository import (
    ReviewDecisionRepository,
)
from reqpilot.domain.reviews.workflow_execution_repository import (
    WorkflowExecutionRepository,
)
from reqpilot.domain.work_orders.edit_lock_repository import (
    WorkOrderEditLockRepository,
)
from reqpilot.domain.work_orders.repository import WorkOrderRepository
from reqpilot.domain.work_orders.review_decision_repository import (
    WorkOrderReviewDecisionRepository,
)
from reqpilot.domain.work_orders.review_submission_repository import (
    WorkOrderReviewSubmissionRepository,
)


class UnitOfWork(Protocol):
    """短事务工作单元。"""

    @property
    def work_orders(self) -> WorkOrderRepository: ...

    @property
    def document_versions(self) -> DocumentVersionRepository: ...

    @property
    def chunks(self) -> ChunkRepository: ...

    @property
    def documents(self) -> DocumentRepository: ...

    @property
    def projects(self) -> ProjectRepository: ...

    @property
    def review_runs(self) -> ReviewRunRepository: ...

    @property
    def requirements(self) -> RequirementRepository: ...

    @property
    def evidence(self) -> EvidenceRepository: ...

    @property
    def workflow_executions(self) -> WorkflowExecutionRepository: ...

    @property
    def review_decisions(self) -> ReviewDecisionRepository: ...

    @property
    def issues(self) -> IssueRepository: ...

    @property
    def analysis_decisions(self) -> AnalysisDecisionRepository: ...

    @property
    def action_items(self) -> ActionItemRepository: ...

    @property
    def model_calls(self) -> ModelCallRepository: ...

    @property
    def work_order_review_decisions(self) -> WorkOrderReviewDecisionRepository: ...

    @property
    def work_order_review_submissions(self) -> WorkOrderReviewSubmissionRepository: ...

    @property
    def work_order_edit_locks(self) -> WorkOrderEditLockRepository: ...

    @property
    def brainstorm_sessions(self) -> BrainstormSessionRepository: ...

    @property
    def brainstorm_messages(self) -> BrainstormMessageRepository: ...

    @property
    def skill_runs(self) -> SkillRunRepository: ...

    @property
    def conclusion_items(self) -> ConclusionItemRepository: ...

    @property
    def conclusion_revisions(self) -> ConclusionRevisionRepository: ...

    @property
    def session_context_selections(self) -> SessionContextSelectionRepository: ...

    @property
    def generation_batches(self) -> GenerationBatchRepository: ...

    @property
    def user_stories(self) -> UserStoryRepository: ...

    @property
    def user_story_versions(self) -> UserStoryVersionRepository: ...

    @property
    def user_story_source_refs(self) -> UserStorySourceRefRepository: ...

    def __enter__(self) -> UnitOfWork: ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None: ...

    def commit(self) -> None: ...

    def rollback(self) -> None: ...
