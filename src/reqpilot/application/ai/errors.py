"""Application AI 层错误——citation/candidate 验证。"""

from __future__ import annotations


class CitationError(Exception):
    """Citation handle 相关错误基类。"""


class UnknownCitationHandleError(CitationError):
    """模型返回了不存在的 citation handle。"""


class DuplicateCitationHandleError(CitationError):
    """模型返回了重复的 citation handle。"""


class CrossProjectCitationError(CitationError):
    """citation handle 指向不同 project 的 Evidence。"""


class CrossRunCitationError(CitationError):
    """citation handle 指向不同 review run 的 Evidence。"""


class InvalidCitationHandleError(CitationError):
    """citation handle 格式非法。"""


class CitationMappingError(Exception):
    """citation mapping 通用错误。"""


class CandidateError(Exception):
    """Candidate handle 相关错误基类。"""


class InvalidCandidateCountError(CandidateError):
    """候选数量超出上限。"""


class DuplicateRequirementCandidateError(CandidateError):
    """完全相同候选重复。"""


class IssueError(Exception):
    """Issue handle 相关错误基类。"""


class UnknownIssueHandleError(IssueError):
    """模型返回了不存在的 issue handle。"""


class DuplicateIssueHandleError(IssueError):
    """模型返回了重复的 issue handle。"""


class InvalidIssueHandleError(IssueError):
    """issue handle 格式非法。"""


class DuplicateIssueCandidateError(IssueError):
    """完全相同 Issue 候选重复。"""


class InvalidIssueCountError(IssueError):
    """Issue 候选数量超出上限。"""


class IssueHandleResolutionError(IssueError):
    """Issue handle 解析失败——引用未知 R/E handle。"""


class ReportValidationError(Exception):
    """Report 输出验证错误。"""
