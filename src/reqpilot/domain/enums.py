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
