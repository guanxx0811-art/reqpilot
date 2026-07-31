"""ORM models 注册，导入各 Record 以挂载到 Base.metadata。"""

from reqpilot.infrastructure.database.models.action_item import ActionItemRecord
from reqpilot.infrastructure.database.models.analysis_decision import AnalysisDecisionRecord
from reqpilot.infrastructure.database.models.analysis_decision_issue import (
    AnalysisDecisionIssueRecord,
)
from reqpilot.infrastructure.database.models.base import Base
from reqpilot.infrastructure.database.models.brainstorm_message import BrainstormMessageRecord
from reqpilot.infrastructure.database.models.brainstorm_session import BrainstormSessionRecord
from reqpilot.infrastructure.database.models.document import DocumentRecord
from reqpilot.infrastructure.database.models.document_chunk import DocumentChunkRecord
from reqpilot.infrastructure.database.models.document_version import DocumentVersionRecord
from reqpilot.infrastructure.database.models.evidence import EvidenceRecord
from reqpilot.infrastructure.database.models.generation_batch import GenerationBatchRecord
from reqpilot.infrastructure.database.models.issue import IssueRecord
from reqpilot.infrastructure.database.models.issue_evidence import IssueEvidenceRecord
from reqpilot.infrastructure.database.models.issue_requirement_version import (
    IssueRequirementVersionRecord,
)
from reqpilot.infrastructure.database.models.model_call import ModelCallRecord
from reqpilot.infrastructure.database.models.project import ProjectRecord
from reqpilot.infrastructure.database.models.requirement import RequirementRecord
from reqpilot.infrastructure.database.models.requirement_version import RequirementVersionRecord
from reqpilot.infrastructure.database.models.requirement_version_evidence import (
    RequirementVersionEvidenceRecord,
)
from reqpilot.infrastructure.database.models.review_decision import ReviewDecisionRecord
from reqpilot.infrastructure.database.models.review_run import ReviewRunRecord
from reqpilot.infrastructure.database.models.review_run_source import ReviewRunSourceRecord
from reqpilot.infrastructure.database.models.session_context_selection import (
    SessionContextSelectionRecord,
)
from reqpilot.infrastructure.database.models.skill_run import SkillRunRecord
from reqpilot.infrastructure.database.models.structured_conclusion_item import (
    StructuredConclusionItemRecord,
)
from reqpilot.infrastructure.database.models.structured_conclusion_revision import (
    StructuredConclusionRevisionRecord,
)
from reqpilot.infrastructure.database.models.user_story import UserStoryRecord
from reqpilot.infrastructure.database.models.user_story_source_ref import (
    UserStorySourceRefRecord,
)
from reqpilot.infrastructure.database.models.user_story_version import (
    UserStoryVersionRecord,
)
from reqpilot.infrastructure.database.models.work_order import WorkOrderRecord
from reqpilot.infrastructure.database.models.work_order_document_version import (
    WorkOrderDocumentVersionRecord,
)
from reqpilot.infrastructure.database.models.work_order_edit_lock import (
    WorkOrderEditLockRecord,
)
from reqpilot.infrastructure.database.models.work_order_review_decision import (
    WorkOrderReviewDecisionRecord,
)
from reqpilot.infrastructure.database.models.work_order_review_submission import (
    WorkOrderReviewSubmissionRecord,
)
from reqpilot.infrastructure.database.models.work_order_save_request import (
    WorkOrderSaveRequestRecord,
)
from reqpilot.infrastructure.database.models.workflow_execution import (
    ReviewWorkflowExecutionRecord,
)

__all__ = [
    "ActionItemRecord",
    "AnalysisDecisionIssueRecord",
    "AnalysisDecisionRecord",
    "Base",
    "BrainstormMessageRecord",
    "BrainstormSessionRecord",
    "DocumentChunkRecord",
    "DocumentRecord",
    "DocumentVersionRecord",
    "EvidenceRecord",
    "GenerationBatchRecord",
    "IssueEvidenceRecord",
    "IssueRecord",
    "IssueRequirementVersionRecord",
    "ModelCallRecord",
    "ProjectRecord",
    "RequirementRecord",
    "RequirementVersionEvidenceRecord",
    "RequirementVersionRecord",
    "ReviewDecisionRecord",
    "ReviewRunRecord",
    "ReviewRunSourceRecord",
    "ReviewWorkflowExecutionRecord",
    "SessionContextSelectionRecord",
    "SkillRunRecord",
    "StructuredConclusionItemRecord",
    "StructuredConclusionRevisionRecord",
    "UserStoryRecord",
    "UserStorySourceRefRecord",
    "UserStoryVersionRecord",
    "WorkOrderDocumentVersionRecord",
    "WorkOrderEditLockRecord",
    "WorkOrderRecord",
    "WorkOrderReviewDecisionRecord",
    "WorkOrderReviewSubmissionRecord",
    "WorkOrderSaveRequestRecord",
]
