"""领域枚举，字符串存储，应用层定义。"""

from __future__ import annotations

from enum import StrEnum


class ProjectStatus(StrEnum):
    ACTIVE = "active"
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
