"""领域枚举，字符串存储，应用层定义。"""

from __future__ import annotations

from enum import StrEnum


class ProjectStatus(StrEnum):
    PLANNING = "planning"
    ACTIVE = "active"
    COMPLETED = "completed"
    ARCHIVED = "archived"


class DocumentStatus(StrEnum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class DocumentType(StrEnum):
    PDF = "pdf"
    DOCX = "docx"
    PPTX = "pptx"
    XLSX = "xlsx"
    TXT = "txt"
    PASTED = "pasted"


class SourceKind(StrEnum):
    FILE = "file"
    PASTED_TEXT = "pasted_text"


class ParseStatus(StrEnum):
    PENDING = "pending"
    PARSING = "parsing"
    READY = "ready"
    FAILED = "failed"
    NEEDS_OCR = "needs_ocr"


class IndexStatus(StrEnum):
    NOT_INDEXED = "not_indexed"
    INDEXING = "indexing"
    READY = "ready"
    FAILED = "failed"


# ------------------------------------------------------------------ #
# Phase 5：评审领域枚举
# ------------------------------------------------------------------ #


class ReviewRunStatus(StrEnum):
    """ReviewRun 持久业务状态。

    stale 是 processing lease 状态（由 processing_started_at + timeout 判断），
    不是持久业务状态。cancelled 待 API/后台执行批次按需引入。
    """

    PENDING = "pending"
    RUNNING = "running"
    AWAITING_REVIEW = "awaiting_review"
    COMPLETED = "completed"
    FAILED = "failed"


class RequirementType(StrEnum):
    FUNCTIONAL = "functional"
    BUSINESS_RULE = "business_rule"
    PERMISSION = "permission"
    NON_FUNCTIONAL = "non_functional"
    DATA = "data"
    INTEGRATION = "integration"


class RequirementStatus(StrEnum):
    DRAFT = "draft"
    NEEDS_CLARIFICATION = "needs_clarification"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"
    SUPERSEDED = "superseded"
    IMPLEMENTED = "implemented"


class RiskLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class EvidenceRelation(StrEnum):
    SUPPORTS = "supports"
    REFUTES = "refutes"
    CONTEXT = "context"


# ------------------------------------------------------------------ #
# Phase 5 P5-B5：Issue、AnalysisDecision、ActionItem、ModelCall 枚举
# ------------------------------------------------------------------ #


class IssueStatus(StrEnum):
    """Issue 业务状态。仅 OPEN 可转换为终态 RESOLVED 或 DISMISSED。"""

    OPEN = "open"
    RESOLVED = "resolved"
    DISMISSED = "dismissed"

    @property
    def is_terminal(self) -> bool:
        return self in (IssueStatus.RESOLVED, IssueStatus.DISMISSED)


class IssueCategory(StrEnum):
    """Issue 分类——AI 分析发现的问题类型。"""

    DIRECT_CONFLICT = "direct_conflict"
    VERSION_CONFLICT = "version_conflict"
    PERMISSION_CONFLICT = "permission_conflict"
    DATA_PRIVACY_CONFLICT = "data_privacy_conflict"
    AMBIGUITY = "ambiguity"
    MISSING_EXCEPTION = "missing_exception"
    MISSING_ACCEPTANCE_CRITERIA = "missing_acceptance_criteria"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    PROMPT_INJECTION_RISK = "prompt_injection_risk"


class IssueSeverity(StrEnum):
    """单个 Issue 严重程度——区别于 ReviewRun 聚合风险等级 RiskLevel。"""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"

    @property
    def rank(self) -> int:
        """用于比较严重程度高低的数值排序。"""
        _RANK = {
            IssueSeverity.LOW: 1,
            IssueSeverity.MEDIUM: 2,
            IssueSeverity.HIGH: 3,
            IssueSeverity.CRITICAL: 4,
        }
        return _RANK[self]


class ActionItemStatus(StrEnum):
    """ActionItem 状态。OPEN 可转换为终态 COMPLETED 或 DISMISSED。"""

    OPEN = "open"
    COMPLETED = "completed"
    DISMISSED = "dismissed"

    @property
    def is_terminal(self) -> bool:
        return self in (ActionItemStatus.COMPLETED, ActionItemStatus.DISMISSED)


class ModelCallStatus(StrEnum):
    """ModelCall 观测状态——模型调用成功或失败。"""

    SUCCEEDED = "succeeded"
    FAILED = "failed"


# ------------------------------------------------------------------ #
# Phase 10A：需求工作单枚举
# ------------------------------------------------------------------ #


class WorkOrderPhase(StrEnum):
    """需求工作单的业务阶段——描述用户当前所在业务节点。

    阶段按顺序解锁：文档准备 → AI 需求评审 → 人工审核 → 需求登记。
    """

    DOCUMENT_PREPARATION = "document_preparation"
    AI_REVIEW = "ai_review"
    HUMAN_REVIEW = "human_review"
    REQUIREMENT_REGISTRATION = "requirement_registration"


class WorkOrderStatus(StrEnum):
    """需求工作单的执行状态——描述当前阶段的执行或异常情况。

    未完成状态（用于版本族唯一约束）：
    draft / ai_review_queued / ai_review_running /
    ai_review_pending_confirmation / awaiting_human_review /
    human_review_in_progress / registration_in_progress /
    registration_failed / cancelling / cancel_failed

    终态：completed / cancelled
    """

    DRAFT = "draft"
    AI_REVIEW_QUEUED = "ai_review_queued"
    AI_REVIEW_RUNNING = "ai_review_running"
    AI_REVIEW_PENDING_CONFIRMATION = "ai_review_pending_confirmation"
    AWAITING_HUMAN_REVIEW = "awaiting_human_review"
    HUMAN_REVIEW_IN_PROGRESS = "human_review_in_progress"
    REGISTRATION_IN_PROGRESS = "registration_in_progress"
    REGISTRATION_FAILED = "registration_failed"
    COMPLETED = "completed"
    CANCELLING = "cancelling"
    CANCELLED = "cancelled"
    CANCEL_FAILED = "cancel_failed"

    @property
    def is_terminal(self) -> bool:
        """终态：已完成或已作废。"""
        return self in (WorkOrderStatus.COMPLETED, WorkOrderStatus.CANCELLED)

    @property
    def is_incomplete(self) -> bool:
        """未完成——用于版本族唯一约束判断。"""
        return not self.is_terminal


# ------------------------------------------------------------------ #
# Phase 10B1：AI 需求助手枚举
# ------------------------------------------------------------------ #


class BrainstormSessionMode(StrEnum):
    """会话模式——临时探索或项目绑定。"""

    EXPLORATORY = "exploratory"
    PROJECT_BOUND = "project_bound"


class BrainstormSessionStatus(StrEnum):
    """会话状态。"""

    ACTIVE = "active"
    ARCHIVED = "archived"


class BrainstormMessageRole(StrEnum):
    """消息角色。"""

    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class SkillRunStatus(StrEnum):
    """Skill 执行状态。"""

    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLATION_REQUESTED = "cancellation_requested"
    CANCELLED = "cancelled"


class SkillRunResultStatus(StrEnum):
    """SkillRun 结果有效性。"""

    VALID = "valid"
    STALE = "stale"
    CANCELLED = "cancelled"


# ------------------------------------------------------------------ #
# Phase 10B1-B：结构化结论与上下文枚举
# ------------------------------------------------------------------ #


class ConclusionCategory(StrEnum):
    """结构化结论维度。"""

    USER_ROLE = "user_role"
    USER_GOAL = "user_goal"
    BUSINESS_VALUE = "business_value"
    SCENARIO = "scenario"
    IN_SCOPE = "in_scope"
    OUT_OF_SCOPE = "out_of_scope"
    BUSINESS_RULE = "business_rule"
    EXCEPTION_PATH = "exception_path"
    CONSTRAINT = "constraint"
    DEPENDENCY = "dependency"
    RISK = "risk"
    ASSUMPTION = "assumption"
    CLARIFICATION_QUESTION = "clarification_question"
    DISCUSSION_CONCLUSION = "discussion_conclusion"
    STORY_READINESS = "story_readiness"


class ConclusionItemStatus(StrEnum):
    """结构化结论条目状态。"""

    CONFIRMED = "confirmed"
    AI_SUGGESTED = "ai_suggested"
    NEEDS_CLARIFICATION = "needs_clarification"


class ConclusionRevisionStatus(StrEnum):
    """结构化结论修订状态——proposed 待采纳、adopted 已采纳、rejected 已拒绝。"""

    PROPOSED = "proposed"
    ADOPTED = "adopted"
    REJECTED = "rejected"


class StructuredUpdateStatus(StrEnum):
    """一轮结构化增量应用结果。"""

    PENDING = "pending"
    APPLIED = "applied"
    FAILED = "failed"
    SKIPPED = "skipped"


class ConclusionDeltaAction(StrEnum):
    """单条结论增量操作类型。"""

    ADD = "add"
    PROPOSE_UPDATE = "propose_update"
    PROPOSE_DELETE = "propose_delete"
    MARK_CLARIFICATION = "mark_clarification"
    RESOLVE_CLARIFICATION = "resolve_clarification"
    NO_CHANGE = "no_change"


class ChangeSource(StrEnum):
    """结论修订来源。"""

    AI_EXTRACTION = "ai_extraction"
    USER_EDIT = "user_edit"
    USER_CONFIRMATION = "user_confirmation"
    USER_DISCARD = "user_discard"
    CLARIFICATION_RESOLUTION = "clarification_resolution"
    RETRY_EXTRACTION = "retry_extraction"


class ContextResourceType(StrEnum):
    """上下文资源类型。"""

    PROJECT_DOCUMENT = "project_document"
    REQUIREMENT_VERSION = "requirement_version"


class ContextSelectionStatus(StrEnum):
    """上下文选择状态。"""

    ACTIVE = "active"
    REMOVED = "removed"


class SourceRefType(StrEnum):
    """来源引用类型。"""

    USER_MESSAGE = "user_message"
    PROJECT_DOCUMENT = "project_document"
    REQUIREMENT_VERSION = "requirement_version"
    AI_INFERENCE = "ai_inference"


# ------------------------------------------------------------------ #
# Phase 10B1-C：User Story 与版本枚举
# ------------------------------------------------------------------ #


class StoryStatus(StrEnum):
    """User Story 生命周期状态。"""

    DRAFT = "draft"
    CONFIRMED = "confirmed"
    DISCARDED = "discarded"


class StoryChangeSource(StrEnum):
    """Story 版本变更来源。"""

    AI_GENERATION = "ai_generation"
    AI_REGENERATION = "ai_regeneration"
    AI_REFINEMENT = "ai_refinement"
    USER_EDIT = "user_edit"
    USER_CREATED = "user_created"
    SPLIT = "split"
    MERGE = "merge"


class GenerationKind(StrEnum):
    """生成批次类型。"""

    INITIAL = "initial"
    REGENERATE_ALL = "regenerate_all"
    REGENERATE_SELECTED = "regenerate_selected"


class GenerationBatchStatus(StrEnum):
    """生成批次状态。"""

    COMPLETED = "completed"


class StoryGenerationReadiness(StrEnum):
    """User Story 生成准备度。"""

    READY = "ready"
    PARTIAL = "partial"
    INSUFFICIENT = "insufficient"


class FieldDiffType(StrEnum):
    """字段级版本差异类型。"""

    ADDED = "added"
    REMOVED = "removed"
    CHANGED = "changed"


class StorySourceFieldName(StrEnum):
    """UserStoryVersion 中支持 source ref 的业务字段名——受控枚举。"""

    TITLE = "title"
    USER_ROLE = "user_role"
    GOAL = "goal"
    BUSINESS_VALUE = "business_value"
    DESCRIPTION = "description"
    ACCEPTANCE_CRITERIA = "acceptance_criteria"
    BUSINESS_RULES = "business_rules"
    ASSUMPTIONS = "assumptions"
    DEPENDENCIES = "dependencies"
    RISKS = "risks"
