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


class CandidateError(Exception):
    """Candidate handle 相关错误基类。"""


class InvalidCandidateCountError(CandidateError):
    """候选数量超出上限。"""


class EmptyCandidateListError(CandidateError):
    """候选列表为空——根据上下文可能是合法或非法。"""
